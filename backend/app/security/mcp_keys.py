"""MongoDB-backed MCP key issuance, authentication, and revocation."""

from __future__ import annotations

import contextvars
import hmac
import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Callable, Mapping, Protocol

from pymongo import ASCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.config import Settings
from app.db import MongoConfigurationError, get_database
from app.security.crypto import PepperConfigurationError, hmac_mcp_key
from app.security.user_email_index import UserEmailIndexError, ensure_user_email_index


KEY_ID_PATTERN = re.compile(r"^[0-9a-f]{16}$")
SECRET_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")
DUMMY_HASH = "0" * 64


@dataclass(frozen=True, slots=True)
class McpPrincipal:
    """Identity resolved solely from a verified MCP credential and user record."""

    key_id: str
    user_id: Any
    user_email: str
    google_sub: str


class McpAuthServiceProtocol(Protocol):
    """Interface required by the MCP ASGI authentication middleware."""

    def initialize(self) -> None: ...

    def authenticate(self, authorization: str | None) -> McpPrincipal | None: ...

    def record_audit(self, principal: McpPrincipal, tool: str) -> None: ...


_current_principal: contextvars.ContextVar[McpPrincipal | None] = contextvars.ContextVar(
    "current_mcp_principal", default=None
)


def set_current_mcp_principal(principal: McpPrincipal) -> contextvars.Token:
    """Set the principal for the duration of one ASGI request."""
    return _current_principal.set(principal)


def reset_current_mcp_principal(token: contextvars.Token) -> None:
    """Restore the previous request identity."""
    _current_principal.reset(token)


def get_current_mcp_principal() -> McpPrincipal | None:
    """Read the authenticated principal inside an MCP tool handler."""
    return _current_principal.get()


def get_mcp_pepper(settings: Settings) -> str:
    configured = settings.mcp_key_pepper
    pepper = configured.get_secret_value() if configured else ""
    if len(pepper.encode("utf-8")) < 32:
        raise PepperConfigurationError("MCP_KEY_PEPPER is required and must contain at least 32 bytes")
    return pepper


def parse_mcp_bearer(authorization: str | None) -> tuple[str, str] | None:
    """Return (key_id, complete token) for the approved MCP bearer format."""
    if not authorization:
        return None
    scheme, separator, token = authorization.partition(" ")
    if separator != " " or scheme.casefold() != "bearer":
        return None
    token = token.strip()
    parts = token.split("_", 2)
    if len(parts) != 3 or parts[0] != "mcp":
        return None
    _, key_id, secret = parts
    if not KEY_ID_PATTERN.fullmatch(key_id) or not SECRET_PATTERN.fullmatch(secret):
        return None
    return key_id, token


def _as_utc(value: Any) -> datetime | None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        return None
    return value.astimezone(UTC)


def authenticate_mcp_bearer(
    authorization: str | None,
    credentials: Collection,
    users: Collection,
    *,
    pepper: str,
    allowed_emails: frozenset[str],
    now: datetime,
) -> McpPrincipal | None:
    """Validate a key and user schema without trusting request identity.

    This verifies the stored Google-subject binding only. T-006 must ensure that
    users.google_sub is populated exclusively after Google identity-token verification.
    """
    parsed = parse_mcp_bearer(authorization)
    if parsed is None:
        return None
    key_id, complete_key = parsed
    now_utc = _as_utc(now)
    if now_utc is None:
        raise ValueError("now must be timezone-aware")

    credential = credentials.find_one({"key_id": key_id})
    candidate_hash = hmac_mcp_key(complete_key, pepper)
    stored_hash = credential.get("key_hash") if credential else None
    stored_is_digest = isinstance(stored_hash, str) and re.fullmatch(r"[0-9a-f]{64}", stored_hash)
    hash_matches = hmac.compare_digest(candidate_hash, stored_hash if stored_is_digest else DUMMY_HASH)
    if credential is None or not stored_is_digest or not hash_matches:
        return None

    expires_at = _as_utc(credential.get("expires_at"))
    if (
        expires_at is None
        or expires_at <= now_utc
        or "revoked_at" not in credential
        or credential["revoked_at"] is not None
    ):
        return None

    user_id = credential.get("user_id")
    credential_email = credential.get("user_email")
    credential_google_sub = credential.get("google_sub")
    if (
        user_id is None
        or not _valid_identity_field(credential_email)
        or not _valid_identity_field(credential_google_sub)
    ):
        return None

    user = users.find_one({"_id": user_id})
    if user is None or type(user.get("disabled")) is not bool or user["disabled"] is not False:
        return None
    current_email = user.get("email")
    current_google_sub = user.get("google_sub")
    if not _valid_identity_field(current_email) or not _valid_identity_field(current_google_sub):
        return None
    if current_email.strip().casefold() not in allowed_emails:
        return None
    if current_email.strip().casefold() != credential_email.strip().casefold():
        return None
    if not hmac.compare_digest(current_google_sub.encode("utf-8"), credential_google_sub.encode("utf-8")):
        return None

    # The conditional write makes a concurrent revocation/expiry visible before the
    # request proceeds and updates last_used_at on every authenticated request.
    updated = credentials.update_one(
        {
            "_id": credential["_id"],
            "revoked_at": {"$exists": True, "$eq": None},
            "expires_at": {"$gt": now_utc},
            "key_hash": stored_hash,
        },
        {"$set": {"last_used_at": now_utc}},
    )
    if updated.matched_count != 1:
        return None

    return McpPrincipal(
        key_id=key_id,
        user_id=user_id,
        user_email=credential_email,
        google_sub=credential_google_sub,
    )


