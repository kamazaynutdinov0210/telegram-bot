# Environment Variables Reference

All backend settings are defined in [`backend/app/core/config.py`](../../backend/app/core/config.py). When `APP_ENV=production`, `Settings.validate_runtime()` fails startup if any required security, URL, database, or limit constraint is violated.

> **Important:**
> - `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, and `POSTGRES_PORT` in root `.env.example` are **only for `docker-compose.yml`**. The Python backend reads `DATABASE_URL` and `DATABASE_SYNC_URL`.
> - `TELEGRAM_WEBHOOK_URL` must **NOT** be set on `chronomate-reminders` (worker), and `python -m app.bot.polling` refuses to start if `TELEGRAM_WEBHOOK_URL` is set.
> - `VITE_API_URL` is a **frontend build-time** variable (`frontend/.env.example`), read by Vite when building `frontend/dist/`.

## Backend Variables (`Settings`)

### Application

| Variable | Service | Default | Production Rule |
|----------|---------|---------|-----------------|
| `APP_NAME` | API, Worker | `ChronoMate` | Display name in FastAPI title |
| `APP_ENV` | API, Worker | `development` | Must be `production` on Render (enables strict validation, HSTS/CSP, disables `/docs` & `/redoc`) |
| `DEBUG` | API, Worker | `false` | Must be `false` in production |
| `API_V1_PREFIX` | API | `/api/v1` | Keep `/api/v1` (frontend and webhook path depend on it) |
| `PUBLIC_BASE_URL` | API, Worker | `http://localhost:8000` | Required `https://` API base URL (no trailing slash) |

### Security & Tokens

| Variable | Service | Default | Production Rule |
|----------|---------|---------|-----------------|
| `JWT_SECRET_KEY` | API | dev placeholder | Required `>= 32` chars, high entropy, no placeholder markers, distinct from `FILE_TOKEN_SECRET` |
| `JWT_ALGORITHM` | API | `HS256` | One of `HS256`, `HS384`, `HS512` |
| `JWT_EXPIRE_MINUTES` | API | `60` | Session JWT lifetime in minutes |
| `FILE_TOKEN_SECRET` | API | dev placeholder | Required `>= 32` chars, high entropy, distinct from `JWT_SECRET_KEY` |
| `FILE_TOKEN_TTL_SECONDS` | API | `300` | Signed attachment/backup download URL TTL |
| `OAUTH_ENCRYPTION_KEY` | API, Worker | zeroed base64 placeholder | Valid 32-byte URL-safe base64 Fernet key; **must match** across API and Worker and be backed up |

### Telegram Bot & Mini App

| Variable | Service | Default | Production Rule |
|----------|---------|---------|-----------------|
| `TELEGRAM_BOT_TOKEN` | API, Worker | `""` | Valid `@BotFather` token (`\d{5,15}:[A-Za-z0-9_-]{30,}`), dedicated to ChronoMate |
| `TELEGRAM_BOT_USERNAME` | API, Worker | `ChronoMateBot` | Set in `chronomate-shared` to your bot's real username (without `@`) |
| `TELEGRAM_MINI_APP_URL` | API, Worker | `http://localhost:5173` | Must be `https://` (Vercel/custom Mini App URL) or empty |
| `TELEGRAM_INIT_DATA_MAX_AGE_SECONDS` | API | `300` | Maximum allowed age of Mini App `initData` |
| `TELEGRAM_WEBHOOK_URL` | API only | `""` | `https://<api-host>/api/v1/bot/webhook` on API; **leave unset on Worker** |
| `TELEGRAM_WEBHOOK_SECRET` | API only | `""` | Required (`>= 16` chars) when `TELEGRAM_WEBHOOK_URL` is set |

### Database & Redis

