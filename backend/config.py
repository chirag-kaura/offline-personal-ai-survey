"""Environment-based configuration for the Survey API."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(raw: str | None) -> list[str]:
    if not raw:
        return ["http://localhost:8000", "http://localhost:8080", "http://127.0.0.1:8080"]
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:8000"]


@dataclass(frozen=True)
class Settings:
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development").strip().lower())
    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", "").strip()
        or f"sqlite:///{os.getenv('DB_PATH', 'survey_dev.db').strip()}"
    )
    admin_token: str = field(default_factory=lambda: os.getenv("ADMIN_TOKEN", "").strip())
    cors_origins: list[str] = field(default_factory=lambda: _parse_origins(os.getenv("CORS_ORIGINS")))
    survey_version: str = field(default_factory=lambda: os.getenv("SURVEY_VERSION", "v2").strip())
    privacy_notice_version: str = field(
        default_factory=lambda: os.getenv("PRIVACY_NOTICE_VERSION", "2026-12-v1").strip()
    )
    max_request_bytes: int = field(default_factory=lambda: int(os.getenv("MAX_REQUEST_BYTES", "32768")))
    rate_limit_responses_per_min: int = field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_RESPONSES_PER_MIN", "10"))
    )
    rate_limit_beta_per_min: int = field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_BETA_PER_MIN", "10"))
    )
    rate_limit_events_per_min: int = field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_EVENTS_PER_MIN", "120"))
    )
    rate_limit_admin_per_min: int = field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_ADMIN_PER_MIN", "60"))
    )
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").strip().upper())
    serve_static: bool = field(default_factory=lambda: _parse_bool(os.getenv("SERVE_STATIC"), False))

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgresql://", "postgres://"))


def load_settings() -> Settings:
    return Settings()
