from __future__ import annotations

from app.obs.redaction import redact_text


def test_redaction_removes_known_secret_values() -> None:
    text = "token=abc123 user said hello"
    redacted = redact_text(text, secrets=["abc123"])
    assert "abc123" not in redacted
    assert "[REDACTED]" in redacted


def test_redaction_masks_telegram_like_tokens() -> None:
    text = "token 123456789:ABCdefGhIjKlmNoPQRstuVWXyz123456789 sent"
    redacted = redact_text(text)
    assert "ABCdefGhIjKlmNoPQRstuVWXyz123456789" not in redacted
    assert "[REDACTED_TELEGRAM_TOKEN]" in redacted


def test_redaction_preserves_non_sensitive_text() -> None:
    assert redact_text("status=ok queue=ready") == "status=ok queue=ready"
