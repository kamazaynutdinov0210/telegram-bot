# Repository Audit — ChronoMate (`kamazaynutdinov0210/telegram-bot`)

**Audit baseline:** commit `53eefbc` (verified 2026-12-16)  
**Branch:** `claude/render-deploy-ready`

## 1. Stack Overview

| Layer | Technology |
|-------|------------|
| Backend API | Python 3.12, FastAPI, Pydantic v2 / `pydantic-settings`, Uvicorn |
| Database & Migrations | PostgreSQL 16, SQLAlchemy 2.0 (async via `asyncpg`), Alembic (`psycopg` v3, 20 migrations, single head `0020_reminder_processing_lease`) |
| Telegram Bot | `aiogram` 3.x (webhook mode in production via FastAPI; long-polling for local dev only) |
| Reminder Worker | Standalone asyncio worker (`backend/worker.py`) using DB-backed leases (`FOR UPDATE SKIP LOCKED`) |
| Cache / Rate Limits / FSM | Optional Redis (`REDIS_URL` — Render Key Value in production), in-memory fallback for single-instance dev |
| File Storage | Local private disk (`FILE_STORAGE_ROOT`) with opaque keys, magic-byte validation, and HMAC-signed tokens |
| Frontend Mini App | React 18, TypeScript, Vite 5 (static build to `frontend/dist/`) |
| Dependency Management | `uv` + `backend/uv.lock` (Python 3.12); `npm` + `frontend/package-lock.json` (Node 20) |

## 2. Processes and Entry Points

| Process | Entry Point | Purpose | Production Mode |
|---------|-------------|---------|-----------------|
| API + Telegram Webhook | `uvicorn app.main:app --host 0.0.0.0 --port 8000` | REST API, Mini App auth, signed file downloads, `POST /api/v1/bot/webhook` | Render Web Service (`chronomate-api`, 1 instance, persistent disk) |
| Reminder Worker | `python worker.py` | Polls due reminders with lease recovery and sends Telegram notifications | Render Background Worker (`chronomate-reminders`) |
| Bot Polling (dev only) | `python -m app.bot.polling` | Long-polling updates for local development | Disabled in production (`ensure_polling_allowed` blocks when `TELEGRAM_WEBHOOK_URL` is set) |
| Mini App Frontend | `npm run build` -> `dist/` | Static React Telegram Mini App | Vercel (`frontend/` root directory) |

## 3. Existing Security & Operational Strengths

- **Fail-closed production config validation** (`Settings.validate_runtime()`): enforces non-placeholder secrets (`>= 32` chars, distinct `JWT_SECRET_KEY` and `FILE_TOKEN_SECRET`), valid Fernet `OAUTH_ENCRYPTION_KEY`, valid `TELEGRAM_BOT_TOKEN`, explicit HTTPS `PUBLIC_BASE_URL` / `TELEGRAM_MINI_APP_URL` / `TELEGRAM_WEBHOOK_URL`, `TELEGRAM_WEBHOOK_SECRET` (`>= 16` chars in webhook mode), explicit HTTPS `CORS_ORIGINS` (no `*` or `localhost`), strong PostgreSQL password, and positive limits.
- **Webhook authentication**: `/api/v1/bot/webhook` verifies `X-Telegram-Bot-Api-Secret-Token` using constant-time `hmac.compare_digest` and fails closed (`503`) in production if `TELEGRAM_WEBHOOK_SECRET` is empty.
- **Telegram Mini App authentication**: server-side HMAC-SHA256 validation of `initData` with freshness window (`TELEGRAM_INIT_DATA_MAX_AGE_SECONDS`).
- **Signed file download tokens**: short-lived HMAC-signed tokens scoped to user and attachment/backup (`FILE_TOKEN_SECRET`, `FILE_TOKEN_TTL_SECONDS`).
- **Encrypted OAuth tokens**: Google Calendar OAuth tokens encrypted at rest with Fernet (`OAUTH_ENCRYPTION_KEY`).
- **Non-root container execution**: `backend/Dockerfile` runs as unprivileged user `chronomate` (uid `1000`, gid `1000`) with pinned `uv` (`0.13.9`) and frozen `uv.lock`.
- **Crash-recoverable reminders**: processing lease (`REMINDER_PROCESSING_LEASE_SECONDS`, migration `0020_reminder_processing_lease`) prevents duplicate or permanently stuck deliveries.
- **Health probes**: `GET /api/v1/health` (DB connectivity) and `GET /api/v1/health/ready` (DB connectivity + writable `FILE_STORAGE_ROOT`).

## 4. Bugs Fixed for Production Readiness

