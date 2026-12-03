"""Lazy MongoDB client and database access."""

from functools import lru_cache

from pymongo import MongoClient
from pymongo.database import Database

from app.config import Settings, get_settings


class MongoConfigurationError(RuntimeError):
    """Raised when required MongoDB settings are unavailable."""


@lru_cache(maxsize=4)
def _client_for_uri(uri: str) -> MongoClient:
    """Create clients lazily so importing the ASGI app does not connect to MongoDB."""
    return MongoClient(uri, tz_aware=True, serverSelectionTimeoutMS=5000)


def get_database(settings: Settings | None = None) -> Database:
    """Return the configured database or fail without exposing connection details."""
    cfg = settings or get_settings()
    uri = cfg.mongodb_uri.get_secret_value().strip() if cfg.mongodb_uri else ""
    if not uri.strip():
        raise MongoConfigurationError("MONGODB_URI is required for database-backed authentication")
    database_name = cfg.mongodb_db.strip()
    if not database_name:
        raise MongoConfigurationError("MONGODB_DB is required for database-backed authentication")
    return _client_for_uri(uri)[database_name]
