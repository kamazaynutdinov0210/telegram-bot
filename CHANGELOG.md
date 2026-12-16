# Changelog

All notable changes to ChronoMate will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Render Blueprint (`render.yaml`) defining `chronomate-api`, `chronomate-reminders`, `chronomate-db`, `chronomate-kv`, and `chronomate-shared`.
- Vercel configuration (`frontend/vercel.json`) and `frontend/.env.example` for the Mini App.
- CI dependency audit job (`pip-audit` and `npm audit --omit=dev --audit-level=high`) in `.github/workflows/ci.yml`.
- Deployment and audit documentation (`docs/audit/*`, `docs/deployment/*`), `SECURITY.md`, `CONTRIBUTING.md`, `.editorconfig`, and `.github/ISSUE_TEMPLATE/*`.
- `TRUSTED_PROXY_HOPS` setting and `ensure_polling_allowed` / `register_webhook` / `close_bot` / `apiUrl` helpers with regression tests in `backend/tests/test_deploy_readiness.py`.

### Fixed
- Register Telegram webhook automatically during FastAPI lifespan startup when `TELEGRAM_WEBHOOK_URL` is configured.
- Normalise `postgres://` and `postgresql://` URLs to `postgresql+asyncpg://` and auto-derive `DATABASE_SYNC_URL` (`postgresql+psycopg://`) when unset.
- Prevent `X-Forwarded-For` rate-limit spoofing by resolving client IP from the right using `TRUSTED_PROXY_HOPS`.
- Refuse polling startup when `TELEGRAM_WEBHOOK_URL` is set and clear stale webhooks via `delete_webhook(drop_pending_updates=False)`.
- Close the shared `aiogram` bot HTTP session on API shutdown.
- Fix Mini App attachment download links (`EventCard.tsx`, `AssignmentWorkspace.tsx`) falling back to `http://localhost:8000` in production.
- Document `TRUST_PROXY_HEADERS`, `TRUSTED_PROXY_HOPS`, and `CORS_ORIGINS` in `.env.example`.