1. **Webhook registration missing**: `app/main.py` lifespan configured commands/menu button in webhook mode but never called `bot.set_webhook(...)`, so Telegram sent no updates. Added `register_webhook()` in `app/bot/setup.py` and invoked it during FastAPI lifespan startup.
2. **Managed PostgreSQL URL compatibility**: Render issues `postgres://` or `postgresql://` connection strings, while the app requires `postgresql+asyncpg://` and Alembic requires `postgresql+psycopg://`. Added `_normalise_async_db_url`, `_normalise_sync_db_url`, and `_derive_sync_db_url` in `app/core/config.py`.
3. **Rate limiter X-Forwarded-For spoofing**: `_client_ip()` in `app/api/middleware.py` read the leftmost `X-Forwarded-For` entry, allowing clients to spoof arbitrary IPs and bypass rate limits. Updated `_client_ip()` to select from the right using `TRUSTED_PROXY_HOPS` (default `1` for Render; `2` behind Cloudflare + Render).
4. **Polling vs. webhook conflict**: running `python -m app.bot.polling` while a webhook was configured risked `409 Conflict` or deleting a live webhook. Added `ensure_polling_allowed()` guard and `bot.delete_webhook(drop_pending_updates=False)` on polling startup.
5. **Mini App attachment links hardcoded localhost fallback**: `EventCard.tsx` and `AssignmentWorkspace.tsx` fell back to `http://localhost:8000` / empty string directly instead of using the API client's `BASE` resolution. Added and used `apiUrl()` in `frontend/src/api/client.ts`.
6. **Bot HTTP session leak on API shutdown**: added `close_bot()` in `app/bot/dispatcher.py` and awaited it during FastAPI lifespan shutdown.
7. **Missing environment documentation**: added `CORS_ORIGINS`, `TRUST_PROXY_HEADERS`, `TRUSTED_PROXY_HOPS`, and managed DB URL notes to `.env.example` and `frontend/.env.example`.

## 5. Remaining Risks

- **Single API instance**: Render persistent disks attach to only one service instance (`numInstances: 1`), causing a brief interruption during deploys (Telegram retries failed webhook deliveries).
- **Ephemeral free Key Value store**: Render's free Key Value instance has no persistence and stores aiogram FSM conversation state and rate-limit windows in memory only.
- **Inline webhook processing**: `POST /api/v1/bot/webhook` awaits `dp.feed_update(bot, update)` inline; slow handlers delay Telegram's HTTP response.
- **Dev-only npm advisory**: a moderate `esbuild` advisory exists in Vite dev dependencies only (`npm audit --omit=dev` targets production dependencies).
- **Horizontal scaling requires object storage**: migrating attachments and backups from local disk to Cloudflare R2 or S3 is required before running more than one API instance.

## 6. Verification Results

| Check | Command | Result | Notes |
|-------|---------|--------|-------|
| Baseline backend tests | `cd backend; uv sync --frozen; uv run pytest -q` | Passed | `223 passed in 17.12s` (before Part 1 edits) |
| Post-fix backend lint & tests | `cd backend; uv run ruff check app tests; uv run pytest -q` | Passed | `All checks passed!`, `234 passed in 40.75s` |
| Alembic single head | `cd backend; uv run alembic heads` | Passed | `0020_reminder_processing_lease (head)` |
| Clean Postgres 16 + `alembic upgrade head` | `uv run alembic upgrade head` | Blocked locally | Docker Desktop Linux engine daemon not running and no local Postgres listening on 5432/5433; covered by CI `backend` job (`postgres:16-alpine`) |
| Production config & `/docs` 404 | `Settings().validate_runtime()` + `ASGITransport` `GET /docs` (`APP_ENV=production`) | Passed | `validate_runtime OK`, `/docs status: 404` |
| Live `uvicorn` `/health`, `/health/ready`, `worker.py` | `uvicorn app.main:app --port 8077` / `worker.py` | Blocked locally | No local Postgres 16 running (and sandbox blocks loopback socket binding) |
| Polling webhook guard | `TELEGRAM_WEBHOOK_URL=https://api.example.com/api/v1/bot/webhook ... uv run python -m app.bot.polling` | Passed | Exited with expected `RuntimeError: TELEGRAM_WEBHOOK_URL is set...` |
| Frontend install, typecheck, build | `cd frontend; npm ci; npm run typecheck; npm run build` | Passed | `tsc --noEmit` clean; `vite build` 67 modules -> `dist/` |
| Frontend prod dependency audit | `cd frontend; npm audit --omit=dev` | Passed | `found 0 vulnerabilities` |
| Backend prod dependency audit | `uv export --frozen --no-dev --no-hashes --no-emit-project > req.txt` + `uvx pip-audit -r req.txt --progress-spinner off` | Passed | `No known vulnerabilities found` |
| Docker image builds | `docker build ./backend` & `docker build ./frontend` | Blocked locally | Docker Desktop Linux engine daemon not running; covered by CI `docker` job |
| Secret scan | `gitleaks` / tracked-file regex scan (`git ls-files`) | Partial (`gitleaks` not installed; regex scan passed) | `Secret regex hits: []` across tracked files |
