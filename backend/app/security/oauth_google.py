"""Google OAuth, identity verification, and token refresh primitives."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Mapping
from urllib.parse import quote, urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.config import Settings
from app.security.user_email_index import NORMALIZED_EMAIL_FIELD, normalize_email as _normalize_email


GOOGLE_AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_CALENDAR_LIST_ENDPOINT = "https://www.googleapis.com/calendar/v3/users/me/calendarList"
GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
GOOGLE_SCOPES = (
    "openid email profile https://www.googleapis.com/auth/calendar.events "
    "https://www.googleapis.com/auth/calendar.readonly"
)
OAUTH_STATE_TTL = timedelta(minutes=10)
REFRESH_TOKEN_FALLBACK_TTL = timedelta(days=7)


class OAuthConfigurationError(RuntimeError):
    """Raised when required OAuth configuration is absent or invalid."""


class OAuthRequestError(RuntimeError):
    """Raised for safe, sanitized OAuth provider failures."""


class ReauthRequired(RuntimeError):
    """Raised when a Google refresh token can no longer be used."""


_VERIFICATION_PROOF = object()


@dataclass(frozen=True, slots=True)
class VerifiedGoogleIdentity:
    """Claims wrapped only after the official Google token verifier succeeds."""

    claims: Mapping[str, Any]
    _proof: object = field(repr=False)


def _utc_now(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return value.astimezone(UTC)


def normalize_email(email: str) -> str:
    return _normalize_email(email)


def _fernet(settings: Settings) -> Fernet:
    configured = settings.fernet_key.get_secret_value().strip() if settings.fernet_key else ""
    if not configured:
        raise OAuthConfigurationError("FERNET_KEY is required for Google token storage")
    try:
        return Fernet(configured.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        raise OAuthConfigurationError("FERNET_KEY is invalid") from None


def encrypt_token(token: str, settings: Settings) -> str:
    if not token:
        raise ValueError("token must not be empty")
    return _fernet(settings).encrypt(token.encode("utf-8")).decode("ascii")


def decrypt_token(token_ciphertext: str, settings: Settings) -> str:
    try:
        return _fernet(settings).decrypt(token_ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError):
        raise OAuthConfigurationError("stored Google token cannot be decrypted") from None


def create_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    import base64

    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return verifier, challenge


def new_oauth_state(states: Collection, *, now: datetime) -> tuple[str, str, str]:
    """Store a single-use state digest and PKCE verifier, returning state + challenge."""
    now_utc = _utc_now(now)
    state = secrets.token_urlsafe(32)
    verifier, challenge = create_pkce_pair()
    state_hash = hashlib.sha256(state.encode("ascii")).hexdigest()
    states.insert_one(
        {
            "state_hash": state_hash,
            "code_verifier": verifier,
            "created_at": now_utc,
            "expires_at": now_utc + OAUTH_STATE_TTL,
        }
    )
    return state, challenge, state_hash


def consume_oauth_state(states: Collection, state: str, *, now: datetime) -> str | None:
    """Atomically consume a state exactly once, if it has not expired."""
    if not state:
        return None
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
    document = states.find_one_and_delete(
        {"state_hash": state_hash, "expires_at": {"$gt": _utc_now(now)}}
    )
    if document is None:
        return None
    verifier = document.get("code_verifier")
    return verifier if isinstance(verifier, str) and len(verifier) >= 43 else None


def build_authorization_url(settings: Settings, state: str, challenge: str) -> str:
    client_id = settings.google_client_id.strip()
    redirect_uri = settings.oauth_redirect_uri.strip()
    if not client_id or not redirect_uri:
        raise OAuthConfigurationError("GOOGLE_CLIENT_ID and OAUTH_REDIRECT_URI are required")
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{GOOGLE_AUTHORIZATION_ENDPOINT}?{urlencode(params)}"


def verify_google_id_token(id_token: str, client_id: str) -> VerifiedGoogleIdentity:
    """Verify Google ID-token signature and claims using Google's official library."""
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token as google_id_token

    claims = google_id_token.verify_oauth2_token(id_token, Request(), audience=client_id)
    issuer = claims.get("iss")
    audience = claims.get("aud")
    audience_valid = audience == client_id
    if isinstance(audience, list):
        audience_valid = client_id in audience and (
            len(audience) == 1 or claims.get("azp") == client_id
        )
    if (
        issuer not in GOOGLE_ISSUERS
        or not audience_valid
        or type(claims.get("exp")) not in (int, float)
        or claims.get("exp", 0) <= datetime.now(UTC).timestamp()
        or not isinstance(claims.get("sub"), str)
        or not claims["sub"].strip()
        or claims["sub"] != claims["sub"].strip()
        or not isinstance(claims.get("email"), str)
        or not claims["email"].strip()
        or claims.get("email_verified") is not True
    ):
        raise OAuthRequestError("Google identity verification failed")
    return VerifiedGoogleIdentity(claims=dict(claims), _proof=_VERIFICATION_PROOF)


