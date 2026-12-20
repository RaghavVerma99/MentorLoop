from __future__ import annotations

from app.api.webhook import verify_telegram_secret


def test_verify_secret_accepts_matching_token() -> None:
    assert verify_telegram_secret("expected", "expected") is True


def test_verify_secret_rejects_missing_or_wrong() -> None:
    assert verify_telegram_secret(None, "expected") is False
    assert verify_telegram_secret("wrong", "expected") is False
    assert verify_telegram_secret("", "expected") is False