| Variable | Service | Default | Production Rule |
|----------|---------|---------|-----------------|
| `DATABASE_URL` | API, Worker | local `postgresql+asyncpg://...` | Render `fromDatabase` connection string (`postgres://` / `postgresql://` auto-normalised to `postgresql+asyncpg://`); password `>= 12` chars and non-default |
| `DATABASE_SYNC_URL` | API (`alembic`) | local `postgresql+psycopg://...` | Auto-derived from `DATABASE_URL` with `postgresql+psycopg://` unless set explicitly |
| `REDIS_URL` | API, Worker | `redis://localhost:6379/0` | Render Key Value `connectionString` (used for aiogram FSM + rate limits) |

### File Storage

| Variable | Service | Default | Production Rule |
|----------|---------|---------|-----------------|
| `FILE_STORAGE_ROOT` | API | `./uploads` | Set to `/var/lib/chronomate/uploads` (Render persistent disk mount) |
| `MAX_FILE_SIZE_MB` | API | `20` | Max single upload size in MB |
| `MAX_FILES_PER_ITEM` | API | `10` | Max attachments per calendar item |
| `STORAGE_QUOTA_MB` | API | `1024` | Per-user storage quota in MB |
| `ALLOWED_FILE_EXTENSIONS` | API | `pdf,docx,xlsx,pptx,txt,md,csv,png,jpg,jpeg,webp` | Comma-separated allow-list |

### Google Calendar OAuth 2.0 (Optional)

| Variable | Service | Default | Production Rule |
|----------|---------|---------|-----------------|
| `GOOGLE_CLIENT_ID` | API | `""` | Must be set together with `GOOGLE_CLIENT_SECRET` if enabled |
| `GOOGLE_CLIENT_SECRET` | API | `""` | Must be set together with `GOOGLE_CLIENT_ID` if enabled |
| `GOOGLE_REDIRECT_URI` | API | `http://localhost:8000/api/v1/integrations/google/callback` | Must be `https://<api-host>/api/v1/integrations/google/callback` when Google OAuth is enabled |

### Reminder Worker

| Variable | Service | Default | Production Rule |
|----------|---------|---------|-----------------|
| `REMINDER_POLL_INTERVAL_SECONDS` | Worker | `15` | Poll interval in seconds |
| `REMINDER_MAX_RETRIES` | Worker | `5` | Max delivery attempts per reminder |
| `REMINDER_BATCH_SIZE` | Worker | `50` | Reminders claimed per poll |
| `REMINDER_PROCESSING_LEASE_SECONDS` | Worker | `600` | Lease timeout before abandoned reminders are reclaimed |

### API Protection, CORS, and Backups

| Variable | Service | Default | Production Rule |
|----------|---------|---------|-----------------|
| `CORS_ORIGINS` | API, Worker | `["http://localhost:5173","https://web.telegram.org"]` | Comma-separated explicit `https://` origins (no `*`, no `localhost`), e.g. Vercel Mini App URL |
| `RATE_LIMIT_ENABLED` | API | `true` | Keep `true` in production |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | API | `240` | Must be `> 0` |
| `AUTH_RATE_LIMIT_PER_MINUTE` | API | `20` | Must be `> 0` |
| `MAX_REQUEST_BODY_MB` | API | `25` | Must be `> 0` |
| `TRUST_PROXY_HEADERS` | API | `false` | Set `true` on Render |
| `TRUSTED_PROXY_HOPS` | API | `1` | `1` for Render alone; `2` if Cloudflare proxies in front of Render |
| `MAX_BACKUP_SIZE_MB` | API | `100` | Must be `> 0` |
| `MAX_BACKUP_ENTRIES` | API | `5000` | Must be `> 0` |
| `MAX_BACKUP_UNCOMPRESSED_MB` | API | `500` | Must be `>= MAX_BACKUP_SIZE_MB` |
| `MAX_BACKUP_COMPRESSION_RATIO` | API | `100` | Must be `> 0` |

## Frontend Variables (`frontend/.env.example`)

| Variable | Scope | Example | Notes |
|----------|-------|---------|-------|
| `VITE_API_URL` | Vercel build-time | `https://chronomate-api.onrender.com` | Public URL of `chronomate-api`, no trailing slash, no `/api/v1`. Changing it requires rebuilding/redeploying on Vercel. |
