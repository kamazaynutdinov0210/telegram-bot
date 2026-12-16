# How to Add and Connect Vercel + Render (Step-by-Step)

This guide walks through setting up **Vercel** (Mini App frontend) and **Render** (FastAPI API + Telegram webhook, reminder worker, PostgreSQL, and Key Value) together from scratch for `kamazaynutdinov0210/telegram-bot`.

> **Quick links:**
> - Render Blueprint: [`render.yaml`](../../render.yaml) | Detailed Render guide: [`render.md`](render.md)
> - Vercel config: [`frontend/vercel.json`](../../frontend/vercel.json) | Detailed Vercel guide: [`vercel.md`](vercel.md)
> - All environment variables: [`environment-variables.md`](environment-variables.md)
> - Optional custom domains: [`cloudflare.md`](cloudflare.md)
> - Architecture & trade-offs: [`architecture-decision.md`](architecture-decision.md)

---

## Overview: How Vercel and Render Fit Together

| Platform | What It Runs | Source Directory / Config | Public URL Role |
|----------|--------------|---------------------------|-----------------|
| **Vercel** | React 18 + Vite Telegram Mini App (`dist/`) | [`frontend/`](../../frontend) ([`vercel.json`](../../frontend/vercel.json)) | Used as `TELEGRAM_MINI_APP_URL` and `CORS_ORIGINS` on Render |
| **Render Web Service** (`chronomate-api`) | FastAPI REST API + Telegram **webhook** (`POST /api/v1/bot/webhook`) + 5 GB disk (`/var/lib/chronomate/uploads`) | [`backend/Dockerfile`](../../backend/Dockerfile) ([`render.yaml`](../../render.yaml)) | Used as `VITE_API_URL` on Vercel and `PUBLIC_BASE_URL` / `TELEGRAM_WEBHOOK_URL` on Render |
| **Render Background Worker** (`chronomate-reminders`) | `python worker.py` (reminder delivery) | [`backend/Dockerfile`](../../backend/Dockerfile) ([`render.yaml`](../../render.yaml)) | Connects to `chronomate-db` and Telegram Bot API (no webhook URL) |
| **Render PostgreSQL & Key Value** | `chronomate-db` + `chronomate-kv` | Provisioned automatically by [`render.yaml`](../../render.yaml) | Injected via `DATABASE_URL` and `REDIS_URL` |

> **Critical rule:** Use **one update mode per bot token**. Production uses **webhook mode** inside `chronomate-api`. Never run `python -m app.bot.polling` with the production token, and never share a token or database with `English_bot`.

---

## Step 1 — Create Bot Token & Secrets (Local Terminal)

1. Open `@BotFather` in Telegram, run `/newbot`, and save the new ChronoMate bot token (`TELEGRAM_BOT_TOKEN`) and username (`TELEGRAM_BOT_USERNAME`, without `@`).
2. Generate and store two secrets in a password manager (never commit them):
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"                        # TELEGRAM_WEBHOOK_SECRET
   python3 -c "import base64,os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"  # OAUTH_ENCRYPTION_KEY
   ```
   > **Warning:** Losing `OAUTH_ENCRYPTION_KEY` makes stored Google Calendar OAuth tokens unreadable.

---

## Step 2 — Add the Frontend on Vercel

1. Sign in to [Vercel](https://vercel.com/new) -> **Add New -> Project** -> import `kamazaynutdinov0210/telegram-bot`.
2. Configure the project:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Install Command:** `npm ci`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
   - **Node.js Version:** `20.x`
3. Under **Environment Variables**, add:
   - `VITE_API_URL` = `https://chronomate-api.onrender.com` *(no trailing slash, no `/api/v1`; update in Step 4 if Render gives a different hostname)*
4. Click **Deploy** and copy the resulting production URL (for example, `https://chronomate.vercel.app`).

See [`vercel.md`](vercel.md) for iframe and caching details.

---

## Step 3 — Add the Backend on Render (Blueprint)

1. Sign in to [Render Dashboard](https://dashboard.render.com/) -> **New -> Blueprint**.
2. Connect GitHub repository `kamazaynutdinov0210/telegram-bot` and choose branch `main`. Render reads [`render.yaml`](../../render.yaml) automatically.
3. Fill in the `sync: false` environment variables:
   - **On both `chronomate-api` and `chronomate-reminders`:**
     - `TELEGRAM_BOT_TOKEN` = your `@BotFather` token
     - `OAUTH_ENCRYPTION_KEY` = your generated Fernet key (identical on both services)
     - `PUBLIC_BASE_URL` = `https://chronomate-api.onrender.com`
     - `TELEGRAM_MINI_APP_URL` = your Vercel URL from Step 2
     - `CORS_ORIGINS` = your Vercel URL from Step 2
   - **On `chronomate-api` only:**
     - `TELEGRAM_WEBHOOK_URL` = `https://chronomate-api.onrender.com/api/v1/bot/webhook`
     - `TELEGRAM_WEBHOOK_SECRET` = your generated webhook secret (`>= 16` chars)
     - `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` = leave blank unless Google Calendar sync is configured
     - `GOOGLE_REDIRECT_URI` = `https://chronomate-api.onrender.com/api/v1/integrations/google/callback`
   - **In environment group `chronomate-shared`:**
     - Set `TELEGRAM_BOT_USERNAME` to your bot's real `@BotFather` username (without `@`).
4. Review the paid plan items (`starter` web service, `starter` worker, `basic-256mb` PostgreSQL) and click **Apply**.

See [`render.md`](render.md) for backup, rollback, and troubleshooting instructions.

---

## Step 4 — Align URLs (Only If Render Assigns a Different Hostname)

If Render assigns a URL with a random suffix (for example `https://chronomate-api-abcd.onrender.com`) instead of `https://chronomate-api.onrender.com`:

1. **On Render (`chronomate-api` & `chronomate-reminders`):** update `PUBLIC_BASE_URL`, `TELEGRAM_WEBHOOK_URL` (API only), and `GOOGLE_REDIRECT_URI` (API only) to use the actual Render URL, then trigger a redeploy.
2. **On Vercel:** update `VITE_API_URL` to the actual Render URL (no trailing slash, no `/api/v1`) and trigger a **Redeploy** (because `VITE_API_URL` is a Vite build-time variable).

*(Optional)* To put both behind your own domain (`api.<domain>` and `app.<domain>`), follow [`cloudflare.md`](cloudflare.md).

---

## Step 5 — Verify Both Platforms End-to-End

1. Check Render API health and persistent disk readiness:
   ```bash
   curl -fsS https://<your-render-api-host>/api/v1/health
   # {"status":"ok","database":"connected"}

   curl -fsS https://<your-render-api-host>/api/v1/health/ready
   # {"status":"ok","database":"connected","storage":"writable"}
   ```
2. Verify Telegram registered the webhook (run locally; never commit `<TOKEN>`):
   ```bash
   curl -s "https://api.telegram.org/bot<TOKEN>/getWebhookInfo"
   ```
   Confirm `url` matches `TELEGRAM_WEBHOOK_URL` and `last_error_message` is empty.
3. In Telegram:
   - Send `/start` to your bot and confirm the **Open ChronoMate** button opens your Vercel Mini App and signs in.
   - Create an item with a reminder 2–3 minutes ahead and verify delivery in `chronomate-reminders` logs.
   - Upload an attachment, run **Manual Deploy** on `chronomate-api`, and confirm the attachment still downloads afterward.
