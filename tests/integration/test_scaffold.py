from __future__ import annotations

import pytest

from app.config import Settings


@pytest.mark.integration
def test_settings_defaults_are_local_and_safe() -> None:
    settings = Settings()
    assert settings.env == "local"
    assert settings.telegram_mode == "longpoll"
    assert settings.mentorloop_chaos is False
    assert settings.default_timezone == "Asia/Kolkata"
