"""Google OAuth and browser session API routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pymongo.errors import PyMongoError

from app.config import Settings
from app.db import MongoConfigurationError, get_database
from app.security.oauth_google import (
    OAuthConfigurationError,
    OAuthRequestError,
    ReauthRequired,
    build_authorization_url,
    calendar_write_allowed,
    consume_oauth_state,
    exchange_code,
    fetch_calendar_role,
    get_valid_access_token,
    new_oauth_state,
    normalize_email,
    persist_verified_user,
    verify_google_id_token,
)
from app.security.sessions import create_session, find_active_session, revoke_session


def create_auth_router(
    settings: Settings,
    *,
    database_provider: Callable[[Settings], Any] | None = None,
    now_fn: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> APIRouter:
    router = APIRouter(prefix="/api")
    provide_database = database_provider or get_database

    def database() -> Any:
        try:
            return provide_database(settings)
        except (MongoConfigurationError, PyMongoError):
            raise HTTPException(status_code=503, detail="authentication_unavailable") from None

    def production() -> bool:
        return settings.app_env == "production" or settings.vercel_env == "production"

    def cookie_name() -> str:
        return "__Host-session" if production() else settings.session_cookie_name

    def set_session_cookie(response: Response, session_id: str) -> None:
        response.set_cookie(
            key=cookie_name(),
            value=session_id,
            max_age=settings.session_ttl_hours * 60 * 60,
            httponly=True,
            secure=production(),
            samesite="lax",
            path="/",
        )

    @router.get("/auth/google/login")
    def google_login() -> RedirectResponse:
        if not settings.google_client_secret or not settings.google_client_secret.get_secret_value().strip():
            raise HTTPException(status_code=503, detail="oauth_configuration_unavailable")
        try:
            db = database()
            state, challenge, _ = new_oauth_state(db["oauth_states"], now=now_fn())
            url = build_authorization_url(settings, state, challenge)
        except (OAuthConfigurationError, PyMongoError):
            raise HTTPException(status_code=503, detail="oauth_configuration_unavailable") from None
        return RedirectResponse(url, status_code=302)

    @router.get("/auth/google/callback")
    async def google_callback(
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
    ) -> RedirectResponse:
        if not state:
            raise HTTPException(status_code=400, detail="oauth_state_invalid")
        try:
            db = database()
            verifier = consume_oauth_state(db["oauth_states"], state, now=now_fn())
        except (MongoConfigurationError, PyMongoError):
            raise HTTPException(status_code=503, detail="authentication_unavailable") from None
        if verifier is None:
            raise HTTPException(status_code=400, detail="oauth_state_invalid")
        if error or not code:
            raise HTTPException(status_code=400, detail="google_authorization_failed")
        try:
            tokens = await exchange_code(settings, code, verifier)
            id_token = tokens.get("id_token")
            if not isinstance(id_token, str) or not id_token:
                raise OAuthRequestError("Google identity token is missing")
            claims = verify_google_id_token(id_token, settings.google_client_id.strip())
            verified_claims = claims.claims
            email = verified_claims.get("email")
            if not isinstance(email, str) or normalize_email(email) not in settings.allowed_emails_list:
                raise PermissionError("email is not allow-listed")
            access_token = tokens.get("access_token")
            if not isinstance(access_token, str) or not access_token:
                raise OAuthRequestError("Google access token is missing")
            access_role = await fetch_calendar_role(access_token, settings.shared_calendar_id)
            user = persist_verified_user(
                db["users"], claims, tokens, access_role, settings, now=now_fn()
            )
            session_id = create_session(
                db["sessions"],
                user["_id"],
                now=now_fn(),
                ttl_hours=settings.session_ttl_hours,
            )
        except PermissionError:
            raise HTTPException(status_code=403, detail="google_account_not_allowed") from None
        except OAuthConfigurationError:
            raise HTTPException(status_code=503, detail="oauth_configuration_unavailable") from None
        except (OAuthRequestError, ValueError):
            raise HTTPException(status_code=401, detail="google_authentication_failed") from None
        except (MongoConfigurationError, PyMongoError):
            raise HTTPException(status_code=503, detail="authentication_unavailable") from None
        except Exception:
            # Verifier/library/provider exception messages may contain sensitive values.
            raise HTTPException(status_code=401, detail="google_authentication_failed") from None

        response = RedirectResponse(url="/", status_code=303)
        set_session_cookie(response, session_id)
        return response

    @router.post("/auth/logout", status_code=204)
    def logout(request: Request) -> Response:
        db = database()
        session_id = request.cookies.get(cookie_name())
        if session_id:
            try:
                revoke_session(db["sessions"], session_id, now=now_fn())
            except PyMongoError:
                raise HTTPException(status_code=503, detail="authentication_unavailable") from None
        response = Response(status_code=204)
        response.delete_cookie(
            key=cookie_name(),
            path="/",
            secure=production(),
            httponly=True,
            samesite="lax",
        )
        return response

    @router.get("/me")
    async def me(request: Request) -> dict[str, Any]:
        db = database()
        session_id = request.cookies.get(cookie_name())
        session = find_active_session(db["sessions"], session_id or "", now=now_fn())
        if session is None:
            raise HTTPException(status_code=401, detail="authentication_required")
        user = db["users"].find_one({"_id": session.get("user_id")})
        if (
            user is None
            or type(user.get("disabled")) is not bool
            or user["disabled"] is not False
            or not isinstance(user.get("google_sub"), str)
            or not user["google_sub"].strip()
            or normalize_email(str(user.get("email", ""))) not in settings.allowed_emails_list
        ):
            raise HTTPException(status_code=401, detail="authentication_required")
        try:
            _, user = await get_valid_access_token(db["users"], user["_id"], settings, now=now_fn())
        except ReauthRequired:
            raise HTTPException(status_code=401, detail="reauth_required") from None
        except (OAuthConfigurationError, OAuthRequestError):
            raise HTTPException(status_code=502, detail="google_token_unavailable") from None
        except PyMongoError:
            raise HTTPException(status_code=503, detail="authentication_unavailable") from None

        expiry = user.get("refresh_expires_at")
        refresh_hours = None
        if isinstance(expiry, datetime) and expiry.tzinfo is not None:
            refresh_hours = max(0.0, (expiry.astimezone(UTC) - now_fn().astimezone(UTC)).total_seconds() / 3600)
        role = user.get("access_role", "")
        return {
            "user": {"email": user["email"], "name": user.get("name")},
            "calendar": {"access_role": role, "can_write": calendar_write_allowed(role)},
            "refresh_token_hours_remaining": refresh_hours,
        }

    return router
