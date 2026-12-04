"""Unit coverage for Mongo-backed MCP credential lifecycle and identity checks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import mongomock
import pytest

from app.config import Settings
from app.db import MongoConfigurationError, get_database
from app.security.crypto import PepperConfigurationError, hmac_mcp_key
from app.security.user_email_index import NORMALIZED_EMAIL_FIELD
from app.security.mcp_keys import (
    McpAuthUnavailable,
    McpCredentialIndexError,
    MongoMcpAuthService,
    authenticate_mcp_bearer,
    ensure_mcp_credential_indexes,
    issue_mcp_key,
    parse_mcp_bearer,
    revoke_mcp_key,
)


NOW = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
PEPPER = "unit-test-pepper-value-at-least-32-bytes"
EMAIL = "alice@example.test"
GOOGLE_SUB = "google-subject-123"
KEY_ID = "0123456789abcdef"
SECRET_BYTES = b"s" * 32
MISSING = object()


def _database(user_changes: dict | None = None):
    client = mongomock.MongoClient(tz_aware=True)
    database = client["mcp_auth_test"]
    user_id = database["users"].insert_one(
        {"email": EMAIL, "google_sub": GOOGLE_SUB, "disabled": False}
    ).inserted_id
    issued = issue_mcp_key(
        EMAIL,
        "pytest",
        database["users"],
        database["mcp_credentials"],
        pepper=PEPPER,
        allowed_emails=frozenset({EMAIL}),
        now=NOW,
        key_id_factory=lambda: KEY_ID,
        secret_bytes_factory=lambda size: SECRET_BYTES,
    )
    if user_changes:
        database["users"].update_one({"_id": user_id}, {"$set": user_changes})
    return database, user_id, issued


def _authenticate(database, token: str, *, now: datetime = NOW, allowlist: frozenset[str] | None = None):
    return authenticate_mcp_bearer(
        f"Bearer {token}",
        database["mcp_credentials"],
        database["users"],
        pepper=PEPPER,
        allowed_emails=allowlist if allowlist is not None else frozenset({EMAIL}),
        now=now,
    )


def test_token_parser_requires_approved_format() -> None:
    database, _, issued = _database()
    assert parse_mcp_bearer(f"Bearer {issued.plaintext_key}") == (KEY_ID, issued.plaintext_key)
    for header in (
        None,
        "Basic token",
        "Bearer malformed",
        "Bearer mcp__" + "s" * 43,
        "Bearer mcp_0123456789abcdef_short",
        f"Bearer {issued.plaintext_key} extra",
    ):
        assert parse_mcp_bearer(header) is None
    assert _authenticate(database, "mcp_ffffffffffffffff_" + "s" * 43) is None


def test_valid_key_resolves_only_the_stored_user_and_updates_last_used() -> None:
    database, user_id, issued = _database()
    principal = _authenticate(database, issued.plaintext_key)
    row = database["mcp_credentials"].find_one({"key_id": KEY_ID})
    assert principal is not None
    assert principal.user_id == user_id
    assert principal.user_email == EMAIL
    assert principal.google_sub == GOOGLE_SUB
    assert row["last_used_at"] == NOW


def test_plaintext_key_is_not_stored_and_expiry_is_thirty_days() -> None:
    database, _, issued = _database()
    row = database["mcp_credentials"].find_one({"key_id": KEY_ID})
    assert issued.expires_at == NOW + timedelta(days=30)
    assert row["key_hash"] == hmac_mcp_key(issued.plaintext_key, PEPPER)
    assert row["key_hash"] != issued.plaintext_key
    assert set(row) >= {
        "key_id", "key_hash", "user_id", "user_email", "google_sub", "label",
        "created_at", "expires_at", "revoked_at", "last_used_at",
    }
    assert not any(name in row for name in ("secret", "plaintext_key", "token"))


def test_wrong_secret_and_stored_hash_mismatch_are_rejected() -> None:
    database, _, issued = _database()
    altered = issued.plaintext_key[:-1] + ("A" if issued.plaintext_key[-1] != "A" else "B")
    assert parse_mcp_bearer(f"Bearer {altered}") is not None
    assert _authenticate(database, altered) is None

    database["mcp_credentials"].update_one({"key_id": KEY_ID}, {"$set": {"key_hash": "a" * 64}})
    assert _authenticate(database, issued.plaintext_key) is None


def test_expired_and_revoked_credentials_are_rejected() -> None:
    database, _, issued = _database()
    database["mcp_credentials"].update_one({"key_id": KEY_ID}, {"$set": {"expires_at": NOW}})
    assert _authenticate(database, issued.plaintext_key) is None

    database, _, issued = _database()
    database["mcp_credentials"].update_one({"key_id": KEY_ID}, {"$set": {"revoked_at": NOW}})
    assert _authenticate(database, issued.plaintext_key) is None


def test_credential_missing_revoked_at_is_rejected_and_not_revoked_as_active() -> None:
    database, _, issued = _database()
    credential = database["mcp_credentials"].find_one({"key_id": KEY_ID})
    del credential["revoked_at"]
    database["mcp_credentials"].replace_one({"_id": credential["_id"]}, credential)

    assert _authenticate(database, issued.plaintext_key) is None
    assert not revoke_mcp_key(database["mcp_credentials"], KEY_ID, now=NOW + timedelta(minutes=1))


@pytest.mark.parametrize(
    ("user_changes", "allowlist"),
    [
        ({"disabled": True}, frozenset({EMAIL})),
        ({}, frozenset()),
        ({"google_sub": "changed-google-sub"}, frozenset({EMAIL})),
        ({"email": "changed@example.test"}, frozenset({EMAIL})),
    ],
)
def test_disabled_disallowed_or_changed_user_binding_is_rejected(user_changes, allowlist) -> None:
    database, _, issued = _database(user_changes)
    assert _authenticate(database, issued.plaintext_key, allowlist=allowlist) is None


@pytest.mark.parametrize("disabled", [MISSING, None, "false", 0, 1, [], {}])
def test_authentication_rejects_missing_or_malformed_disabled_field(disabled) -> None:
    database, _, issued = _database()
    if disabled is MISSING:
        database["users"].update_one({"email": EMAIL}, {"$unset": {"disabled": ""}})
    else:
        database["users"].update_one({"email": EMAIL}, {"$set": {"disabled": disabled}})
    assert _authenticate(database, issued.plaintext_key) is None


@pytest.mark.parametrize("disabled", [MISSING, None, "false", 0, 1, [], {}])
def test_issuance_rejects_missing_or_malformed_disabled_field(disabled) -> None:
    client = mongomock.MongoClient(tz_aware=True)
    users = client.db.users
    user = {"email": EMAIL, "google_sub": GOOGLE_SUB}
    if disabled is not MISSING:
        user["disabled"] = disabled
    users.insert_one(user)
    with pytest.raises(ValueError, match="disabled field must be a boolean"):
        issue_mcp_key(
            EMAIL,
            None,
            users,
            client.db.mcp_credentials,
            pepper=PEPPER,
            allowed_emails=frozenset({EMAIL}),
            now=NOW,
        )


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [("email", None), ("email", "  "), ("email", 23), ("google_sub", None), ("google_sub", " "), ("google_sub", 42)],
)
def test_issuance_rejects_missing_or_malformed_identity_fields(field, bad_value) -> None:
    client = mongomock.MongoClient(tz_aware=True)
    user = {"email": EMAIL, "google_sub": GOOGLE_SUB, "disabled": False}
    user[field] = bad_value
    client.db.users.insert_one(user)
    expected_message = "exactly one existing user" if field == "email" else "identity fields"
    with pytest.raises(ValueError, match=expected_message):
        issue_mcp_key(
            EMAIL,
            None,
            client.db.users,
            client.db.mcp_credentials,
            pepper=PEPPER,
            allowed_emails=frozenset({EMAIL}),
            now=NOW,
        )


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [("email", None), ("email", "  "), ("email", 23), ("google_sub", None), ("google_sub", " "), ("google_sub", 42)],
)
def test_authentication_rejects_malformed_current_identity_fields(field, bad_value) -> None:
    database, _, issued = _database()
    database["users"].update_one({"email": EMAIL}, {"$set": {field: bad_value}})
    assert _authenticate(database, issued.plaintext_key) is None


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [("user_email", MISSING), ("user_email", None), ("google_sub", MISSING), ("google_sub", " ")],
)
def test_authentication_rejects_missing_or_malformed_credential_identity(field, bad_value) -> None:
    database, _, issued = _database()
    update = {"$unset": {field: ""}} if bad_value is MISSING else {"$set": {field: bad_value}}
    database["mcp_credentials"].update_one({"key_id": KEY_ID}, update)
    assert _authenticate(database, issued.plaintext_key) is None


def test_missing_associated_user_is_rejected() -> None:
    database, user_id, issued = _database()
    database["users"].delete_one({"_id": user_id})
    assert _authenticate(database, issued.plaintext_key) is None


def test_constant_time_digest_comparison_is_used(monkeypatch) -> None:
    import app.security.mcp_keys as keys

    database, _, issued = _database()
    calls: list[tuple[str, str]] = []
    original = keys.hmac.compare_digest

    def checked_compare(left: str, right: str) -> bool:
        calls.append((left, right))
        return original(left, right)

    monkeypatch.setattr(keys.hmac, "compare_digest", checked_compare)
    assert _authenticate(database, issued.plaintext_key) is not None
    assert calls
    assert any(left == hmac_mcp_key(issued.plaintext_key, PEPPER) for left, _ in calls)


def test_issuance_refuses_missing_ambiguous_unverified_or_disallowed_users() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    users = client.db.users
    credentials = client.db.mcp_credentials
    args = dict(pepper=PEPPER, allowed_emails=frozenset({EMAIL}), now=NOW)

    with pytest.raises(ValueError, match="exactly one existing user"):
        issue_mcp_key(EMAIL, None, users, credentials, **args)

    users.insert_one({"email": EMAIL, "disabled": False})
    with pytest.raises(ValueError, match="identity fields"):
        issue_mcp_key(EMAIL, None, users, credentials, **args)

    users.delete_many({})
    users.insert_many(
        [
            {"email": EMAIL, "google_sub": GOOGLE_SUB},
            {"email": EMAIL.upper(), "google_sub": "another-subject"},
        ]
    )
    with pytest.raises(ValueError, match="exactly one existing user"):
        issue_mcp_key(EMAIL, None, users, credentials, **args)

    with pytest.raises(ValueError, match="allow-listed"):
        issue_mcp_key("bob@example.test", None, users, credentials, **args)

    users.delete_many({})
    users.insert_one({"email": EMAIL, "google_sub": GOOGLE_SUB, "disabled": True})
    with pytest.raises(ValueError, match="disabled users"):
        issue_mcp_key(EMAIL, None, users, credentials, **args)


def test_issuance_retries_key_id_collisions_without_persisting_plaintext() -> None:
    database, _, _ = _database()
    # The first generated ID collides; the second is unique.
    ids = iter((KEY_ID, "fedcba9876543210"))
    issued = issue_mcp_key(
        EMAIL,
        "second key",
        database["users"],
        database["mcp_credentials"],
        pepper=PEPPER,
        allowed_emails=frozenset({EMAIL}),
        now=NOW,
        key_id_factory=lambda: next(ids),
        secret_bytes_factory=lambda size: b"z" * size,
    )
    assert issued.key_id == "fedcba9876543210"
    row = database["mcp_credentials"].find_one({"key_id": issued.key_id})
    assert row["key_hash"] == hmac_mcp_key(issued.plaintext_key, PEPPER)
    assert issued.plaintext_key not in str(row)


def test_revocation_is_immediate_and_idempotent() -> None:
    database, _, issued = _database()
    assert _authenticate(database, issued.plaintext_key) is not None
    assert revoke_mcp_key(database["mcp_credentials"], KEY_ID, now=NOW + timedelta(minutes=1))
    assert _authenticate(database, issued.plaintext_key, now=NOW + timedelta(minutes=1)) is None
    assert not revoke_mcp_key(database["mcp_credentials"], KEY_ID, now=NOW + timedelta(minutes=2))


def test_unique_key_id_index_rejects_existing_duplicate_rows() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    credentials = client.db.mcp_credentials
    credentials.insert_many([{"key_id": KEY_ID}, {"key_id": KEY_ID}])
    with pytest.raises(McpCredentialIndexError, match="duplicate MCP credential"):
        ensure_mcp_credential_indexes(credentials)
    assert not any(index.get("unique") for index in credentials.index_information().values())


def test_unique_key_id_index_is_created_and_verified() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    credentials = client.db.mcp_credentials
    ensure_mcp_credential_indexes(credentials)
    info = credentials.index_information()["key_id_1"]
    assert info["unique"] is True
    assert info["key"] == [("key_id", 1)]


def test_unique_key_id_index_accepts_the_prior_default_index_name() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    credentials = client.db.mcp_credentials
    credentials.create_index([("key_id", 1)], unique=True)
    ensure_mcp_credential_indexes(credentials)
    assert credentials.index_information()["key_id_1"]["unique"] is True


def test_non_unique_key_id_index_fails_closed() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    credentials = client.db.mcp_credentials
    credentials.create_index([("key_id", 1)])
    with pytest.raises(McpCredentialIndexError, match="index is not unique"):
        ensure_mcp_credential_indexes(credentials)


def test_partial_unique_key_id_index_fails_closed() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    credentials = client.db.mcp_credentials
    credentials.create_index(
        [("key_id", 1)],
        unique=True,
        partialFilterExpression={"revoked_at": None},
    )
    with pytest.raises(McpCredentialIndexError, match="must not be partial"):
        ensure_mcp_credential_indexes(credentials)


def test_index_creation_failure_blocks_auth_service_startup() -> None:
    import asyncio

    from pymongo.errors import OperationFailure
    from app.main import create_app

    class FailingIndexCollection:
        def aggregate(self, pipeline):
            return []

        def index_information(self):
            return {}

        def create_index(self, *args, **kwargs):
            raise OperationFailure("index unavailable")

    settings = Settings(_env_file=None, mcp_key_pepper=PEPPER)
    service = MongoMcpAuthService(
        settings,
        database_provider=lambda _settings: {"mcp_credentials": FailingIndexCollection()},
    )
    application = create_app(settings, mcp_auth_service=service)

    async def scenario() -> None:
        with pytest.raises(McpAuthUnavailable, match="index initialization failed"):
            async with application.router.lifespan_context(application):
                pytest.fail("application startup must stop before serving MCP")

    asyncio.run(scenario())


def test_partial_unique_index_blocks_application_startup() -> None:
    import asyncio

    from app.main import create_app

    client = mongomock.MongoClient(tz_aware=True)
    credentials = client.db.mcp_credentials
    credentials.create_index(
        [("key_id", 1)],
        unique=True,
        partialFilterExpression={"revoked_at": None},
    )
    settings = Settings(_env_file=None, mcp_key_pepper=PEPPER)
    service = MongoMcpAuthService(
        settings,
        database_provider=lambda _settings: {"mcp_credentials": credentials},
    )
    application = create_app(settings, mcp_auth_service=service)

    async def scenario() -> None:
        with pytest.raises(McpAuthUnavailable, match="must not be partial"):
            async with application.router.lifespan_context(application):
                pytest.fail("application startup must reject a partial unique index")

    asyncio.run(scenario())


def test_duplicate_normalized_user_emails_block_startup_without_changing_users() -> None:
    client = mongomock.MongoClient(tz_aware=True)
    database = client.db
    first = database.users.insert_one(
        {"email": "Alice@example.test", "google_sub": "subject-a", "disabled": False}
    ).inserted_id
    second = database.users.insert_one(
        {"email": "alice@example.test ", "google_sub": "subject-b", "disabled": False}
    ).inserted_id
    service = MongoMcpAuthService(
        Settings(_env_file=None, mcp_key_pepper=PEPPER),
        database_provider=lambda _settings: database,
    )

    with pytest.raises(McpAuthUnavailable, match="duplicate normalized user emails"):
        service.initialize()

    first_user = database.users.find_one({"_id": first})
    second_user = database.users.find_one({"_id": second})
    assert NORMALIZED_EMAIL_FIELD not in first_user
    assert NORMALIZED_EMAIL_FIELD not in second_user
    assert database.users.count_documents({}) == 2


def test_user_email_index_failure_blocks_auth_service_startup(monkeypatch) -> None:
    from pymongo.errors import OperationFailure

    database = mongomock.MongoClient(tz_aware=True).db
    database.users.insert_one({"email": EMAIL, "google_sub": GOOGLE_SUB, "disabled": False})
    original_create_index = database.users.create_index

    def fail_user_email_index(keys, **kwargs):
        if keys == [(NORMALIZED_EMAIL_FIELD, 1)]:
            raise OperationFailure("index unavailable")
        return original_create_index(keys, **kwargs)

    monkeypatch.setattr(database.users, "create_index", fail_user_email_index)
    service = MongoMcpAuthService(
        Settings(_env_file=None, mcp_key_pepper=PEPPER),
        database_provider=lambda _settings: database,
    )

    with pytest.raises(McpAuthUnavailable, match="index initialization failed"):
        service.initialize()


def test_revocation_requires_unique_target_and_changes_exactly_one_row() -> None:
    database, _, issued = _database()
    before = database["mcp_credentials"].count_documents({"key_id": KEY_ID})
    assert before == 1
    assert revoke_mcp_key(database["mcp_credentials"], issued.key_id, now=NOW + timedelta(minutes=1))
    assert database["mcp_credentials"].count_documents(
        {"key_id": KEY_ID, "revoked_at": {"$ne": None}}
    ) == 1

    duplicate_client = mongomock.MongoClient(tz_aware=True)
    duplicate_client.db.mcp_credentials.insert_many(
        [{"key_id": KEY_ID, "revoked_at": None}, {"key_id": KEY_ID, "revoked_at": None}]
    )
    with pytest.raises(McpCredentialIndexError):
        revoke_mcp_key(duplicate_client.db.mcp_credentials, KEY_ID, now=NOW)
    assert duplicate_client.db.mcp_credentials.count_documents({"key_id": KEY_ID, "revoked_at": None}) == 2


def test_revocation_winning_before_last_used_cas_rejects_request() -> None:
    database, _, issued = _database()
    credentials = database["mcp_credentials"]
    original_update = credentials.update_one

    class RevokeBeforeUpdate:
        def find_one(self, query):
            return credentials.find_one(query)

        def update_one(self, query, update):
            revoke_mcp_key(credentials, KEY_ID, now=NOW + timedelta(seconds=1))
            return original_update(query, update)

    assert authenticate_mcp_bearer(
        f"Bearer {issued.plaintext_key}",
        RevokeBeforeUpdate(),
        database["users"],
        pepper=PEPPER,
        allowed_emails=frozenset({EMAIL}),
        now=NOW,
    ) is None


def test_database_write_failure_during_authentication_fails_closed() -> None:
    from pymongo.errors import AutoReconnect

    database, _, issued = _database()
    credentials = database["mcp_credentials"]

    class WriteFailingCredentials:
        def find_one(self, query):
            return credentials.find_one(query)

        def update_one(self, query, update):
            raise AutoReconnect("simulated write failure")

    settings = Settings(_env_file=None, mcp_key_pepper=PEPPER, allowed_emails=EMAIL)
    service = MongoMcpAuthService(
        settings,
        database_provider=lambda _settings: {
            "mcp_credentials": WriteFailingCredentials(),
            "users": database["users"],
        },
        now_fn=lambda: NOW,
    )
    with pytest.raises(McpAuthUnavailable, match="database is unavailable"):
        service.authenticate(f"Bearer {issued.plaintext_key}")


def test_production_host_configuration_requires_explicit_non_wildcard_host() -> None:
    from app.mcp_server.server import create_mcp_server

    for kwargs in (
        {"vercel_env": "production"},
        {"vercel_env": "production", "mcp_allowed_hosts": ""},
        {"app_env": "production", "mcp_allowed_hosts": "*"},
        {"vercel_env": "production", "mcp_allowed_hosts": ", ,"},
    ):
        settings = Settings(_env_file=None, **kwargs)
        with pytest.raises(ValueError, match="requires explicit MCP_ALLOWED_HOSTS"):
            create_mcp_server(settings)

    development = Settings(_env_file=None, app_env="development")
    assert development.validate_mcp_host_config() == ["localhost", "127.0.0.1", "testserver"]


def test_missing_pepper_and_mongodb_configuration_fail_clearly() -> None:
    from app.security.mcp_keys import McpAuthUnavailable, MongoMcpAuthService

    with pytest.raises(PepperConfigurationError, match="MCP_KEY_PEPPER"):
        hmac_mcp_key("complete-key", "short")
    with pytest.raises(MongoConfigurationError, match="MONGODB_URI"):
        get_database(Settings(_env_file=None))

    key = f"mcp_{KEY_ID}_" + "s" * 43
    no_pepper = MongoMcpAuthService(
        Settings(_env_file=None, allowed_emails=EMAIL),
        database_provider=lambda _settings: pytest.fail("missing pepper must fail before database access"),
    )
    with pytest.raises(McpAuthUnavailable, match="MCP_KEY_PEPPER"):
        no_pepper.authenticate(f"Bearer {key}")

    no_database_uri = MongoMcpAuthService(
        Settings(_env_file=None, mcp_key_pepper=PEPPER, allowed_emails=EMAIL)
    )
    with pytest.raises(McpAuthUnavailable, match="database is unavailable"):
        no_database_uri.authenticate(f"Bearer {key}")


def test_issue_script_prints_the_plaintext_key_once(monkeypatch, capsys) -> None:
    import scripts.issue_mcp_key as issue_script

    database, _, _ = _database()
    # Keep the script's collection fresh so its user-email check is still exact.
    database["mcp_credentials"].delete_many({})
    settings = Settings(_env_file=None, mcp_key_pepper=PEPPER, allowed_emails=EMAIL)
    monkeypatch.setattr(issue_script, "get_settings", lambda: settings)
    monkeypatch.setattr(issue_script, "get_database", lambda _settings: database)
    monkeypatch.setattr(issue_script.sys, "argv", ["issue_mcp_key.py", EMAIL, "--label", "cli-test"])

    assert issue_script.main() == 0
    captured = capsys.readouterr()
    output = captured.out.strip()
    row = database["mcp_credentials"].find_one({"label": "cli-test"})
    assert output.startswith(f"mcp_{row['key_id']}_")
    assert captured.out.count("mcp_") == 1
    assert "\n" not in output
    assert output not in str(row)


def test_mcp_auth_scope_does_not_cover_browser_auth_paths() -> None:
    from app.mcp_server.asgi import _is_mcp_path

    assert not _is_mcp_path("/auth/logout")
    assert not _is_mcp_path("/auth/google/login")
    assert _is_mcp_path("/mcp")
    assert _is_mcp_path("/mcp/")


def test_audit_action_never_persists_client_controlled_tool_labels() -> None:
    import json

    from app.mcp_server.asgi import _audit_action

    token = f"mcp_{KEY_ID}_{'s' * 43}"
    malicious_tool = _audit_action(
        json.dumps(
            {
                "method": "tools/call",
                "params": {"name": token, "arguments": {}},
            }
        ).encode()
    )
    malicious_method = _audit_action(json.dumps({"method": token}).encode())
    assert malicious_tool == "unknown_tool"
    assert malicious_method == "mcp_request"