def _find_unique_user(users: Collection, email: str) -> Mapping[str, Any] | None:
    """Find exactly one existing user by case-insensitive email."""
    pattern = re.compile(rf"^{re.escape(email.strip())}$", re.IGNORECASE)
    matches = list(users.find({"email": pattern}).limit(2))
    return matches[0] if len(matches) == 1 else None


def _valid_identity_field(value: Any) -> bool:
    """Validate required field shape only; Google subject provenance is a T-006 invariant."""
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


@dataclass(frozen=True, slots=True)
class IssuedMcpKey:
    key_id: str
    plaintext_key: str = field(repr=False)
    expires_at: datetime


def issue_mcp_key(
    email: str,
    label: str | None,
    users: Collection,
    credentials: Collection,
    *,
    pepper: str,
    allowed_emails: frozenset[str],
    now: datetime | None = None,
    key_id_factory: Callable[[], str] = lambda: secrets.token_hex(8),
    secret_bytes_factory: Callable[[int], bytes] = secrets.token_bytes,
) -> IssuedMcpKey:
    """Create a 30-day key for a schema-valid user; Google verification is pending T-006.

    The issuance script cannot establish Google's verification itself. T-006 must ensure
    users.google_sub is populated only after successful identity-token verification.
    """
    hmac_mcp_key("configuration-check", pepper)
    normalized_email = email.strip().casefold()
    if not normalized_email or normalized_email not in allowed_emails:
        raise ValueError("email must belong to an allow-listed user")
    user = _find_unique_user(users, email)
    if user is None:
        raise ValueError("email must match exactly one existing user")
    google_sub = user.get("google_sub")
    user_id = user.get("_id")
    user_email = user.get("email")
    if type(user.get("disabled")) is not bool:
        raise ValueError("user disabled field must be a boolean")
    if user["disabled"] is not False:
        raise ValueError("disabled users cannot receive MCP keys")
    if (
        user_id is None
        or not _valid_identity_field(user_email)
        or not _valid_identity_field(google_sub)
    ):
        raise ValueError("user identity fields do not satisfy the required schema")
    if user_email.strip().casefold() not in allowed_emails:
        raise ValueError("user email is not allow-listed")

    now_utc = _as_utc(now if now is not None else datetime.now(UTC))
    if now_utc is None:
        raise ValueError("now must be timezone-aware")
    expires_at = now_utc + timedelta(days=30)
    ensure_mcp_credential_indexes(credentials)

    for _ in range(5):
        key_id = key_id_factory()
        if not KEY_ID_PATTERN.fullmatch(key_id):
            raise ValueError("key ID generator returned an invalid key ID")
        secret_bytes = secret_bytes_factory(32)
        if not isinstance(secret_bytes, bytes) or len(secret_bytes) != 32:
            raise ValueError("MCP secrets must contain exactly 32 random bytes")
        import base64

        secret = base64.urlsafe_b64encode(secret_bytes).rstrip(b"=").decode("ascii")
        complete_key = f"mcp_{key_id}_{secret}"
        key_hash = hmac_mcp_key(complete_key, pepper)
        document = {
            "key_id": key_id,
            "key_hash": key_hash,
            "user_id": user_id,
            "user_email": user_email.strip(),
            "google_sub": google_sub,
            "label": (label or "").strip(),
            "created_at": now_utc,
            "expires_at": expires_at,
            "revoked_at": None,
            "last_used_at": None,
        }
        try:
            credentials.insert_one(document)
        except DuplicateKeyError:
            continue
        return IssuedMcpKey(key_id, complete_key, expires_at)
    raise RuntimeError("could not allocate a unique MCP key ID after five attempts")


