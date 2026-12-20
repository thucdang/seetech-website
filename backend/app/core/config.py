from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env.local",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = False
    APP_NAME: str = "SEETECH Digital Platform"
    DEFAULT_LOCALE: Literal["vi", "en"] = "vi"

    # PostgreSQL 16+
    DATABASE_URL: str = "postgresql+asyncpg://seetech_user:dev_only_password@localhost:5432/seetech_db"
    DATABASE_SYNC_URL: str = "postgresql+psycopg2://seetech_user:dev_only_password@localhost:5432/seetech_db"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 5

    # JWT & Refresh Security
    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-in-production-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_DOMAIN: str = ""
    COOKIE_SECURE: bool = False

    # CORS Allowlist (never wildcard with credentials)
    ALLOWED_CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost",
        "https://www.seetech.com.vn",
        "https://admin.seetech.com.vn",
    ]

    # Media Storage
    LOCAL_STORAGE_PATH: str = "/var/seetech/media"

    # AI Model Settings (configured externally, never hardcoded defaults)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL_TEXT: str = ""
    GEMINI_MODEL_VISION: str = ""

    # Initial Super Admin Bootstrap (read from environment only)
    INITIAL_SUPERADMIN_EMAIL: str = ""
    INITIAL_SUPERADMIN_PASSWORD: str = ""
    INITIAL_SUPERADMIN_NAME: str = "Seetech System Administrator"

    # Task Runner Parameters
    TASK_POLL_INTERVAL_SECONDS: float = 2.0
    TASK_HEARTBEAT_INTERVAL_SECONDS: float = 15.0
    TASK_RECONCILE_INTERVAL_SECONDS: float = 60.0
    TASK_LEASE_MINUTES: int = 5

    # Email & Transactional Outbox (SMTP)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_NAME: str = "SEETECH Broadcast Solutions"
    SMTP_FROM_EMAIL: str = "no-reply@seetech.com.vn"
    RFQ_ALERT_RECIPIENTS: str = "sales@seetech.com.vn"
    OUTBOX_POLL_INTERVAL_SECONDS: float = 5.0
    OUTBOX_SMTP_TIMEOUT_SECONDS: float = 20.0

    @field_validator("ALLOWED_CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    def validate_production_safety(self) -> None:
        """Fail fast if staging/production uses development fallback secrets."""
        if self.ENVIRONMENT in ("staging", "production"):
            if (
                self.JWT_SECRET_KEY.startswith("dev-only-")
                or "replace_with_" in self.JWT_SECRET_KEY
                or len(self.JWT_SECRET_KEY) < 32
            ):
                raise RuntimeError("Unsafe JWT_SECRET_KEY in staging/production environment")
            if any(marker in self.DATABASE_URL for marker in ("dev_only_password", "seetech_dev_password", "replace_with_", "change_me")):
                raise RuntimeError("Unsafe DATABASE_URL password in staging/production environment")
            if "*" in self.ALLOWED_CORS_ORIGINS:
                raise RuntimeError("Wildcard CORS origin is strictly prohibited")


@lru_cache
def get_settings() -> Settings:
    return Settings()
