"""Isolated ASGI tests for browser auth boundaries and route contracts."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import mongomock
from cryptography.fernet import Fernet

from app.config import Settings
from app.main import create_app
from app.routers import auth as auth_routes
from app.security import oauth_google
from app.security.sessions import create_session


NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
EMAIL = "alice@example.test"


class FakeMcpAuth:
    def initialize(self) -> None:
        return None

    def authenticate(self, authorization: str | None):
        return None

    def record_audit(self, principal, tool: str) -> None:
        return None


def settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "app_env": "development",
        "frontend_origin": "http://localhost:5173",
        "google_client_id": "client-id",
        "google_client_secret": "client-secret",
        "oauth_redirect_uri": "http://localhost:5173/api/auth/google/callback",
        "fernet_key": Fernet.generate_key().decode("ascii"),
        "shared_calendar_id": "calendar@example.test",
        "allowed_emails": EMAIL,
    }
    values.update(overrides)
    return Settings(**values)


def run(coro) -> None:
    asyncio.run(coro)


def test_google_login_uses_configured_redirect_and_stores_pkce_state(monkeypatch) -> None:
    async def scenario() -> None:
        cfg = settings()
        db = mongomock.MongoClient(tz_aware=True).db
        monkeypatch.setattr(auth_routes, "get_database", lambda _settings: db)
        app = create_app(cfg, mcp_auth_service=FakeMcpAuth())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver", follow_redirects=False) as client:
                response = await client.get("/api/auth/google/login", headers={"Host": "attacker.test"})
        assert response.status_code == 302
        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["redirect_uri"] == [cfg.oauth_redirect_uri]
        assert query["state"]
        assert query["code_challenge_method"] == ["S256"]
        assert query["access_type"] == ["offline"]
        assert query["prompt"] == ["consent"]
        state_doc = db.oauth_states.find_one()
        assert state_doc and "code_verifier" in state_doc
        assert query["state"][0] not in str(state_doc)

    run(scenario())


def test_callback_persists_only_verified_google_subject_and_sets_secure_cookie(monkeypatch) -> None:
    async def scenario() -> None:
        cfg = settings(app_env="production", vercel_env="production", mcp_allowed_hosts="testserver")
        db = mongomock.MongoClient(tz_aware=True).db
        monkeypatch.setattr(auth_routes, "get_database", lambda _settings: db)
        async def exchange(_settings, code, verifier):
            assert code == "one-time-code"
            assert verifier
            return {"id_token": "opaque-google-id-token", "access_token": "google-access", "refresh_token": "google-refresh", "expires_in": 3600}
        monkeypatch.setattr(auth_routes, "exchange_code", exchange)
        identity = oauth_google.VerifiedGoogleIdentity(
            {"iss": "https://accounts.google.com", "aud": "client-id", "exp": (NOW + timedelta(hours=1)).timestamp(), "email": EMAIL, "email_verified": True, "sub": "google-sub-verified", "name": "Alice"},
            oauth_google._VERIFICATION_PROOF,
        )
        monkeypatch.setattr(auth_routes, "verify_google_id_token", lambda _token, _audience: identity)
        async def role(_token, _calendar_id):
            return "writer"
        monkeypatch.setattr(auth_routes, "fetch_calendar_role", role)
        monkeypatch.setattr(
            auth_routes,
            "create_session",
            lambda sessions, user_id, *, now, ttl_hours: create_session(
                sessions, user_id, now=NOW, ttl_hours=ttl_hours
            ),
        )

        app = create_app(cfg, mcp_auth_service=FakeMcpAuth())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://testserver", follow_redirects=False) as client:
                login = await client.get("/api/auth/google/login")
                state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
                response = await client.get("/api/auth/google/callback", params={"code": "one-time-code", "state": state})
        assert response.status_code == 303
        assert response.headers["location"] == f"{cfg.frontend_origin}/"
        cookie = response.headers["set-cookie"]
        assert cookie.startswith("__Host-session=")
        assert "HttpOnly" in cookie and "Secure" in cookie
        assert "SameSite=lax" in cookie and "Path=/" in cookie
        assert "Max-Age=86400" in cookie
        assert "Domain=" not in cookie
        user = db.users.find_one({"email": EMAIL})
        assert user["google_sub"] == "google-sub-verified"
        assert user["access_role"] == "writer"
        assert "google-access" not in str(user) and "google-refresh" not in str(user)
        assert db.sessions.count_documents({"user_id": user["_id"]}) == 1
        assert db.oauth_states.count_documents({}) == 0

    run(scenario())


def test_callback_rejects_bad_state_and_does_not_create_user(monkeypatch) -> None:
    async def scenario() -> None:
        db = mongomock.MongoClient(tz_aware=True).db
        monkeypatch.setattr(auth_routes, "get_database", lambda _settings: db)
        app = create_app(settings(), mcp_auth_service=FakeMcpAuth())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                response = await client.get("/api/auth/google/callback", params={"code": "code", "state": "invalid"})
        assert response.status_code == 400
        assert db.users.count_documents({}) == 0

    run(scenario())


def test_callback_rejects_forged_id_token_before_user_persistence(monkeypatch) -> None:
    async def scenario() -> None:
        db = mongomock.MongoClient(tz_aware=True).db
        monkeypatch.setattr(auth_routes, "get_database", lambda _settings: db)
        async def exchange(_settings, _code, _verifier):
            return {"id_token": "forged", "access_token": "not-persisted", "expires_in": 3600}
        monkeypatch.setattr(auth_routes, "exchange_code", exchange)

        def reject_signature(_token, _audience):
            raise oauth_google.OAuthRequestError("invalid signature")
        monkeypatch.setattr(auth_routes, "verify_google_id_token", reject_signature)
        app = create_app(settings(), mcp_auth_service=FakeMcpAuth())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                login = await client.get("/api/auth/google/login")
                state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
                response = await client.get("/api/auth/google/callback", params={"code": "code", "state": state})
        assert response.status_code == 401
        assert response.json() == {"detail": "google_authentication_failed"}
        assert db.users.count_documents({}) == 0
        assert db.sessions.count_documents({}) == 0
        assert "not-persisted" not in response.text

    run(scenario())


def test_me_requires_browser_session_and_returns_no_token_fields(monkeypatch) -> None:
    async def scenario() -> None:
        cfg = settings()
        db = mongomock.MongoClient(tz_aware=True).db
        fernet = oauth_google._fernet(cfg)
        current = datetime.now(UTC)
        user_id = db.users.insert_one(
            {
                "email": EMAIL,
                "name": "Alice",
                "google_sub": "verified-sub",
                "disabled": False,
                "access_role": "reader",
                "access_token_encrypted": fernet.encrypt(b"access-secret").decode(),
                "access_token_expires_at": current + timedelta(minutes=10),
                "refresh_token_encrypted": fernet.encrypt(b"refresh-secret").decode(),
                "refresh_expires_at": current + timedelta(days=4),
                "needs_reauth": False,
            }
        ).inserted_id
        session_id = create_session(db.sessions, user_id, now=current)
        monkeypatch.setattr(auth_routes, "get_database", lambda _settings: db)
        app = create_app(cfg, mcp_auth_service=FakeMcpAuth())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                bearer_only = await client.get("/api/me", headers={"Authorization": "Bearer mcp_0123456789abcdef_" + "x" * 43})
                client.cookies.set("session", session_id)
                profile = await client.get("/api/me")
        assert bearer_only.status_code == 401
        assert profile.status_code == 200
        body = profile.json()
        assert body["user"] == {"email": EMAIL, "name": "Alice"}
        assert body["calendar"] == {"access_role": "reader", "can_write": False}
        assert "access_token" not in str(body).casefold()
        assert "refresh_token_encrypted" not in str(body).casefold()
        assert "google_sub" not in str(body)
        assert "access-secret" not in str(body) and "refresh-secret" not in str(body)

    run(scenario())


def test_logout_origin_guard_revokes_session_and_clears_cookie(monkeypatch) -> None:
    async def scenario() -> None:
        cfg = settings()
        db = mongomock.MongoClient(tz_aware=True).db
        current = datetime.now(UTC)
        user_id = db.users.insert_one({"email": EMAIL, "google_sub": "verified-sub", "disabled": False}).inserted_id
        session_id = create_session(db.sessions, user_id, now=current)
        monkeypatch.setattr(auth_routes, "get_database", lambda _settings: db)
        app = create_app(cfg, mcp_auth_service=FakeMcpAuth())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                client.cookies.set("session", session_id)
                no_origin = await client.post("/api/auth/logout")
                bad_origin = await client.post("/api/auth/logout", headers={"Origin": "https://attacker.test"})
                response = await client.post("/api/auth/logout", headers={"Origin": cfg.frontend_origin})
        assert no_origin.status_code == 403
        assert bad_origin.status_code == 403
        assert response.status_code == 204
        assert db.sessions.find_one({"user_id": user_id})["revoked_at"] is not None
        assert 'session="";' in response.headers["set-cookie"]
        assert "Max-Age=0" in response.headers["set-cookie"]

    run(scenario())


def test_browser_session_cookie_does_not_authenticate_mcp(monkeypatch) -> None:
    async def scenario() -> None:
        db = mongomock.MongoClient(tz_aware=True).db
        monkeypatch.setattr(auth_routes, "get_database", lambda _settings: db)
        app = create_app(settings(), mcp_auth_service=FakeMcpAuth())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                response = await client.post(
                    "/mcp",
                    headers={"Cookie": "session=opaque-cookie", "Accept": "application/json, text/event-stream"},
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                )
        assert response.status_code == 401

    run(scenario())
