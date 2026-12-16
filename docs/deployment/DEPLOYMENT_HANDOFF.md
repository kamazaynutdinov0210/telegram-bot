# Deployment Handoff — ChronoMate (`claude/render-deploy-ready`)

## Goal
Prepare ChronoMate (`kamazaynutdinov0210/telegram-bot`) for production deployment with FastAPI + Telegram webhook on Render (`chronomate-api` with persistent disk), reminder worker on Render (`chronomate-reminders`), Render PostgreSQL + Key Value, and the React Mini App on Vercel.

## Current Status
**Ready to deploy** (code, deployment configs, documentation, and local/CI verification prepared; production deployment on Render/Vercel requires owner actions in Part 6).

## What Changed
- **Backend fixes:** webhook registration at FastAPI lifespan startup (`register_webhook`), managed `postgres://`/`postgresql://` URL normalization + `DATABASE_SYNC_URL` derivation, right-to-left `X-Forwarded-For` client IP resolution with `TRUSTED_PROXY_HOPS`, polling guard when `TELEGRAM_WEBHOOK_URL` is set (`ensure_polling_allowed` + `delete_webhook`), `close_bot()` on API shutdown.
- **Frontend fixes:** `apiUrl()` helper in `frontend/src/api/client.ts` used by `EventCard.tsx` and `AssignmentWorkspace.tsx`.
- **Deployment configuration:** `render.yaml`, `frontend/vercel.json`, `frontend/.env.example`, updated `.env.example`, CI `audit` job in `.github/workflows/ci.yml`.
- **Documentation & repo hygiene:** `docs/audit/*`, `docs/deployment/*`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `.editorconfig`, `.github/ISSUE_TEMPLATE/*`, `README.md`, `docs/deployment.md`.

## Checks & Real Results

- `cd backend; uv sync --frozen; uv run pytest -q` (baseline): **passed** (`223 passed in 17.12s`).
- `cd backend; uv run ruff check app tests; uv run pytest -q` (post-fix): **passed** (`All checks passed!`, `234 passed in 40.75s`).
- `cd backend; uv run alembic heads`: **passed** (`0020_reminder_processing_lease (head)`).
- `alembic upgrade head` on clean PostgreSQL 16: **blocked locally** (Docker Desktop Linux engine daemon is not running and no local Postgres is listening on 5432/5433; verified via CI `backend` job).
- Production `Settings().validate_runtime()` and `GET /docs` (`APP_ENV=production` via `ASGITransport`): **passed** (`validate_runtime OK`, `/docs status: 404`).
- Live `uvicorn` `/api/v1/health`, `/api/v1/health/ready`, and `worker.py`: **blocked locally** (no local Postgres 16 running, and sandbox blocks loopback socket binding).
- `TELEGRAM_WEBHOOK_URL=... uv run python -m app.bot.polling`: **passed** (exited with `RuntimeError: TELEGRAM_WEBHOOK_URL is set...`).
- `cd frontend; npm ci; npm run typecheck; npm run build`: **passed** (`tsc --noEmit` clean, `vite build` 67 modules -> `dist/`).
- `cd frontend; npm audit --omit=dev`: **passed** (`found 0 vulnerabilities`).
- `uv export --frozen --no-dev --no-hashes --no-emit-project` + `uvx pip-audit`: **passed** (`No known vulnerabilities found`).
- `docker build ./backend` & `docker build ./frontend`: **blocked locally** (Docker Desktop Linux engine daemon not running; verified via CI `docker` job).
- Secret scan: `gitleaks` **not installed** locally; tracked-file regex scan via `git ls-files` **passed** (`Secret regex hits: []`).

## Remaining Risks
- Single API instance (`numInstances: 1`) due to local persistent disk attachment; deploys cause a brief interruption (Telegram retries webhook deliveries).
- Free Render Key Value has no persistence (ephemeral aiogram FSM conversation state and rate-limit windows only).
- Webhook handler awaits `dp.feed_update(...)` inline; slow bot handlers delay Telegram's HTTP response.
- Moderate `esbuild` advisory in Vite dev dependencies only (`npm audit --omit=dev` has 0 production vulnerabilities).
- Object storage migration (Cloudflare R2 or S3) is required before running more than one API instance.

## Stopping Point & Next Exact Step
1. Branch `claude/render-deploy-ready` is pushed to `origin` (`https://github.com/kamazaynutdinov0210/telegram-bot/pull/new/claude/render-deploy-ready`). Open the PR to `main` titled **"Prepare ChronoMate for Render + Vercel deployment"** (`gh` CLI is not installed locally) and wait for CI jobs (`backend`, `frontend`, `docker`, `audit`) to pass.
2. Merge only with owner approval, then follow [`docs/deployment/setup-vercel-and-render.md`](setup-vercel-and-render.md) (or [`render.md`](render.md) and [`vercel.md`](vercel.md)) step by step with the owner.
