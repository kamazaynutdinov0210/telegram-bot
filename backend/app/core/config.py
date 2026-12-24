import base64
import ipaddress
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url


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
    # Rows claimed by a worker older than this are considered abandoned.
    REMINDER_PROCESSING_LEASE_SECONDS: int = 600

    # API protection and limits
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 240
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20
    MAX_REQUEST_BODY_MB: int = 25
    # Only trust X-Forwarded-For when running behind a trusted reverse proxy.
    TRUST_PROXY_HEADERS: bool = False
    # Number of trusted proxies that append to X-Forwarded-For in front of the
    # app (Render alone: 1; Cloudflare proxy in front of Render: 2).
    TRUSTED_PROXY_HOPS: int = 1

    # Backup archives (separate from per-file upload limits)
    MAX_BACKUP_SIZE_MB: int = 100
    MAX_BACKUP_ENTRIES: int = 5000
    MAX_BACKUP_UNCOMPRESSED_MB: int = 500
    MAX_BACKUP_COMPRESSION_RATIO: int = 100

    @property
    def max_file_size_bytes(self) -> int:
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    @property
    def max_request_body_bytes(self) -> int:
        return self.MAX_REQUEST_BODY_MB * 1024 * 1024

    @property
    def max_backup_size_bytes(self) -> int:
        return self.MAX_BACKUP_SIZE_MB * 1024 * 1024

    @property
    def max_backup_uncompressed_bytes(self) -> int:
        return self.MAX_BACKUP_UNCOMPRESSED_MB * 1024 * 1024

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

    def validate_runtime(self) -> None:
        """Fail fast when production is configured unsafely.

        Development and test environments stay permissive. Values are never
        included in the error message.
        """
        if self.APP_ENV.lower() != "production":
            return

        problems: list[str] = []

        if self.DEBUG:
            problems.append("DEBUG must be false in production.")

        problems.extend(_secret_issues(self))
        problems.extend(_url_issues(self))
        problems.extend(_database_issues(self))
        problems.extend(_limit_issues(self))

        if problems:
            raise RuntimeError(
                "Unsafe production configuration:\n- " + "\n- ".join(problems)
            )

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _normalise_async_db_url(cls, v: str) -> str:
        # Managed hosts (Render, Heroku-style providers) issue plain
        # postgres:// or postgresql:// URLs; the app needs the asyncpg driver.
        return _with_driver(v, "asyncpg") if isinstance(v, str) else v

    @field_validator("DATABASE_SYNC_URL", mode="before")
    @classmethod
    def _normalise_sync_db_url(cls, v: str) -> str:
        # SQLAlchemy's default driver for postgresql:// is psycopg2, which is
        # not a dependency; Alembic uses psycopg (v3).
        return _with_driver(v, "psycopg") if isinstance(v, str) else v

    @model_validator(mode="after")
    def _derive_sync_db_url(self) -> "Settings":
        # One DATABASE_URL is enough on a managed host: derive the Alembic URL
        # from it unless DATABASE_SYNC_URL was configured explicitly.
        if "DATABASE_SYNC_URL" not in self.model_fields_set:
            prefix = "postgresql+asyncpg://"
            if self.DATABASE_URL.startswith(prefix):
                self.DATABASE_SYNC_URL = (
                    "postgresql+psycopg://" + self.DATABASE_URL[len(prefix):]
                )
        return self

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


def _with_driver(url: str, driver: str) -> str:
    """Add an explicit SQLAlchemy driver to a bare PostgreSQL URL."""
    for scheme in ("postgres://", "postgresql://"):
        if url.startswith(scheme):
            return f"postgresql+{driver}://" + url[len(scheme):]
    return url


def is_public_webhook_url(url: str) -> bool:
    """Return True when Telegram can deliver updates to ``url``.

    Webhooks must be public HTTPS endpoints. Telegram rejects localhost and
    private/reserved addresses, so treating those as "no webhook" lets local
    deployments use polling instead of crashing the API at startup.
    """
    parsed = urlsplit((url or "").strip())
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified
    )


_PLACEHOLDER_MARKERS = (
    "change_me",
    "changeme",
    "placeholder",
    "example",
    "dev-insecure",
    "replace-me",
)
_WEAK_DB_PASSWORDS = frozenset(
    {"chronomate", "postgres", "password", "admin", "root", "secret", "changeme"}
)
_TELEGRAM_TOKEN_RE = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,}$")


def _secret_issue(name: str, value: str, min_length: int = 32) -> str | None:
    if not value or len(value) < min_length:
        return f"{name} must be at least {min_length} characters."
    lowered = value.lower()
    if any(marker in lowered for marker in _PLACEHOLDER_MARKERS):
        return f"{name} still contains a placeholder value."
    if len(set(value)) < 8:
        return f"{name} has insufficient entropy."
    return None


