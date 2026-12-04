from datetime import time

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_slot_configuration_defaults_match_the_assessment_contract() -> None:
    settings = Settings(_env_file=None)
    assert settings.workday_start == time(9, 0)
    assert settings.workday_end == time(18, 0)
    assert settings.slot_grid_minutes == 30


def test_slot_configuration_rejects_invalid_hours_and_grid() -> None:
    with pytest.raises(ValidationError, match="WORKDAY_END"):
        Settings(_env_file=None, workday_start=time(18), workday_end=time(9))
    with pytest.raises(ValidationError, match="SLOT_GRID_MINUTES"):
        Settings(_env_file=None, slot_grid_minutes=0)
