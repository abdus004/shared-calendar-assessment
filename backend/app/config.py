"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed backend settings with safe local defaults for skeleton startup."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Shared Calendar API"
    calendar_tz: str = "Asia/Kolkata"
    mcp_allowed_hosts: str = "*"

    @property
    def mcp_allowed_hosts_list(self) -> list[str]:
        """Parse comma-separated allowed Host values; empty list means permissive."""
        raw = self.mcp_allowed_hosts.strip()
        if not raw or raw == "*":
            return []
        return [item.strip() for item in raw.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
