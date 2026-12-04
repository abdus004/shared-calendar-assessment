"""Cryptographic primitives for MCP credentials."""

import hashlib
import hmac


MIN_PEPPER_BYTES = 32


class PepperConfigurationError(RuntimeError):
    """Raised when the server-side MCP key pepper is missing or too short."""


def hmac_mcp_key(complete_key: str, pepper: str | bytes) -> str:
    """Return a hex HMAC-SHA256 digest of the complete bearer key."""
    pepper_bytes = pepper.encode("utf-8") if isinstance(pepper, str) else pepper
    if not pepper_bytes or len(pepper_bytes) < MIN_PEPPER_BYTES:
        raise PepperConfigurationError("MCP_KEY_PEPPER must contain at least 32 bytes")
    return hmac.new(pepper_bytes, complete_key.encode("utf-8"), hashlib.sha256).hexdigest()