def _secret_issues(settings: Settings) -> list[str]:
    issues: list[str] = []
    for name in ("JWT_SECRET_KEY", "FILE_TOKEN_SECRET"):
        issue = _secret_issue(name, getattr(settings, name))
        if issue:
            issues.append(issue)
    if settings.JWT_SECRET_KEY == settings.FILE_TOKEN_SECRET:
        issues.append("JWT_SECRET_KEY and FILE_TOKEN_SECRET must differ.")
    if settings.JWT_ALGORITHM not in {"HS256", "HS384", "HS512"}:
        issues.append("JWT_ALGORITHM must be one of HS256, HS384 or HS512.")
    try:
        Fernet(settings.OAUTH_ENCRYPTION_KEY.encode("utf-8"))
    except Exception:
        issues.append("OAUTH_ENCRYPTION_KEY must be a valid Fernet key.")
    else:
        # The built-in default is a valid (all-zero) key: it would encrypt
        # Google tokens with a key published in the source code.
        raw_key = base64.urlsafe_b64decode(settings.OAUTH_ENCRYPTION_KEY.encode("utf-8"))
        if len(set(raw_key)) < 8:
            issues.append("OAUTH_ENCRYPTION_KEY is a default or low-entropy key.")
    if not _TELEGRAM_TOKEN_RE.match(settings.TELEGRAM_BOT_TOKEN or ""):
        issues.append("TELEGRAM_BOT_TOKEN must be a valid BotFather token.")
    return issues


def _url_issues(settings: Settings) -> list[str]:
    issues: list[str] = []
    public = urlsplit(settings.PUBLIC_BASE_URL or "")
    if public.scheme != "https" or not public.netloc:
        issues.append("PUBLIC_BASE_URL must be an absolute https URL.")

    mini = (settings.TELEGRAM_MINI_APP_URL or "").strip()
    if mini and urlsplit(mini).scheme != "https":
        issues.append("TELEGRAM_MINI_APP_URL must use https (or be empty).")

    webhook = (settings.TELEGRAM_WEBHOOK_URL or "").strip()
    if webhook:
        if urlsplit(webhook).scheme != "https":
            issues.append("TELEGRAM_WEBHOOK_URL must use https.")
        if len(settings.TELEGRAM_WEBHOOK_SECRET or "") < 16:
            issues.append(
                "TELEGRAM_WEBHOOK_SECRET must be at least 16 characters in webhook mode."
            )

    if not settings.CORS_ORIGINS:
        issues.append("CORS_ORIGINS must list at least one allowed origin.")
    for origin in settings.CORS_ORIGINS:
        parsed = urlsplit(origin)
        host = (parsed.hostname or "").lower()
        if origin.strip() == "*" or parsed.scheme != "https" or not host:
            issues.append("CORS_ORIGINS must contain explicit https origins (no '*').")
            break
        if host in {"localhost", "127.0.0.1", "::1"}:
            issues.append("CORS_ORIGINS must not contain localhost in production.")
            break

    google_configured = bool(settings.GOOGLE_CLIENT_ID or settings.GOOGLE_CLIENT_SECRET)
    if google_configured:
        if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
            issues.append("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be set together.")
        if urlsplit(settings.GOOGLE_REDIRECT_URI or "").scheme != "https":
            issues.append(
                "GOOGLE_REDIRECT_URI must use https when Google Calendar is configured."
            )
    return issues


def _database_issues(settings: Settings) -> list[str]:
    issues: list[str] = []
    try:
        url = make_url(settings.DATABASE_URL)
    except Exception:
        return ["DATABASE_URL is not a valid URL."]
    if url.get_backend_name() != "postgresql" or url.drivername != "postgresql+asyncpg":
        issues.append("DATABASE_URL must use postgresql+asyncpg.")
    password = url.password or ""
    if len(password) < 12 or password.lower() in _WEAK_DB_PASSWORDS:
        issues.append("DATABASE_URL password is weak or a known default.")
    try:
        sync = make_url(settings.DATABASE_SYNC_URL)
        if sync.get_backend_name() != "postgresql":
            issues.append("DATABASE_SYNC_URL must use PostgreSQL.")
    except Exception:
        issues.append("DATABASE_SYNC_URL is not a valid URL.")
    return issues


def _limit_issues(settings: Settings) -> list[str]:
    issues: list[str] = []
    if settings.RATE_LIMIT_ENABLED:
        if settings.RATE_LIMIT_REQUESTS_PER_MINUTE <= 0:
            issues.append("RATE_LIMIT_REQUESTS_PER_MINUTE must be positive.")
        if settings.AUTH_RATE_LIMIT_PER_MINUTE <= 0:
            issues.append("AUTH_RATE_LIMIT_PER_MINUTE must be positive.")
    for name in (
        "MAX_REQUEST_BODY_MB",
        "MAX_BACKUP_SIZE_MB",
        "MAX_BACKUP_ENTRIES",
        "MAX_BACKUP_UNCOMPRESSED_MB",
        "MAX_BACKUP_COMPRESSION_RATIO",
    ):
        if getattr(settings, name) <= 0:
            issues.append(f"{name} must be positive.")
    if settings.MAX_BACKUP_UNCOMPRESSED_MB < settings.MAX_BACKUP_SIZE_MB:
        issues.append("MAX_BACKUP_UNCOMPRESSED_MB must be >= MAX_BACKUP_SIZE_MB.")
    return issues
