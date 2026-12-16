# Architecture Decision — ChronoMate Production Deployment

## Selected Architecture

- **API + Telegram Bot Webhook (`chronomate-api`)**: Render Web Service (`starter` plan, Docker from `backend/Dockerfile`, `numInstances: 1`) with a 5 GB Render persistent disk mounted at `/var/lib/chronomate/uploads` (`FILE_STORAGE_ROOT`).
- **Reminder Worker (`chronomate-reminders`)**: Render Background Worker (`starter` plan, Docker from `backend/Dockerfile`, command `python worker.py`, `numInstances: 1`).
- **Database (`chronomate-db`)**: Render Managed PostgreSQL (`basic-256mb`).
- **Cache / FSM / Rate Limits (`chronomate-kv`)**: Render Key Value (`free` plan, Redis-compatible).
- **Mini App Frontend**: Vercel static deployment (`frontend/` root directory, Vite build to `dist/`).
- **DNS / Edge (optional)**: Cloudflare for custom domain (`api.<domain>` -> Render, `app.<domain>` -> Vercel).

## Rationale

### Why Webhook Mode in the API Process
Render persistent disks can attach to **only one service**. Both the FastAPI file-download/upload routes and the Telegram bot handlers (`app/bot/handlers/files.py`, `app/bot/handlers/backup.py`) read and write attachments on `FILE_STORAGE_ROOT`. Embedding the `aiogram` webhook receiver (`POST /api/v1/bot/webhook`) inside `chronomate-api` allows both API requests and bot commands to share the same persistent disk cleanly without an external object store.

### Why the Reminder Worker Is Separate
`backend/worker.py` polls PostgreSQL (`reminders` table with lease-based locking) and sends due notifications via the Telegram Bot API. It does not touch `FILE_STORAGE_ROOT`, so it runs safely as its own background worker service without disk attachment.

### Why `numInstances: 1`
Local disk storage (`FILE_STORAGE_ROOT`) is local to one Render disk mount. Running multiple API instances against a single local disk is unsupported; `numInstances` is pinned to `1`.

## Trade-offs

- **Brief deploy downtime**: single-instance rolling/recreate deploys briefly interrupt HTTP traffic; Telegram automatically retries failed webhook deliveries.
- **Inline webhook execution**: `/api/v1/bot/webhook` awaits `dp.feed_update(...)` during the HTTP request, so slow bot handlers increase response latency.
- **Paid Render tiers**: `starter` web, `starter` worker, and `basic-256mb` PostgreSQL incur monthly hosting costs (free web instances sleep and have no persistent disk).
- **Non-persistent Key Value**: the free `chronomate-kv` tier is in-memory without persistence (acceptable because it holds ephemeral aiogram FSM state and short-window rate-limit counters).

## Rejected Alternatives

1. **Serverless functions (Vercel Functions / Cloudflare Workers for API or bot)**: incompatible with persistent local disk storage, long-running reminder worker loops, and the stateful Python/FastAPI/aiogram runtime.
2. **Separate polling bot service + shared disk**: Render disks cannot be mounted by two services simultaneously, and running polling alongside a webhook causes `409 Conflict`.
3. **Sharing services, database, or bot token with `English_bot`**: rejected; they are unrelated products with separate schemas, tokens, and lifecycles.

## Future Evolution

- Move attachment and backup storage from `FILE_STORAGE_ROOT` to **Cloudflare R2** or **Amazon S3** (presigned/streamed via backend). Once storage is externalized, `chronomate-api` can scale horizontally (`numInstances > 1`).
- Optionally decouple slow webhook updates onto a background queue if handler latency grows.
