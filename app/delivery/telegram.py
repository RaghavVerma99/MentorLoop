from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TelegramSendResult:
    ok: bool
    status_code: int
    telegram_message_id: int | None = None
    retry_after_seconds: int | None = None
    payload: dict[str, Any] = field(default_factory=dict)


class FakeTelegramClient:
    """Test double that records sendMessage calls."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self._responses: list[TelegramSendResult] = []

    def queue_response(self, result: TelegramSendResult) -> None:
        self._responses.append(result)

    async def send_message(self, *, chat_id: int, text: str, **kwargs: Any) -> TelegramSendResult:
        self.calls.append({"chat_id": chat_id, "text": text, **kwargs})
        if self._responses:
            return self._responses.pop(0)
        return TelegramSendResult(ok=True, status_code=200, telegram_message_id=len(self.calls))
