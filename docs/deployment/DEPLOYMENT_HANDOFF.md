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

> Updated after Part 4 and Part 5.

- Baseline `cd backend && uv sync --frozen && uv run pytest -q`: **passed** (223 passed).
- Post-fix `cd backend && uv run ruff check app tests && uv run pytest -q`: **passed** (ruff clean, 234 passed).
- Part 4 full verification (Alembic, Postgres 16 migration, production smoke test, `npm audit`, `pip-audit`, Docker builds, secret scan): **pending execution**.

## Stopping Point & Next Exact Step
1. Complete Part 4 full verification and update this handoff and `docs/audit/REPOSITORY_AUDIT.md` with exact outputs.
2. Push branch `claude/render-deploy-ready`, open PR to `main`, and wait for CI checks (`backend`, `frontend`, `docker`, `audit`) to pass.
3. Merge only with owner approval, then follow [`docs/deployment/render.md`](render.md) and [`docs/deployment/vercel.md`](vercel.md) step by step with the owner.
