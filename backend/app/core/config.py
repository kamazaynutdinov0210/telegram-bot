from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _candidate_env_files() -> list[str]:
    """Locate .env from the project root or backend dir, independent of CWD.

    pydantic-settings resolves a relative ``env_file`` against the current
    working directory, which silently drops the token when running from
    ``backend/``. Resolve absolute paths instead.
    """
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / ".env",  # project root
        here.parents[2] / ".env",  # backend/
        Path(".env").resolve(),    # CWD fallback
    ]
    seen: set[str] = set()
    files: list[str] = []
    for path in candidates:
        key = str(path)
        if path.is_file() and key not in seen:
            seen.add(key)
            files.append(key)
    return files or [".env"]


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=_candidate_env_files(),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "ChronoMate"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    PUBLIC_BASE_URL: str = "http://localhost:8000"

    # Security
    JWT_SECRET_KEY: str = "dev-insecure-jwt-secret-change-in-production-0000"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60

    FILE_TOKEN_SECRET: str = "dev-insecure-file-secret-change-in-production-0000"
    FILE_TOKEN_TTL_SECONDS: int = 300

    # Must be a valid URL-safe base64-encoded 32-byte Fernet key in production
    OAUTH_ENCRYPTION_KEY: str = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="

    # Telegram
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_BOT_USERNAME: str = "ChronoMateBot"
    TELEGRAM_MINI_APP_URL: str = "http://localhost:5173"
    TELEGRAM_INIT_DATA_MAX_AGE_SECONDS: int = 300
    TELEGRAM_WEBHOOK_SECRET: str = ""
    TELEGRAM_WEBHOOK_URL: str = ""
    # Optional custom /start welcome illustration; falls back to bundled asset, then text.
    TELEGRAM_WELCOME_IMAGE: str = ""

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://chronomate:chronomate@localhost:5432/chronomate"
    DATABASE_SYNC_URL: str = "postgresql+psycopg://chronomate:chronomate@localhost:5432/chronomate"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # File Storage
    FILE_STORAGE_ROOT: str = "./uploads"
    MAX_FILE_SIZE_MB: int = 20
    MAX_FILES_PER_ITEM: int = 10
    STORAGE_QUOTA_MB: int = 1024
    ALLOWED_FILE_EXTENSIONS: str = "pdf,docx,xlsx,pptx,txt,md,csv,png,jpg,jpeg,webp"

    # Google Calendar OAuth 2.0
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/integrations/google/callback"

    # Reminder Worker
    REMINDER_POLL_INTERVAL_SECONDS: int = 15
    REMINDER_MAX_RETRIES: int = 5
    REMINDER_BATCH_SIZE: int = 50

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @property
    def storage_quota_bytes(self) -> int:
        return self.STORAGE_QUOTA_MB * 1024 * 1024

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {
            ext.strip().lower().lstrip(".")
            for ext in self.ALLOWED_FILE_EXTENSIONS.split(",")
            if ext.strip()
        }

    @property
    def storage_root_path(self) -> Path:
        return Path(self.FILE_STORAGE_ROOT).resolve()

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _assemble_cors(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [i.strip() for i in v.split(",") if i.strip()]
        return v

    # NoDecode: keep comma-separated env values as raw strings so the validator
    # above can split them (pydantic-settings otherwise tries JSON decoding).
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "https://web.telegram.org",
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
