from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: Literal["local", "staging", "production"] = Field(default="local", alias="ENV")
    database_url: str = Field(
        default="postgresql+asyncpg://mentorloop:mentorloop@localhost:5432/mentorloop",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    telegram_mode: Literal["longpoll", "webhook"] = Field(default="longpoll", alias="TELEGRAM_MODE")
    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    telegram_webhook_secret: str = Field(default="", alias="TELEGRAM_WEBHOOK_SECRET")
    telegram_api_base_url: str = Field(
        default="https://api.telegram.org", alias="TELEGRAM_API_BASE_URL"
    )

    model_provider: str = Field(default="ollama", alias="MODEL_PROVIDER")
    model_name: str = Field(default="qwen2.5:7b-instruct", alias="MODEL_NAME")
    model_base_url: str = Field(default="http://localhost:11434", alias="MODEL_BASE_URL")
    model_api_key: str = Field(default="", alias="MODEL_API_KEY")

    ollama_url: str = Field(default="http://localhost:11434", alias="OLLAMA_URL")
    embedding_model: str = Field(default="bge-m3", alias="EMBEDDING_MODEL")
    reranker_url: str = Field(default="", alias="RERANKER_URL")
    reranker_model: str = Field(default="", alias="RERANKER_MODEL")

    daily_token_budget_per_user: int = Field(default=20000, alias="DAILY_TOKEN_BUDGET_PER_USER")
    daily_spend_cap_usd: float = Field(default=5.0, alias="DAILY_SPEND_CAP_USD")

    default_timezone: str = Field(default="Asia/Kolkata", alias="DEFAULT_TIMEZONE")
    quiet_from_default: str = Field(default="22:00", alias="QUIET_FROM_DEFAULT")
    quiet_to_default: str = Field(default="08:00", alias="QUIET_TO_DEFAULT")

    session_access_ttl_minutes: int = Field(default=15, alias="SESSION_ACCESS_TTL_MINUTES")
    session_refresh_ttl_days: int = Field(default=30, alias="SESSION_REFRESH_TTL_DAYS")
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")

    crisis_alert_chat_ids: str = Field(default="", alias="CRISIS_ALERT_CHAT_IDS")
    mentorloop_chaos: bool = Field(default=False, alias="MENTORLOOP_CHAOS")
    failpoint: str = Field(default="", alias="FAILPOINT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
