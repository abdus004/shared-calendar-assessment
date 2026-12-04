"""Unit tests for OAuth state, Google identity, token storage, and refresh."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import sys
import threading
import types
from datetime import UTC, datetime, timedelta

import httpx
import mongomock
import pytest
from cryptography.fernet import Fernet

from app.config import Settings
from app.security import oauth_google as oauth
from app.security.sessions import create_session, find_active_session, revoke_session, session_digest
from app.security.user_email_index import NORMALIZED_EMAIL_FIELD, ensure_user_email_index


NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
EMAIL = "alice@example.test"
SUB = "verified-google-subject"


def config(**overrides) -> Settings:
    return Settings(
        _env_file=None,
        google_client_id="client-id",
        google_client_secret="client-secret",
        oauth_redirect_uri="http://localhost:5173/api/auth/google/callback",
        frontend_origin="http://localhost:5173",
        fernet_key=Fernet.generate_key().decode("ascii"),
        shared_calendar_id="shared-calendar@example.test",
        allowed_emails=EMAIL,
        **overrides,
    )


def verified_identity(claims: dict | None = None) -> oauth.VerifiedGoogleIdentity:
    values = claims or {
        "iss": "https://accounts.google.com",
        "aud": "client-id",
        "exp": (NOW + timedelta(hours=1)).timestamp(),
        "sub": SUB,
        "email": EMAIL,
        "email_verified": True,
        "name": "Alice Example",
    }
    return oauth.VerifiedGoogleIdentity(values, oauth._VERIFICATION_PROOF)


def user_collection():
    users = mongomock.MongoClient(tz_aware=True).db.users
    ensure_user_email_index(users)
    return users


def test_pkce_pair_and_authorization_parameters() -> None:
    verifier, challenge = oauth.create_pkce_pair()
    import base64

    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert challenge == expected
    url = oauth.build_authorization_url(config(), "state-value", challenge)
    assert "code_challenge_method=S256" in url
    assert "access_type=offline" in url
    assert "prompt=consent" in url
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A5173%2Fapi%2Fauth%2Fgoogle%2Fcallback" in url


def test_state_is_server_stored_expiring_and_single_use() -> None:
    states = mongomock.MongoClient(tz_aware=True).db.oauth_states
    state, challenge, state_hash = oauth.new_oauth_state(states, now=NOW)
    stored = states.find_one({"state_hash": state_hash})
    assert state not in str(stored)
    assert challenge
    assert stored["expires_at"] == NOW + timedelta(minutes=10)
    assert oauth.consume_oauth_state(states, state, now=NOW + timedelta(minutes=9)) == stored["code_verifier"]
    assert oauth.consume_oauth_state(states, state, now=NOW + timedelta(minutes=9)) is None


def test_expired_oauth_state_is_rejected() -> None:
    states = mongomock.MongoClient(tz_aware=True).db.oauth_states
    state, _, _ = oauth.new_oauth_state(states, now=NOW)
    assert oauth.consume_oauth_state(states, state, now=NOW + timedelta(minutes=10)) is None


def test_official_verifier_claim_validation_and_verified_wrapper(monkeypatch: pytest.MonkeyPatch) -> None:
    current = datetime.now(UTC)
    calls: dict[str, object] = {}
    google = types.ModuleType("google")
    google.__path__ = []
    auth = types.ModuleType("google.auth")
    auth.__path__ = []
    transport = types.ModuleType("google.auth.transport")
    transport.__path__ = []
    requests = types.ModuleType("google.auth.transport.requests")
    requests.Request = lambda: "request"
    oauth2 = types.ModuleType("google.oauth2")
    oauth2.__path__ = []
    id_token = types.ModuleType("google.oauth2.id_token")

    def verifier(token, request, audience):
        calls.update(token=token, request=request, audience=audience)
        return {
            "iss": "https://accounts.google.com",
            "aud": audience,
            "exp": (current + timedelta(hours=1)).timestamp(),
            "sub": SUB,
            "email": EMAIL,
            "email_verified": True,
        }

    id_token.verify_oauth2_token = verifier
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.auth", auth)
    monkeypatch.setitem(sys.modules, "google.auth.transport", transport)
    monkeypatch.setitem(sys.modules, "google.auth.transport.requests", requests)
    monkeypatch.setitem(sys.modules, "google.oauth2", oauth2)
    monkeypatch.setitem(sys.modules, "google.oauth2.id_token", id_token)
    identity = oauth.verify_google_id_token("opaque-id-token", "client-id")
    assert isinstance(identity, oauth.VerifiedGoogleIdentity)
    assert calls == {"token": "opaque-id-token", "request": "request", "audience": "client-id"}

    for invalid in (
        {"iss": "attacker", "aud": "client-id", "exp": current.timestamp() + 10, "sub": SUB, "email": EMAIL, "email_verified": True},
        {"iss": "https://accounts.google.com", "aud": "other", "exp": current.timestamp() + 10, "sub": SUB, "email": EMAIL, "email_verified": True},
        {"iss": "https://accounts.google.com", "aud": "client-id", "exp": current.timestamp() - 1, "sub": SUB, "email": EMAIL, "email_verified": True},
        {"iss": "https://accounts.google.com", "aud": "client-id", "exp": current.timestamp() + 10, "sub": SUB, "email": EMAIL, "email_verified": False},
    ):
        id_token.verify_oauth2_token = lambda token, request, audience, value=invalid: value
        with pytest.raises(oauth.OAuthRequestError):
            oauth.verify_google_id_token("test", "client-id")

    id_token.verify_oauth2_token = lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("invalid signature"))
    with pytest.raises(ValueError):
        oauth.verify_google_id_token("bad", "client-id")


def test_invalid_verified_claims_cannot_create_or_update_user(monkeypatch: pytest.MonkeyPatch) -> None:
    current = datetime.now(UTC)
    google = types.ModuleType("google")
    google.__path__ = []
    auth = types.ModuleType("google.auth")
    auth.__path__ = []
    transport = types.ModuleType("google.auth.transport")
    transport.__path__ = []
    requests = types.ModuleType("google.auth.transport.requests")
    requests.Request = lambda: object()
    oauth2 = types.ModuleType("google.oauth2")
    oauth2.__path__ = []
    id_token = types.ModuleType("google.oauth2.id_token")
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.auth", auth)
    monkeypatch.setitem(sys.modules, "google.auth.transport", transport)
    monkeypatch.setitem(sys.modules, "google.auth.transport.requests", requests)
    monkeypatch.setitem(sys.modules, "google.oauth2", oauth2)
    monkeypatch.setitem(sys.modules, "google.oauth2.id_token", id_token)

    users = user_collection()
    existing_id = users.insert_one(
        {"email": EMAIL, NORMALIZED_EMAIL_FIELD: EMAIL, "google_sub": SUB, "disabled": False, "marker": "unchanged"}
    ).inserted_id
    valid = {
        "iss": "https://accounts.google.com",
        "aud": "client-id",
        "exp": (current + timedelta(minutes=5)).timestamp(),
        "sub": SUB,
        "email": EMAIL,
        "email_verified": True,
    }
    invalid_claims = [
        {**valid, "iss": "https://attacker.test"},
        {**valid, "aud": "other-client"},
        {**valid, "exp": (current - timedelta(seconds=1)).timestamp()},
        {**valid, "email_verified": False},
        {**valid, "email": ""},
        {**valid, "sub": ""},
    ]
    for claims in invalid_claims:
        id_token.verify_oauth2_token = lambda *args, value=claims, **kwargs: value
        with pytest.raises(oauth.OAuthRequestError):
            identity = oauth.verify_google_id_token("forged-or-invalid", "client-id")
            oauth.persist_verified_user(
                users,
                identity,
                {"access_token": "should-not-store", "expires_in": 3600},
                "writer",
                config(),
                now=NOW,
            )
        assert users.count_documents({}) == 1
        unchanged = users.find_one({"_id": existing_id})
        assert unchanged["google_sub"] == SUB and unchanged["marker"] == "unchanged"

    id_token.verify_oauth2_token = lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("forged signature"))
    with pytest.raises(ValueError):
        identity = oauth.verify_google_id_token("forged-signature", "client-id")
        oauth.persist_verified_user(
            users,
            identity,
            {"access_token": "should-not-store", "expires_in": 3600},
            "writer",
            config(),
            now=NOW,
        )
    assert users.find_one({"_id": existing_id})["marker"] == "unchanged"


def test_allowlist_rejection_cannot_create_or_update_user() -> None:
    users = user_collection()
    existing_id = users.insert_one(
        {"email": EMAIL, NORMALIZED_EMAIL_FIELD: EMAIL, "google_sub": SUB, "disabled": False, "marker": "unchanged"}
    ).inserted_id
    claims = {**verified_identity().claims, "email": "other@example.test"}
    with pytest.raises(PermissionError, match="allow-listed"):
        oauth.persist_verified_user(
            users,
            verified_identity(claims),
            {"access_token": "should-not-store", "expires_in": 3600},
            "writer",
            config(),
            now=NOW,
        )
    assert users.count_documents({}) == 1
    assert users.find_one({"_id": existing_id})["marker"] == "unchanged"


def test_google_token_exchange_and_calendar_role_are_mocked() -> None:
    cfg = config()

    async def exchange_handler(request: httpx.Request) -> httpx.Response:
        content = request.content.decode("ascii")
        assert "code_verifier=verifier-value" in content
        assert "redirect_uri=http%3A%2F%2Flocalhost" in content
        assert "client_secret=client-secret" in content
        return httpx.Response(200, json={"access_token": "mock-access", "id_token": "mock-id", "expires_in": 3600})

    async def calendar_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer mock-access"
        assert request.url.raw_path.endswith(b"shared-calendar%40example.test")
        return httpx.Response(200, json={"accessRole": "reader"})

    async def scenario() -> None:
        tokens = await oauth.exchange_code(
            cfg, "authorization-code", "verifier-value", transport=httpx.MockTransport(exchange_handler)
        )
        assert tokens["id_token"] == "mock-id"
        role = await oauth.fetch_calendar_role(
            "mock-access", "shared-calendar@example.test", transport=httpx.MockTransport(calendar_handler)
        )
        assert role == "reader"

    asyncio.run(scenario())


def test_unverified_mapping_cannot_write_google_subject() -> None:
    users = user_collection()
    with pytest.raises(ValueError, match="verified Google identity"):
        oauth.persist_verified_user(
            users,
            {"email": EMAIL, "sub": SUB, "email_verified": True},
            {"access_token": "access", "expires_in": 3600},
            "writer",
            config(),
            now=NOW,
        )
    assert users.count_documents({}) == 0


def test_verified_identity_persists_subject_and_encrypted_tokens() -> None:
    users = user_collection()
    cfg = config()
    user = oauth.persist_verified_user(
        users,
        verified_identity(),
        {"access_token": "access-secret", "expires_in": 3600, "refresh_token": "refresh-secret", "refresh_token_expires_in": 604800},
        "writer",
        cfg,
        now=NOW,
    )
    stored = users.find_one({"_id": user["_id"]})
    assert stored["google_sub"] == SUB
    assert stored["email"] == EMAIL
    assert stored["disabled"] is False
    assert stored["access_role"] == "writer"
    assert "access-secret" not in str(stored)
    assert "refresh-secret" not in str(stored)
    assert oauth.decrypt_token(stored["refresh_token_encrypted"], cfg) == "refresh-secret"
    assert oauth.decrypt_token(stored["access_token_encrypted"], cfg) == "access-secret"
    assert stored["refresh_expires_at"] == NOW + timedelta(seconds=604800)


@pytest.mark.parametrize(
    ("subjects", "expected_successes", "expected_rejections"),
    [
        ((SUB, SUB), 2, 0),
        ((SUB, "other-verified-subject"), 1, 1),
    ],
)
def test_concurrent_first_login_is_unique_and_subject_bound(
    subjects, expected_successes: int, expected_rejections: int
) -> None:
    actual_users = user_collection()
    barrier = threading.Barrier(2)
    local = threading.local()

    class SnapshotCursor:
        def __init__(self, records):
            self.records = records

        def limit(self, count):
            self.records = self.records[:count]
            return self

        def __iter__(self):
            return iter(self.records)

    class RacingUsers:
        """Make both initial normalized-email reads observe an empty collection."""

        def find(self, query, *args, **kwargs):
            cursor = actual_users.find(query, *args, **kwargs)
            if query == {NORMALIZED_EMAIL_FIELD: EMAIL} and not getattr(local, "initial_read_done", False):
                snapshot = list(cursor.limit(2))
                local.initial_read_done = True
                barrier.wait(timeout=5)
                return SnapshotCursor(snapshot)
            return cursor

        def __getattr__(self, name):
            return getattr(actual_users, name)

    users = RacingUsers()
    token_data = {"access_token": "race-access", "expires_in": 3600}

    def login(subject: str):
        claims = {**verified_identity().claims, "sub": subject}
        try:
            return oauth.persist_verified_user(
                users,
                verified_identity(claims),
                token_data,
                "writer",
                config(),
                now=NOW,
            )
        except PermissionError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(login, subjects))

    successful = [outcome for outcome in outcomes if isinstance(outcome, dict)]
    rejected = [outcome for outcome in outcomes if isinstance(outcome, PermissionError)]
    assert len(successful) == expected_successes
    assert len(rejected) == expected_rejections
    assert actual_users.count_documents({}) == 1
    assert {outcome["_id"] for outcome in successful} == {
        actual_users.find_one({NORMALIZED_EMAIL_FIELD: EMAIL})["_id"]
    }
def test_existing_user_subject_mismatch_and_allowlist_are_rejected() -> None:
    users = user_collection()
    users.insert_one({"email": EMAIL, NORMALIZED_EMAIL_FIELD: EMAIL, "google_sub": "other-subject", "disabled": False})
    with pytest.raises(PermissionError, match="does not match"):
        oauth.persist_verified_user(users, verified_identity(), {"access_token": "a", "expires_in": 60}, "writer", config(), now=NOW)
    with pytest.raises(PermissionError, match="allow-listed"):
        oauth.persist_verified_user(users, verified_identity({**verified_identity().claims, "email": "other@example.test"}), {"access_token": "a", "expires_in": 60}, "writer", config(), now=NOW)


def test_refresh_token_is_preserved_when_google_omits_a_new_one() -> None:
    users = user_collection()
    cfg = config()
    original = oauth.persist_verified_user(
        users,
        verified_identity(),
        {"access_token": "access1", "expires_in": 3600, "refresh_token": "refresh-secret"},
        "writer",
        cfg,
        now=NOW,
    )
    prior = original["refresh_token_encrypted"]
    again = oauth.persist_verified_user(
        users,
        verified_identity(),
        {"access_token": "access2", "expires_in": 3600},
        "writer",
        cfg,
        now=NOW + timedelta(minutes=2),
    )
    assert again["refresh_token_encrypted"] == prior


@pytest.mark.parametrize("invalid_ttl", [0, -1, "604800", True])
def test_invalid_refresh_expiry_does_not_receive_testing_mode_fallback(invalid_ttl) -> None:
    users = user_collection()
    with pytest.raises(oauth.OAuthRequestError, match="expiry is invalid"):
        oauth.persist_verified_user(
            users,
            verified_identity(),
            {
                "access_token": "access",
                "expires_in": 3600,
                "refresh_token": "refresh",
                "refresh_token_expires_in": invalid_ttl,
            },
            "writer",
            config(),
            now=NOW,
        )
    assert users.count_documents({}) == 0


def test_read_only_calendar_roles_never_grant_write_permission() -> None:
    assert oauth.calendar_write_allowed("owner")
    assert oauth.calendar_write_allowed("writer")
    for role in ("reader", "freeBusyReader", "unknown"):
        assert not oauth.calendar_write_allowed(role)
        with pytest.raises(PermissionError):
            oauth.require_calendar_write_access(role)


def test_session_cookie_value_is_not_stored_and_expiry_logout_work() -> None:
    sessions = mongomock.MongoClient(tz_aware=True).db.sessions
    opaque_id = create_session(sessions, "user-1", now=NOW)
    record = sessions.find_one({"session_id_hash": session_digest(opaque_id)})
    assert record is not None
    assert opaque_id not in str(record)
    assert record["expires_at"] == NOW + timedelta(hours=24)
    assert find_active_session(sessions, opaque_id, now=NOW + timedelta(hours=23))
    assert find_active_session(sessions, opaque_id, now=NOW + timedelta(hours=24)) is None
    assert revoke_session(sessions, opaque_id, now=NOW + timedelta(minutes=1))
    assert find_active_session(sessions, opaque_id, now=NOW + timedelta(minutes=2)) is None


def test_session_missing_revoked_at_is_rejected_and_not_revoked_as_active() -> None:
    sessions = mongomock.MongoClient(tz_aware=True).db.sessions
    opaque_id = create_session(sessions, "user-1", now=NOW)
    record = sessions.find_one({"session_id_hash": session_digest(opaque_id)})
    del record["revoked_at"]
    sessions.replace_one({"_id": record["_id"]}, record)

    assert find_active_session(sessions, opaque_id, now=NOW) is None
    assert not revoke_session(sessions, opaque_id, now=NOW + timedelta(minutes=1))


def test_session_ttl_configuration_cannot_violate_24_hour_contract() -> None:
    with pytest.raises(ValueError, match="must be exactly 24"):
        Settings(_env_file=None, session_ttl_hours=48)


def test_refresh_uses_cached_token_when_more_than_sixty_seconds_remain() -> None:
    users = user_collection()
    cfg = config()
    user_id = users.insert_one(
        {
            "access_token_encrypted": oauth.encrypt_token("cached", cfg),
            "access_token_expires_at": NOW + timedelta(seconds=61),
            "refresh_token_encrypted": oauth.encrypt_token("refresh", cfg),
            "refresh_expires_at": NOW + timedelta(days=3),
            "needs_reauth": False,
        }
    ).inserted_id
    token, _ = asyncio.run(oauth.get_valid_access_token(users, user_id, cfg, now=NOW))
    assert token == "cached"


def test_refresh_success_and_invalid_grant(monkeypatch: pytest.MonkeyPatch) -> None:
    users = user_collection()
    cfg = config()
    user_id = users.insert_one(
        {
            "access_token_encrypted": oauth.encrypt_token("old", cfg),
            "access_token_expires_at": NOW + timedelta(seconds=20),
            "refresh_token_encrypted": oauth.encrypt_token("refresh-secret", cfg),
            "refresh_expires_at": NOW + timedelta(days=4),
            "needs_reauth": False,
        }
    ).inserted_id

    async def successful_refresh(request: httpx.Request) -> httpx.Response:
        assert b"refresh-secret" in request.content
        return httpx.Response(200, json={"access_token": "new-access", "expires_in": 3600})

    token, _ = asyncio.run(oauth.get_valid_access_token(users, user_id, cfg, now=NOW, transport=httpx.MockTransport(successful_refresh)))
    assert token == "new-access"
    saved = users.find_one({"_id": user_id})
    assert oauth.decrypt_token(saved["access_token_encrypted"], cfg) == "new-access"
    assert "new-access" not in str(saved)

    users.update_one({"_id": user_id}, {"$set": {"access_token_expires_at": NOW + timedelta(seconds=20)}})

    async def stale_invalid_grant(request: httpx.Request) -> httpx.Response:
        users.update_one(
            {"_id": user_id},
            {
                "$set": {
                    "access_token_encrypted": oauth.encrypt_token("concurrent-access", cfg),
                    "access_token_expires_at": NOW + timedelta(minutes=5),
                }
            },
        )
        return httpx.Response(400, json={"error": "invalid_grant"})

    token, _ = asyncio.run(
        oauth.get_valid_access_token(
            users, user_id, cfg, now=NOW, transport=httpx.MockTransport(stale_invalid_grant)
        )
    )
    assert token == "concurrent-access"

    users.update_one({"_id": user_id}, {"$set": {"access_token_expires_at": NOW, "needs_reauth": False}})

    async def invalid_grant(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant", "error_description": "secret detail"})

    with pytest.raises(oauth.ReauthRequired, match="reauth_required"):
        asyncio.run(oauth.get_valid_access_token(users, user_id, cfg, now=NOW, transport=httpx.MockTransport(invalid_grant)))
    saved = users.find_one({"_id": user_id})
    assert saved["needs_reauth"] is True
    assert "refresh_token_encrypted" not in saved
    assert "access_token_encrypted" not in saved


def test_expired_refresh_token_clears_cached_tokens_and_requires_reauth() -> None:
    users = user_collection()
    cfg = config()
    user_id = users.insert_one(
        {
            "refresh_token_encrypted": oauth.encrypt_token("expired-refresh", cfg),
            "refresh_expires_at": NOW - timedelta(seconds=1),
            "access_token_encrypted": oauth.encrypt_token("stale-access", cfg),
            "access_token_expires_at": NOW - timedelta(seconds=1),
            "needs_reauth": False,
        }
    ).inserted_id
    with pytest.raises(oauth.ReauthRequired):
        asyncio.run(oauth.get_valid_access_token(users, user_id, cfg, now=NOW))
    saved = users.find_one({"_id": user_id})
    assert saved["needs_reauth"] is True
    assert "refresh_token_encrypted" not in saved
    assert "access_token_encrypted" not in saved
