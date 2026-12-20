from __future__ import annotations

from fastapi import FastAPI, Header, HTTPException, Request

from app.api.webhook import verify_telegram_secret
from app.config import get_settings

app = FastAPI(title="MentorLoop", version="0.1.0")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
async def readyz() -> dict[str, str]:
    # DB/migration readiness checks are added in the queue/storage slice.
    return {"status": "not_implemented"}


@app.post("/tg/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    settings = get_settings()
    secret = x_telegram_bot_api_secret_token
    if not verify_telegram_secret(secret, settings.telegram_webhook_secret):
        raise HTTPException(status_code=401, detail="invalid webhook secret")

    _ = await request.body()
    # Durable dedupe + enqueue is implemented in the next slice.
    raise HTTPException(status_code=503, detail="webhook persistence not implemented")
