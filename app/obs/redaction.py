from __future__ import annotations

import re
from collections.abc import Iterable

TELEGRAM_BOT_TOKEN_RE = re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b")
BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE)


def redact_text(text: str, *, secrets: Iterable[str] = ()) -> str:
    """Redact known secrets and common token patterns from text.

    This is a best-effort guardrail. Do not log message text/tokens/secrets at all.
    """
    redacted = text
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, "[REDACTED]")
    redacted = TELEGRAM_BOT_TOKEN_RE.sub("[REDACTED_TELEGRAM_TOKEN]", redacted)
    redacted = BEARER_RE.sub("Bearer [REDACTED]", redacted)
    return redacted
