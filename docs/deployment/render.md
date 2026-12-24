# Deploying ChronoMate on Render

> Looking for the combined end-to-end walkthrough? See [`setup-vercel-and-render.md`](setup-vercel-and-render.md).

ChronoMate's backend runs on Render using the Blueprint in [`render.yaml`](../../render.yaml):

- `chronomate-api`: Docker Web Service (`uvicorn app.main:app`, webhook mode + REST API + `/var/lib/chronomate/uploads` persistent disk)
- `chronomate-reminders`: Docker Background Worker (`python worker.py`)
- `chronomate-db`: Managed PostgreSQL (`chronomate`)
- `chronomate-kv`: Key Value (Redis-compatible)

> **Rule:** One update mode per bot token. Production uses **webhook mode** inside `chronomate-api`. Never run `python -m app.bot.polling` against the production token, and never set `TELEGRAM_WEBHOOK_URL` on the worker.

## 1. Prerequisites (Owner Actions)

1. Create a **new** bot in `@BotFather` dedicated to ChronoMate (never reuse `English_bot`'s token).
2. Generate and save secrets in a password manager:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"          # TELEGRAM_WEBHOOK_SECRET
   python3 -c "import base64,os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"  # OAUTH_ENCRYPTION_KEY
   ```
   > **Warning:** Losing `OAUTH_ENCRYPTION_KEY` makes stored Google Calendar OAuth tokens unreadable.
3. Deploy the Mini App on Vercel first (see [`vercel.md`](vercel.md)) so you have the exact `https://...` Mini App URL.

## 2. Create the Blueprint on Render

1. Open **Render Dashboard -> New -> Blueprint** and connect `kamazaynutdinov0210/telegram-bot` on branch `main`.
2. Fill the `sync: false` environment variables:
   - **Both `chronomate-api` and `chronomate-reminders`:**
     - `TELEGRAM_BOT_TOKEN`: BotFather token
     - `OAUTH_ENCRYPTION_KEY`: generated Fernet key (same value on both)
     - `PUBLIC_BASE_URL`: `https://chronomate-api.onrender.com` (or your Render/custom API URL)
     - `TELEGRAM_MINI_APP_URL`: Vercel Mini App URL
     - `CORS_ORIGINS`: Vercel Mini App URL (comma-separated if adding custom domain)
   - **`chronomate-api` only:**
     - `TELEGRAM_WEBHOOK_URL`: `https://chronomate-api.onrender.com/api/v1/bot/webhook`
     - `TELEGRAM_WEBHOOK_SECRET`: generated webhook secret (`>= 16` chars)
     - `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`: leave empty unless Google Calendar sync is configured
     - `GOOGLE_REDIRECT_URI`: `https://chronomate-api.onrender.com/api/v1/integrations/google/callback`
   - **Environment group `chronomate-shared`:**
     - Update `TELEGRAM_BOT_USERNAME` to the actual BotFather username (without `@`).
3. Confirm the paid plan charges (`starter` web service, `starter` worker, `basic-256mb` PostgreSQL) and click **Apply**.
4. If Render assigns a service URL other than `chronomate-api.onrender.com`, update `PUBLIC_BASE_URL`, `TELEGRAM_WEBHOOK_URL`, and `GOOGLE_REDIRECT_URI` on Render and `VITE_API_URL` on Vercel, then redeploy both.

## 3. Post-Deploy Verification

1. Health & readiness probes:
   ```bash
   curl -fsS https://<api-host>/api/v1/health
   # Expected: {"status":"ok","database":"connected"}

   curl -fsS https://<api-host>/api/v1/health/ready
   # Expected: {"status":"ok","database":"connected","storage":"writable"}
   ```
2. Verify Telegram webhook registration from your local machine (never commit the token):
   ```bash
   curl -s "https://api.telegram.org/bot<TOKEN>/getWebhookInfo"
   ```
   Confirm `url` matches `TELEGRAM_WEBHOOK_URL` and `last_error_message` is empty.
3. End-to-end checks in Telegram:
   - Send `/start` and verify the bot replies and registers the "Open ChronoMate" menu button.
   - Open the Mini App and verify authentication succeeds.
   - Create an item with a reminder 2–3 minutes ahead and verify delivery in `chronomate-reminders` logs.
   - Upload an attachment, trigger a **Manual Deploy** of `chronomate-api`, and confirm the attachment still downloads afterward.
   - Inspect `chronomate-api` and `chronomate-reminders` logs to ensure no tokens or secrets are printed.

### Storage Permission Fallback
`backend/Dockerfile` runs as uid `1000` (`chronomate`). If `/api/v1/health/ready` reports `"storage":"unavailable"` because the Render disk mount is owned by `root`, add a small startup entrypoint that `chown`s `/var/lib/chronomate/uploads` as root and drops privileges to uid `1000` via `setpriv` before `exec "$@"`, test it, and redeploy with owner approval.

## 4. Logs, Backups, and Rollback

- **Logs**: inspect live logs in Render Dashboard for `chronomate-api` (HTTP + bot webhook) and `chronomate-reminders` (reminder loop).
- **Backups**: verify automatic Render PostgreSQL backups/recovery on the database page and daily snapshots on `chronomate-uploads`. Users can also export application data via `/backup` in Telegram.
- **Rollback**: use **Render -> Service -> Deploys -> Rollback**. Because Alembic migrations are forward-only, if a bad migration ran, restore `chronomate-db` from a pre-deploy backup **before** rolling back the service code.

## 5. Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Startup fails with `Unsafe production configuration` | Missing/weak secret, `http://` URL, `localhost` in `CORS_ORIGINS`, or invalid `TELEGRAM_BOT_TOKEN` | Check the bulleted lines in the error message and fix the matching Render env var. |
| Bot is silent / `/start` gets no reply | `TELEGRAM_WEBHOOK_URL` unset, wrong token, or polling stole updates | Confirm `TELEGRAM_WEBHOOK_URL` is set on `chronomate-api`, check `getWebhookInfo`, and ensure no local `app.bot.polling` is running. |
| `401 Unauthorized` on `POST /api/v1/bot/webhook` | `TELEGRAM_WEBHOOK_SECRET` mismatch between Render and Telegram `setWebhook` | Restart `chronomate-api` so lifespan re-runs `register_webhook`, or check `TELEGRAM_WEBHOOK_SECRET`. |
| `/api/v1/health/ready` returns `503` with `storage: unavailable` | Persistent disk missing or not writable by uid `1000` | Check disk mount path `/var/lib/chronomate/uploads` and apply the `setpriv` `chown` entrypoint if needed. |
| Mini App fails with CORS error in browser/Telegram | `CORS_ORIGINS` missing exact `https://` Vercel/custom Mini App origin | Set `CORS_ORIGINS` to the exact `https://` Mini App URL (no trailing slash) and redeploy. |
| All users receive `429 Too Many Requests` | `TRUST_PROXY_HEADERS=false` or wrong `TRUSTED_PROXY_HOPS` causing shared proxy IP bucket | Set `TRUST_PROXY_HEADERS=true` and `TRUSTED_PROXY_HOPS=1` (Render alone) or `2` (Cloudflare + Render). |