def revoke_mcp_key(credentials: Collection, key_id: str, *, now: datetime | None = None) -> bool:
    """Revoke a key once; validation reads this field on every request."""
    if not KEY_ID_PATTERN.fullmatch(key_id):
        raise ValueError("invalid MCP key ID")
    now_utc = _as_utc(now if now is not None else datetime.now(UTC))
    if now_utc is None:
        raise ValueError("now must be timezone-aware")
    ensure_mcp_credential_indexes(credentials)
    matching_count = credentials.count_documents({"key_id": key_id})
    if matching_count > 1:
        raise McpCredentialIndexError("multiple MCP credentials matched the key ID")
    if matching_count == 0:
        return False
    result = credentials.update_one(
        {"key_id": key_id, "revoked_at": {"$exists": True, "$eq": None}},
        {"$set": {"revoked_at": now_utc}},
    )
    return result.matched_count == 1


class McpAuthUnavailable(RuntimeError):
    """Raised when authentication cannot safely reach configured MongoDB services."""


class McpCredentialIndexError(RuntimeError):
    """Raised when mcp_credentials cannot be proven to have unique key IDs."""


def ensure_mcp_credential_indexes(credentials: Collection) -> None:
    """Reject duplicate IDs and create/verify the unique lookup index before use."""
    duplicates = list(
        credentials.aggregate(
            [
                {"$group": {"_id": "$key_id", "count": {"$sum": 1}}},
                {"$match": {"count": {"$gt": 1}}},
                {"$limit": 1},
            ]
        )
    )
    if duplicates:
        raise McpCredentialIndexError("duplicate MCP credential key IDs exist")
    indexes = credentials.index_information()
    existing = [
        (name, info)
        for name, info in indexes.items()
        if info.get("key") == [("key_id", ASCENDING)]
    ]
    if existing:
        if any("partialFilterExpression" in info for _, info in existing):
            raise McpCredentialIndexError("MCP credential key ID index must not be partial")
        if len(existing) != 1 or existing[0][1].get("unique") is not True:
            raise McpCredentialIndexError("MCP credential key ID index is not unique")
        return
    index_name = credentials.create_index([("key_id", ASCENDING)], unique=True)
    index_info = credentials.index_information().get(index_name)
    if (
        not index_info
        or index_info.get("unique") is not True
        or index_info.get("key") != [("key_id", ASCENDING)]
        or "partialFilterExpression" in index_info
    ):
        raise McpCredentialIndexError("MCP credential key ID uniqueness is not enforced")


class MongoMcpAuthService:
    """Request-scoped Mongo lookups and audit writes; no principal/key caching."""

    def __init__(
        self,
        settings: Settings,
        *,
        database_provider: Callable[[Settings], Any] = get_database,
        now_fn: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.settings = settings
        self.database_provider = database_provider
        self.now_fn = now_fn

    def _database(self) -> Any:
        try:
            return self.database_provider(self.settings)
        except (MongoConfigurationError, PyMongoError) as exc:
            raise McpAuthUnavailable("MCP authentication database is unavailable") from exc

    def initialize(self) -> None:
        """Fail startup unless MCP key and canonical user email uniqueness are enforced."""
        try:
            database = self._database()
            ensure_mcp_credential_indexes(database["mcp_credentials"])
            ensure_user_email_index(database["users"])
        except McpCredentialIndexError as exc:
            raise McpAuthUnavailable(f"Unsafe MCP credential index: {exc}") from None
        except UserEmailIndexError as exc:
            raise McpAuthUnavailable(f"Unsafe user email index: {exc}") from None
        except PyMongoError:
            raise McpAuthUnavailable("Authentication index initialization failed") from None

    def authenticate(self, authorization: str | None) -> McpPrincipal | None:
        parsed = parse_mcp_bearer(authorization)
        if parsed is None:
            return None
        try:
            pepper = get_mcp_pepper(self.settings)
            database = self._database()
            return authenticate_mcp_bearer(
                authorization,
                database["mcp_credentials"],
                database["users"],
                pepper=pepper,
                allowed_emails=self.settings.allowed_emails_list,
                now=self.now_fn(),
            )
        except PepperConfigurationError as exc:
            raise McpAuthUnavailable("MCP authentication configuration is incomplete: MCP_KEY_PEPPER") from exc
        except PyMongoError as exc:
            raise McpAuthUnavailable("MCP authentication database is unavailable") from exc

    def record_audit(self, principal: McpPrincipal, tool: str) -> None:
        try:
            self._database()["mcp_audit"].insert_one(
                {
                    "key_id": principal.key_id,
                    "user": str(principal.user_id),
                    "tool": tool[:128],
                    "time": self.now_fn(),
                }
            )
        except PyMongoError as exc:
            raise McpAuthUnavailable("MCP audit store is unavailable") from exc
