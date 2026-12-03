"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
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
    # Local-only defaults. Production must set APP_ENV=production and list exact host(s).
    mcp_allowed_hosts: str | None = None
    mcp_max_request_body_bytes: int = 1_048_576
    mongodb_uri: SecretStr | None = None
    mongodb_db: str = "shared_calendar"
    mcp_key_pepper: SecretStr | None = None
    allowed_emails: str = ""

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
