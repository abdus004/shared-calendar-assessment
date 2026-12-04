from datetime import time

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_slot_configuration_defaults_match_the_assessment_contract() -> None:
    settings = Settings(_env_file=None)
    assert settings.workday_start == time(9, 0)
    assert settings.workday_end == time(18, 0)
    assert settings.slot_grid_minutes == 30
    assert settings.lock_lease_seconds == 15
    assert settings.google_calendar_request_timeout_seconds == 8.0


def test_slot_configuration_rejects_invalid_hours_and_grid() -> None:
    with pytest.raises(ValidationError, match="WORKDAY_END"):
        Settings(_env_file=None, workday_start=time(18), workday_end=time(9))
    with pytest.raises(ValidationError, match="SLOT_GRID_MINUTES"):
        Settings(_env_file=None, slot_grid_minutes=0)


def test_lock_lease_and_calendar_request_timeout_are_configurable_and_positive() -> None:
    settings = Settings(
        _env_file=None,
        lock_lease_seconds=25,
        google_calendar_request_timeout_seconds=6.5,
    )
    assert settings.lock_lease_seconds == 25
    assert settings.google_calendar_request_timeout_seconds == 6.5
    with pytest.raises(ValidationError, match="LOCK_LEASE_SECONDS"):
        Settings(_env_file=None, lock_lease_seconds=0)
    with pytest.raises(ValidationError, match="GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS"):
        Settings(_env_file=None, google_calendar_request_timeout_seconds=0)
    with pytest.raises(ValidationError, match="must be less than LOCK_LEASE_SECONDS"):
        Settings(
            _env_file=None,
            lock_lease_seconds=8,
            google_calendar_request_timeout_seconds=8,
        )


def test_lock_lease_and_request_timeout_parse_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCK_LEASE_SECONDS", "21")
    monkeypatch.setenv("GOOGLE_CALENDAR_REQUEST_TIMEOUT_SECONDS", "7.5")
    settings = Settings(_env_file=None)
    assert settings.lock_lease_seconds == 21
    assert settings.google_calendar_request_timeout_seconds == 7.5
