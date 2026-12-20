from __future__ import annotations


def job_key_for_telegram_update(update_id: int) -> str:
    return f"tg:{update_id}"


def outbox_key_for_reminder(*, goal_id: int, kind: str, due_epoch: int) -> str:
    return f"reminder:{goal_id}:{kind}:{due_epoch}"


def outbox_key_for_message_part(*, base_key: str, part: int) -> str:
    return f"{base_key}:part:{part}"
