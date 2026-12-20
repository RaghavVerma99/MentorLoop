from __future__ import annotations

import hmac


def verify_telegram_secret(provided: str | None, expected: str) -> bool:
    """Constant-time check for Telegram webhook secret token."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided, expected)