async def exchange_code(
    settings: Settings,
    code: str,
    verifier: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Mapping[str, Any]:
    secret = settings.google_client_secret.get_secret_value().strip() if settings.google_client_secret else ""
    if not secret or not settings.google_client_id.strip() or not settings.oauth_redirect_uri.strip():
        raise OAuthConfigurationError("Google OAuth client configuration is incomplete")
    payload = {
        "code": code,
        "client_id": settings.google_client_id.strip(),
        "client_secret": secret,
        "redirect_uri": settings.oauth_redirect_uri.strip(),
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0, transport=transport) as client:
            response = await client.post(GOOGLE_TOKEN_ENDPOINT, data=payload)
        response.raise_for_status()
        token_data = response.json()
    except (httpx.HTTPError, ValueError):
        raise OAuthRequestError("Google authorization code exchange failed") from None
    if not isinstance(token_data, dict):
        raise OAuthRequestError("Google authorization code exchange failed")
    return token_data


async def fetch_calendar_role(
    access_token: str,
    calendar_id: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    if not calendar_id.strip():
        raise OAuthConfigurationError("SHARED_CALENDAR_ID is required")
    url = f"{GOOGLE_CALENDAR_LIST_ENDPOINT}/{quote(calendar_id, safe='')}"
    try:
        async with httpx.AsyncClient(timeout=10.0, transport=transport) as client:
            response = await client.get(url, headers={"Authorization": f"Bearer {access_token}"})
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError):
        raise OAuthRequestError("Google calendar permission lookup failed") from None
    role = data.get("accessRole") if isinstance(data, dict) else None
    if role not in {"owner", "writer", "reader", "freeBusyReader"}:
        raise OAuthRequestError("Google calendar permission lookup failed")
    return role


def persist_verified_user(
    users: Collection,
    identity: VerifiedGoogleIdentity,
    token_data: Mapping[str, Any],
    access_role: str,
    settings: Settings,
    *,
    now: datetime,
) -> dict[str, Any]:
    """Create/update a user only from verified Google claims and safe token data."""
    if not isinstance(identity, VerifiedGoogleIdentity) or identity._proof is not _VERIFICATION_PROOF:
        raise ValueError("a verified Google identity is required")
    claims = identity.claims
    now_utc = _utc_now(now)
    email = normalize_email(str(claims["email"]))
    subject = str(claims["sub"])
    if claims.get("email_verified") is not True or not subject or not email:
        raise OAuthRequestError("Google identity verification failed")
    if email not in settings.allowed_emails_list:
        raise PermissionError("email is not allow-listed")
    if access_role not in {"owner", "writer", "reader", "freeBusyReader"}:
        raise PermissionError("shared calendar access could not be verified")

    # The unique canonical-email index makes this lookup stable under concurrent logins.
    matches = list(users.find({NORMALIZED_EMAIL_FIELD: email}).limit(2))
    if len(matches) > 1:
        raise OAuthRequestError("user account is ambiguous")
    existing = matches[0] if matches else None
    if existing is not None:
        if type(existing.get("disabled")) is not bool or existing["disabled"] is not False:
            raise PermissionError("user account is disabled or malformed")
        if existing.get("google_sub") != subject:
            raise PermissionError("verified Google identity does not match existing account")

    access_token = token_data.get("access_token")
    expires_in = token_data.get("expires_in")
    if not isinstance(access_token, str) or not access_token or type(expires_in) not in (int, float) or expires_in <= 0:
        raise OAuthRequestError("Google token response is incomplete")

    updates: dict[str, Any] = {
        "email": email,
        NORMALIZED_EMAIL_FIELD: email,
        "google_sub": subject,
        "disabled": False,
        "access_role": access_role,
        "access_token_encrypted": encrypt_token(access_token, settings),
        "access_token_expires_at": now_utc + timedelta(seconds=int(expires_in)),
        "updated_at": now_utc,
    }
    name = claims.get("name")
    if isinstance(name, str):
        updates["name"] = name[:256]
    refresh_token = token_data.get("refresh_token")
    if isinstance(refresh_token, str) and refresh_token:
        updates["refresh_token_encrypted"] = encrypt_token(refresh_token, settings)
        updates["refresh_issued_at"] = now_utc
        ttl = token_data.get("refresh_token_expires_in")
        if ttl is None:
            ttl = REFRESH_TOKEN_FALLBACK_TTL.total_seconds()
        elif type(ttl) not in (int, float) or ttl <= 0:
            raise OAuthRequestError("Google refresh token expiry is invalid")
        updates["refresh_expires_at"] = now_utc + timedelta(seconds=int(ttl))
        updates["needs_reauth"] = False
    elif existing is None:
        updates["needs_reauth"] = True
    elif not existing.get("refresh_token_encrypted"):
        updates["needs_reauth"] = True

    if existing is None:
        document = {**updates, "created_at": now_utc}
        try:
            result = users.insert_one(document)
        except DuplicateKeyError:
            # A concurrent callback may have inserted this canonical email after our read.
            # Continue only if the winner is bound to the same verified Google subject.
            existing = users.find_one({NORMALIZED_EMAIL_FIELD: email})
            if existing is None:
                raise OAuthRequestError("user account changed during login") from None
            if type(existing.get("disabled")) is not bool or existing["disabled"] is not False:
                raise PermissionError("user account is disabled or malformed")
            if existing.get("google_sub") != subject:
                raise PermissionError("verified Google identity does not match existing account")
            if not refresh_token and existing.get("refresh_token_encrypted"):
                # This callback began as a first login but lost the insert race; preserve
                # the winner's refresh token and needs_reauth state when Google omits one.
                updates.pop("needs_reauth", None)
        except PyMongoError:
            # Do not expose database details or token payloads through provider errors.
            raise OAuthRequestError("user record could not be saved") from None
        else:
            return {**document, "_id": result.inserted_id}

    result = users.update_one(
        {
            "_id": existing["_id"],
            NORMALIZED_EMAIL_FIELD: email,
            "google_sub": subject,
            "disabled": False,
        },
        {"$set": updates},
    )
    if result.matched_count != 1:
        raise OAuthRequestError("user account changed during login")
    return users.find_one({"_id": existing["_id"]}) or {**existing, **updates}


def calendar_write_allowed(access_role: str) -> bool:
    """Google calendar reader roles must never be treated as write-capable."""
    return access_role in {"owner", "writer"}


def require_calendar_write_access(access_role: str) -> None:
    """Raise before any calendar mutation for read-only or unknown roles."""
    if not calendar_write_allowed(access_role):
        raise PermissionError("calendar_write_forbidden")


async def get_valid_access_token(
    users: Collection,
    user_id: Any,
    settings: Settings,
    *,
    now: datetime,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[str, dict[str, Any]]:
    """Return a cached token or refresh it when fewer than 60 seconds remain."""
    now_utc = _utc_now(now)
    user = users.find_one({"_id": user_id})
    if user is None or user.get("needs_reauth") is True:
        raise ReauthRequired("reauth_required")
    refresh_expiry = user.get("refresh_expires_at")
    if isinstance(refresh_expiry, datetime) and refresh_expiry.tzinfo is not None and refresh_expiry.astimezone(UTC) <= now_utc:
        expired_refresh = user.get("refresh_token_encrypted")
        changed = users.update_one(
            {
                "_id": user_id,
                "refresh_token_encrypted": expired_refresh,
                "refresh_expires_at": refresh_expiry,
                "needs_reauth": {"$ne": True},
            },
            {
                "$set": {"needs_reauth": True, "updated_at": now_utc},
                "$unset": {"refresh_token_encrypted": "", "access_token_encrypted": "", "access_token_expires_at": ""},
            },
        )
        if changed.matched_count != 1:
            latest = users.find_one({"_id": user_id})
            latest_expiry = latest.get("access_token_expires_at") if latest else None
            if latest and latest.get("needs_reauth") is not True and isinstance(latest_expiry, datetime) and latest_expiry.tzinfo and latest_expiry.astimezone(UTC) > now_utc + timedelta(seconds=60):
                return decrypt_token(latest["access_token_encrypted"], settings), latest
        raise ReauthRequired("reauth_required")
    cached_until = user.get("access_token_expires_at")
    cached_ciphertext = user.get("access_token_encrypted")
    if isinstance(cached_until, datetime) and cached_until.tzinfo and cached_until.astimezone(UTC) > now_utc + timedelta(seconds=60) and isinstance(cached_ciphertext, str):
        return decrypt_token(cached_ciphertext, settings), user

    refresh_ciphertext = user.get("refresh_token_encrypted")
    if not isinstance(refresh_ciphertext, str) or not refresh_ciphertext:
        users.update_one(
            {
                "_id": user_id,
                "refresh_token_encrypted": None,
                "access_token_expires_at": user.get("access_token_expires_at"),
                "needs_reauth": {"$ne": True},
            },
            {
                "$set": {"needs_reauth": True, "updated_at": now_utc},
                "$unset": {"access_token_encrypted": "", "access_token_expires_at": ""},
            },
        )
        raise ReauthRequired("reauth_required")
    refresh_token = decrypt_token(refresh_ciphertext, settings)
    secret = settings.google_client_secret.get_secret_value().strip() if settings.google_client_secret else ""
    payload = {
        "client_id": settings.google_client_id.strip(),
        "client_secret": secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0, transport=transport) as client:
            response = await client.post(GOOGLE_TOKEN_ENDPOINT, data=payload)
        data = response.json()
    except (httpx.HTTPError, ValueError):
        raise OAuthRequestError("Google access token refresh failed") from None
    if response.status_code >= 400:
        if isinstance(data, dict) and data.get("error") == "invalid_grant":
            token_state = {
                "_id": user_id,
                "refresh_token_encrypted": refresh_ciphertext,
                "needs_reauth": {"$ne": True},
                "access_token_expires_at": user.get("access_token_expires_at"),
            }
            changed = users.update_one(
                token_state,
                {
                    "$set": {"needs_reauth": True, "updated_at": now_utc},
                    "$unset": {"refresh_token_encrypted": "", "access_token_encrypted": "", "access_token_expires_at": ""},
                },
            )
            if changed.matched_count == 1:
                raise ReauthRequired("reauth_required")
            # A concurrent request may have refreshed this user successfully. Do not
            # erase that token or mark the account for reauth from a stale response.
            latest = users.find_one({"_id": user_id})
            latest_expiry = latest.get("access_token_expires_at") if latest else None
            if (
                latest
                and latest.get("needs_reauth") is not True
                and isinstance(latest_expiry, datetime)
                and latest_expiry.tzinfo is not None
                and latest_expiry.astimezone(UTC) > now_utc + timedelta(seconds=60)
                and isinstance(latest.get("access_token_encrypted"), str)
            ):
                return decrypt_token(latest["access_token_encrypted"], settings), latest
            raise ReauthRequired("reauth_required")
        raise OAuthRequestError("Google access token refresh failed")
    access_token = data.get("access_token") if isinstance(data, dict) else None
    expires_in = data.get("expires_in") if isinstance(data, dict) else None
    if not isinstance(access_token, str) or not access_token or type(expires_in) not in (int, float) or expires_in <= 0:
        raise OAuthRequestError("Google access token refresh failed")
    updates = {
        "access_token_encrypted": encrypt_token(access_token, settings),
        "access_token_expires_at": now_utc + timedelta(seconds=int(expires_in)),
        "updated_at": now_utc,
    }
    token_state = {
        "_id": user_id,
        "refresh_token_encrypted": refresh_ciphertext,
        "needs_reauth": {"$ne": True},
        "access_token_expires_at": user.get("access_token_expires_at"),
    }
    updated = users.update_one(
        token_state,
        {"$set": updates},
    )
    refreshed_user = users.find_one({"_id": user_id}) or {**user, **updates}
    if refreshed_user.get("needs_reauth") is True:
        raise ReauthRequired("reauth_required")
    if updated.matched_count == 1:
        return access_token, refreshed_user
    latest_expiry = refreshed_user.get("access_token_expires_at")
    if (
        isinstance(latest_expiry, datetime)
        and latest_expiry.tzinfo is not None
        and latest_expiry.astimezone(UTC) > now_utc + timedelta(seconds=60)
        and isinstance(refreshed_user.get("access_token_encrypted"), str)
    ):
        return decrypt_token(refreshed_user["access_token_encrypted"], settings), refreshed_user
    raise OAuthRequestError("Google token state changed during refresh")
