"""Application configuration loaded from environment variables."""

from functools import lru_cache
from datetime import time
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed backend settings with safe local defaults for skeleton startup."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Shared Calendar API"
    app_env: Literal["development", "production"] = "development"
    vercel_env: str | None = None
    calendar_tz: str = "Asia/Kolkata"
    workday_start: time = time(9, 0)
    workday_end: time = time(18, 0)
    slot_grid_minutes: int = 30
    lock_lease_seconds: int = 15
    google_calendar_request_timeout_seconds: float = 8.0
    # Local-only defaults. Production must set APP_ENV=production and list exact host(s).
    mcp_allowed_hosts: str | None = None
    mcp_max_request_body_bytes: int = 1_048_576
    mongodb_uri: SecretStr | None = None
    mongodb_db: str = "shared_calendar"
    mcp_key_pepper: SecretStr | None = None
    allowed_emails: str = ""
    google_client_id: str = ""
    google_client_secret: SecretStr | None = None
    oauth_redirect_uri: str = ""
    frontend_origin: str = ""
    fernet_key: SecretStr | None = None
    shared_calendar_id: str = ""
    session_ttl_hours: int = 24
    session_cookie_name: str = "session"

    @field_validator("session_ttl_hours")
    @classmethod
    def enforce_session_ttl(cls, value: int) -> int:
        """Keep the browser session lifetime fixed at the required 24 hours."""
        if value != 24:
            raise ValueError("SESSION_TTL_HOURS must be exactly 24")
        return value

    @field_validator("slot_grid_minutes")
    @classmethod
    def validate_slot_grid(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("SLOT_GRID_MINUTES must be positive")
        return value

    @field_validator("lock_lease_seconds")
    @classmethod
    def validate_lock_lease(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("LOCK_LEASE_SECONDS must be positive")
        return value

    @field_validator("google_calendar_request_timeout_seconds")
    @classmethod
    def validate_calendar_request_timeout(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS must be positive")
        return value

    @model_validator(mode="after")
    def validate_workday(self) -> "Settings":
        if self.workday_end <= self.workday_start:
            raise ValueError("WORKDAY_END must be after WORKDAY_START")
        if self.google_calendar_request_timeout_seconds >= self.lock_lease_seconds:
            raise ValueError(
                "GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS must be less than LOCK_LEASE_SECONDS"
            )
        return self

    @property
    def mcp_allowed_hosts_list(self) -> list[str]:
        """Parse comma-separated allowed Host values for MCP DNS-rebinding protection."""
        if self.mcp_allowed_hosts is None:
            return ["localhost", "127.0.0.1", "testserver"]
        raw = self.mcp_allowed_hosts.strip()
        if not raw or raw == "*":
            return []
        return [item.strip() for item in raw.split(",") if item.strip()]

    def validate_mcp_host_config(self) -> list[str]:
        """Require explicit non-wildcard hosts in production; allow localhost in development."""
        hosts = self.mcp_allowed_hosts_list
        production = self.app_env == "production" or self.vercel_env == "production"
        if production and (
            self.mcp_allowed_hosts is None
            or not hosts
            or "*" in self.mcp_allowed_hosts
        ):
            raise ValueError("APP_ENV=production requires explicit MCP_ALLOWED_HOSTS without wildcards")
        if self.mcp_max_request_body_bytes <= 0:
            raise ValueError("MCP_MAX_REQUEST_BODY_BYTES must be positive")
        return hosts

    @property
    def allowed_emails_list(self) -> frozenset[str]:
        """Return normalized allow-listed email addresses."""
        return frozenset(
            item.strip().casefold()
            for item in self.allowed_emails.split(",")
            if item.strip()
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
