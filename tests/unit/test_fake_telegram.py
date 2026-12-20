from __future__ import annotations

import asyncio

from app.delivery.telegram import FakeTelegramClient, TelegramSendResult


def test_fake_telegram_records_calls() -> None:
    client = FakeTelegramClient()
    client.queue_response(TelegramSendResult(ok=True, status_code=200, telegram_message_id=77))
    result = asyncio.run(client.send_message(chat_id=1, text="hello"))
    assert result.telegram_message_id == 77
    assert client.calls == [{"chat_id": 1, "text": "hello"}]
