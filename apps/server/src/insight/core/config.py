from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _read_secret_file(env_name: str) -> str | None:
    file_path = os.environ.get(f"{env_name}_FILE")
    if not file_path:
        return None
    return Path(file_path).read_text(encoding="utf-8").strip()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Frontend Insight"
    app_env: str = "production"
    log_level: str = "INFO"

    database_url: str = Field(
        default="postgresql+psycopg://insight:change-me-in-production@127.0.0.1:5432/frontend_insight",
    )
    db_pool_size: int = Field(default=10, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=50)

    auth_secret_key: str = Field(
        default="dev-only-insecure-secret-key-change-before-prod",
        min_length=32,
    )
    jwt_issuer: str = "frontend-insight"
    jwt_audience: str = "frontend-insight-api"
    access_token_expire_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    refresh_cookie_name: str = "insight_refresh_token"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    cors_allowed_origins: list[str] = Field(default_factory=list)
    static_dir: str | None = None

    batch_queue_capacity: int = Field(default=20000, ge=100)

    def model_post_init(self, __context: object) -> None:
        db_url_from_file = _read_secret_file("DATABASE_URL")
        if db_url_from_file:
            object.__setattr__(self, "database_url", db_url_from_file)

        secret_from_file = _read_secret_file("AUTH_SECRET_KEY")
        if secret_from_file:
            if len(secret_from_file) < 32:
                raise ValueError("AUTH_SECRET_KEY_FILE must contain at least 32 characters")
            object.__setattr__(self, "auth_secret_key", secret_from_file)

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @field_validator("cookie_samesite")
    @classmethod
    def _validate_samesite(cls, value: str) -> str:
        lowered = value.lower()
        if lowered not in {"lax", "strict", "none"}:
            raise ValueError("cookie_samesite must be one of: lax, strict, none")
        return lowered

    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
