"""Regression tests for production runtime configuration validation.

These tests construct Settings directly so they never touch the real `.env`.
"""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings

VALID_FERNET = Fernet.generate_key().decode("utf-8")


def production_settings(**overrides) -> Settings:
    """A minimal production configuration that must validate cleanly."""
    base = {
        "APP_ENV": "production",
        "DEBUG": False,
        "JWT_SECRET_KEY": "jwt-prod-secret-0123456789abcdefghij",
        "FILE_TOKEN_SECRET": "file-prod-secret-zyxwvutsrq9876543210",
        "JWT_ALGORITHM": "HS256",
        "OAUTH_ENCRYPTION_KEY": VALID_FERNET,
        "TELEGRAM_BOT_TOKEN": "123456789:" + "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789",
        "TELEGRAM_MINI_APP_URL": "https://chronomate.app",
        "PUBLIC_BASE_URL": "https://chronomate.app",
        "CORS_ORIGINS": ["https://chronomate.app"],
        "DATABASE_URL": (
            "postgresql+asyncpg://chronomate:strong-password-123@db:5432/chronomate"
        ),
        "DATABASE_SYNC_URL": (
            "postgresql+psycopg://chronomate:strong-password-123@db:5432/chronomate"
        ),
        "TELEGRAM_WEBHOOK_URL": "",
        "TELEGRAM_WEBHOOK_SECRET": "",
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_CLIENT_SECRET": "",
    }
    base.update(overrides)
    return Settings(**base)


def test_development_defaults_are_permissive() -> None:
    # The default development config must not raise, even with dev secrets.
    Settings(APP_ENV="development").validate_runtime()


def test_valid_production_configuration_passes() -> None:
    production_settings().validate_runtime()


@pytest.mark.parametrize(
    ("overrides", "needle"),
    [
        ({"DEBUG": True}, "DEBUG"),
        (
            {"JWT_SECRET_KEY": "dev-insecure-jwt-secret-change-in-production-0000"},
            "JWT_SECRET_KEY",
        ),
        ({"JWT_SECRET_KEY": "short"}, "JWT_SECRET_KEY"),
        ({"JWT_SECRET_KEY": "a" * 40}, "JWT_SECRET_KEY"),
        ({"FILE_TOKEN_SECRET": "changeme-changeme-changeme-changeme"}, "FILE_TOKEN_SECRET"),
        (
            {
                "JWT_SECRET_KEY": "shared-secret-0123456789abcdefghij",
                "FILE_TOKEN_SECRET": "shared-secret-0123456789abcdefghij",
            },
            "must differ",
        ),
        ({"JWT_ALGORITHM": "none"}, "JWT_ALGORITHM"),
        ({"OAUTH_ENCRYPTION_KEY": "not-a-fernet-key"}, "OAUTH_ENCRYPTION_KEY"),
        (
            {"OAUTH_ENCRYPTION_KEY": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="},
            "OAUTH_ENCRYPTION_KEY",
        ),
        ({"TELEGRAM_BOT_TOKEN": ""}, "TELEGRAM_BOT_TOKEN"),
        ({"TELEGRAM_BOT_TOKEN": "not-a-token"}, "TELEGRAM_BOT_TOKEN"),
        ({"PUBLIC_BASE_URL": "http://chronomate.app"}, "PUBLIC_BASE_URL"),
        ({"PUBLIC_BASE_URL": "not-a-url"}, "PUBLIC_BASE_URL"),
        ({"TELEGRAM_MINI_APP_URL": "http://chronomate.app"}, "TELEGRAM_MINI_APP_URL"),
        (
            {"TELEGRAM_WEBHOOK_URL": "https://chronomate.app/webhook"},
            "TELEGRAM_WEBHOOK_SECRET",
        ),
        ({"CORS_ORIGINS": ["*"]}, "CORS_ORIGINS"),
        ({"CORS_ORIGINS": ["http://chronomate.app"]}, "CORS_ORIGINS"),
        ({"CORS_ORIGINS": ["https://localhost:5173"]}, "localhost"),
        (
            {
                "DATABASE_URL": (
                    "postgresql+asyncpg://chronomate:chronomate@db:5432/chronomate"
                )
            },
            "password",
        ),
        (
            {"DATABASE_URL": "sqlite+aiosqlite:///./chronomate.db"},
            "DATABASE_URL",
        ),
        (
            {"DATABASE_SYNC_URL": "sqlite:///./chronomate.db"},
            "DATABASE_SYNC_URL",
        ),
        (
            {"GOOGLE_CLIENT_ID": "client-id", "GOOGLE_CLIENT_SECRET": ""},
            "GOOGLE_CLIENT_ID",
        ),
        ({"MAX_REQUEST_BODY_MB": 0}, "MAX_REQUEST_BODY_MB"),
        ({"MAX_BACKUP_ENTRIES": 0}, "MAX_BACKUP_ENTRIES"),
    ],
)
def test_insecure_production_configuration_is_rejected(
    overrides: dict, needle: str
) -> None:
    with pytest.raises(RuntimeError, match=needle):
        production_settings(**overrides).validate_runtime()


def test_webhook_mode_requires_https_and_secret() -> None:
    production_settings(
        TELEGRAM_WEBHOOK_URL="https://chronomate.app/api/v1/bot/webhook",
        TELEGRAM_WEBHOOK_SECRET="a-very-long-webhook-secret-value",
    ).validate_runtime()
