# Deployment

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
