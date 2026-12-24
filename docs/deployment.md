# Deployment

> **Production setup:** Follow the step-by-step [`docs/deployment/setup-vercel-and-render.md`](deployment/setup-vercel-and-render.md) guide (or the service-specific [`render.md`](deployment/render.md), [`vercel.md`](deployment/vercel.md), and [`cloudflare.md`](deployment/cloudflare.md) docs).

## Local development (Windows, current workflow)
1. `cp .env.example .env` and fill in secrets/token.
2. `docker compose up -d postgres` (local Postgres on port 5433).
3. Backend: `.\.venv\Scripts\python.exe -m alembic upgrade head`
4. API: `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
5. App + API proxy: `cd frontend && npm run build && npm run serve:all` (port 8080)
6. Tunnel: `.\start_tunnel.ps1` (writes the new URL into `.env`)
7. Bot: `.\.venv\Scripts\python.exe -m app.bot.polling`
8. Worker (optional): `.\.venv\Scripts\python.exe worker.py`

Keep the API, app server, tunnel and bot running. A tunnel restart changes the URL —
restart the bot and reopen the Mini App.

## Docker Compose
`docker compose up -d --build` starts Postgres, Redis, API, bot, worker and Mini App (nginx).
For production, switch the bot to webhook mode (`TELEGRAM_WEBHOOK_URL`, `TELEGRAM_WEBHOOK_SECRET`).

## Production checklist
- HTTPS everywhere; `APP_ENV=production` (disables `/docs`).
- Generated secrets for JWT, file tokens, OAuth encryption, DB and webhook.
- Public URL for the Mini App and a public API origin in `CORS_ORIGINS`.
- Restrictive permissions on the private storage volume.
- Retention job for deleted attachments and old backups.
- Monitor reminder worker logs and backup failures.

## Deploy / rollback runbook

### Deploy sequence (manual, explicit-config only)

1. **Backup** — Take a filesystem snapshot of the Postgres data volume and the private
   attachments volume (`chronomate_pgdata`, `chronomate_uploads`). Also run
   `/api/v1/backup/export` and download the archive as an application-level backup.
2. **Migrate** — Run `alembic upgrade head` against the production database. Verify a
   single head first (`alembic heads`). Never downgrade a production database.
3. **Health check** — Call `/api/v1/health` (liveness) and `/api/v1/health/ready`
   (readiness: DB + writable storage). Confirm both return HTTP 200.
4. **Smoke test** — Authenticate a test user via `/api/v1/auth/telegram`, create an item,
   and verify `/api/v1/items` returns it. Confirm the reminder worker heartbeat is
   progressing (check worker logs or metrics).
5. **Cut over** — Restart API, bot and worker containers with the new image. Point the
   Telegram webhook at `/api/v1/bot/webhook` (webhook mode) if not already configured.

### Rollback sequence

1. **Stop** the new API/bot/worker containers to halt traffic and reminder delivery.
2. **Revert** the container images to the previous known-good tag.
3. **Restore** the Postgres data volume and attachments volume from the pre-deploy
   snapshot (step 1 above). This is the authoritative rollback — migrations are
   forward-only and are never reversed in production.
4. **Restart** API, bot and worker with the previous image.
5. **Verify** `/api/v1/health` and `/api/v1/health/ready` return HTTP 200, and confirm
   reminder delivery resumes in worker logs.

### Safety rules
- Never run destructive operations on production data (no `DROP DATABASE`, no data
  deletion, no force pushes).
- Migrations are forward-only; verify a single head before applying.
- Secrets never enter the image or version control; they are injected via `.env` at
  runtime.

