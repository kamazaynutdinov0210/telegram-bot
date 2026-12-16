# ChronoMate

**AI-powered Telegram calendar & academic organizer.**

ChronoMate lets you manage events, assignments, exams, deadlines, and personal tasks directly in Telegram — with natural-language creation, reliable reminders, Google Calendar sync, interactive event cards, secure file attachments, and a polished Telegram Mini App.

---

## Table of Contents

1. [Architecture](#architecture)
2. [Repository Structure](#repository-structure)
3. [Features](#features)
4. [Prerequisites](#prerequisites)
5. [Quick Start (Docker)](#quick-start-docker)
6. [Local Development](#local-development)
7. [Configuration](#configuration)
8. [Database Migrations](#database-migrations)
9. [Running Services](#running-services)
10. [Testing](#testing)
11. [Telegram Bot Setup](#telegram-bot-setup)
12. [Google Calendar Setup](#google-calendar-setup)
13. [Telegram Mini App Setup](#telegram-mini-app-setup)
14. [Security Notes](#security-notes)
15. [Production Deployment](#production-deployment)
16. [Troubleshooting](#troubleshooting)

---

## Architecture

ChronoMate uses a modular, security-first design with a shared Python domain layer serving both the Telegram Bot and the Mini App. See [`docs/architecture.md`](docs/architecture.md) for full diagrams and the milestone roadmap.

```
Telegram User ──► Telegram Bot API ──► aiogram Bot ──┐
                                                     ├──► Domain Services ──► PostgreSQL
Mini App (React) ──► FastAPI REST ───────────────────┘         │
       │                                                      ├──► Private File Storage
       └──► Telegram initData (HMAC verified)                  ├──► Google Calendar API
                                                               └──► Persistent Reminder Worker
```

- **Backend**: FastAPI, SQLAlchemy 2.0 (async), Alembic, aiogram 3, PostgreSQL, Redis (optional)
- **Frontend**: React 18 + TypeScript + Vite
- **Storage**: Opaque UUID file keys, never exposed publicly
- **Reminders**: DB-backed with `FOR UPDATE SKIP LOCKED`, retries, idempotency

---

## Repository Structure

```
.
├── backend/
│   ├── app/
│   │   ├── api/v1/            # FastAPI routers (auth, items, dates, attachments, bot webhook, integrations)
│   │   ├── bot/               # aiogram dispatcher, keyboards, formatting, handlers, service
│   │   ├── core/              # config + security primitives (HMAC, JWT, Fernet, file tokens)
│   │   ├── db/                # engine, session, declarative base
│   │   ├── models/            # SQLAlchemy ORM models
│   │   ├── repositories/      # data access with strict ownership checks
│   │   ├── schemas/           # Pydantic request/response models
│   │   ├── services/          # business logic (calendar, attachments, NLP, storage, Google)
│   │   └── worker/            # persistent reminder worker
│   ├── alembic/versions/      # database migrations
│   ├── tests/                 # pytest suite
│   ├── worker.py              # worker entrypoint
│   └── Dockerfile
├── frontend/                  # React + TypeScript Mini App
│   ├── src/
│   │   ├── api/               # typed API client
│   │   ├── components/        # EventCard, EventEditor, UI primitives
│   │   ├── context/           # auth/theme context
│   │   ├── pages/             # Dashboard, Calendar, DateDetail, Items, Files, Settings
│   │   └── telegram.ts        # Telegram WebApp SDK helper
│   ├── Dockerfile
│   └── nginx.conf
├── docs/architecture.md
├── .env.example
├── docker-compose.yml
└── README.md
```

---

## Features

- **Natural-language creation**: "CS301 Lab Report due Friday 5pm high priority"
- **Calendar views**: month / week / day with per-day item dots
- **Date detail**: full schedule with times, priorities, statuses, and attachments grouped per item
- **File attachments**: upload via Telegram or Mini App, magic-byte validated, securely streamed via short-lived signed tokens
- **Interactive event cards**: edit, reschedule, complete, delete, reminders, attachments
- **Reminders**: persistent, crash-recoverable, exponential-backoff retries, duplicate-safe
- **Google Calendar**: OAuth 2.0 with Fernet-encrypted tokens, push/pull sync
- **Themes**: light and dark, following Telegram's color scheme
- **Extended features**: Smart Capture Inbox, assignment workspace,
  reminder-aware date detail, actionable reminder cards, deadline intelligence, recurring
  schedules, focus mode, and token-based personalization.

New bot commands: `/deadlines`, `/focus`, `/app`, `/search`, `/backup`.
New Mini App tabs: Search, Deadlines, Focus, Alerts, Backup, Style.

### P0 product foundation (current cycle)
Onboarding wizard, DB-side global search, `Ctrl+K` command palette, private ZIP
backup/restore with preview and confirmation, notification center, and accessibility
tokens (high contrast, larger text, reduced motion, focus indicators).

P1 adds a deterministic daily planner with explainable time-block suggestions and
workload analysis (`/plan`, Plan tab), plus semesters, courses, a transparent weighted
grade calculator and course workspaces (`/courses`, Courses tab), plus exam prep plans
and a CSV/JSON syllabus import with a review-before-create workflow.

P2 adds habits/routines, projects with milestones and cycle-safe dependencies,
weekly reviews and personal availability settings (`/habits`, `/review`, Habits,
Projects and Review tabs).

P3 adds a Markdown knowledge vault with tags/links/backlinks and transparent
insights with deadline risk and dismissible suggestions (Notes and Insights tabs).

P4 adds optional shared workspaces with roles, invitations, item sharing, comments
and activity history (Spaces tab). AI and extra external integrations remain
intentionally optional and are not required by any core feature.

### Product UI redesign
The Mini App now follows a refined midnight/violet design system with six primary
destinations plus an integrated Create slot (Home, Plan, Focus, Create, Library,
Achieve, More), category workspaces, a redesigned agenda-style dashboard, a
circular focus timer, folder chips with storage usage, and a professional command
palette. Quick Create is a bottom sheet launched from the Create nav item with
eight real flows (task, event, assignment, exam, project, note, habit, file).
Telegram menus mirror the same category structure with chat-first hub keyboards;
the Mini App is an optional supplement that opens into the selected workspace.
See [`docs/design-system.md`](docs/design-system.md) and
[`docs/bot-navigation.md`](docs/bot-navigation.md).

Additional docs: [`docs/database-schema.md`](docs/database-schema.md),
[`docs/security.md`](docs/security.md),
[`docs/deployment.md`](docs/deployment.md),
[`docs/backup-restore.md`](docs/backup-restore.md),
[`docs/folders-and-storage.md`](docs/folders-and-storage.md),
[`docs/bot-navigation.md`](docs/bot-navigation.md),
[`docs/user-guide.md`](docs/user-guide.md).

---

## Prerequisites

- Docker & Docker Compose (recommended), **or**
- Python 3.12+, Node.js 20+, PostgreSQL 16+, Redis 7+

---

## Quick Start (Docker)

1. **Copy the environment template:**

   ```bash
   cp .env.example .env
   ```

2. **Generate secrets** and paste into `.env`:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"   # JWT_SECRET_KEY
   python -c "import secrets; print(secrets.token_urlsafe(48))"   # FILE_TOKEN_SECRET
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # OAUTH_ENCRYPTION_KEY
   ```

3. **Fill in your Telegram bot token**, DB password, and (optionally) Google OAuth credentials.

4. **Build and start all services:**

   ```bash
   docker compose up -d --build
   ```

5. **Verify:**

   ```bash
   curl http://localhost:8000/api/v1/health
   # {"status":"ok","database":"connected"}
   ```

6. Open `http://localhost:5173` for the Mini App (or configure it as a Telegram Mini App URL).

---

## Local Development

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
uv sync                            # runtime + dev deps from uv.lock (pip: `pip install .` installs runtime deps only)
```

Create `.env` at the project root (the backend reads `.env` from its working directory — copy it there too, or export variables).

Run the API:

```bash
uvicorn app.main:app --reload --port 8000
```

Run the bot (separate terminal):

```bash
python -m app.bot.polling
```

Run the reminder worker (separate terminal):

```bash
python worker.py
```

### Frontend + bot + worker

For Telegram you need a public HTTPS URL. The unified server serves the Mini App
and proxies `/api/*` to FastAPI on one port:

```bash
cd frontend
npm run build          # build dist/
npm run serve:all      # serves app + API proxy on http://127.0.0.1:8080
```

Then, from the project root, start the tunnel (auto-updates `.env` with the new URL):

```powershell
.\start_tunnel.ps1
```

Restart the bot so it registers the new Mini App menu button:

```bash
cd backend
python -m app.bot.polling
```

Run the reminder worker in another terminal:

```bash
cd backend
python worker.py
```

> Use the virtualenv Python on Windows: `.\.venv\Scripts\python.exe`

---

## Configuration

All configuration is via environment variables (see `.env.example`). Key groups:

| Group | Variables |
|-------|-----------|
| App | `APP_NAME`, `APP_ENV`, `API_V1_PREFIX`, `PUBLIC_BASE_URL` |
| Security | `JWT_SECRET_KEY`, `FILE_TOKEN_SECRET`, `OAUTH_ENCRYPTION_KEY`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`, `FILE_TOKEN_TTL_SECONDS` |
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_MINI_APP_URL`, `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_WEBHOOK_URL`, `TELEGRAM_INIT_DATA_MAX_AGE_SECONDS` |
| Database | `DATABASE_URL`, `DATABASE_SYNC_URL`, `POSTGRES_*` |
| Files | `FILE_STORAGE_ROOT`, `MAX_FILE_SIZE_MB`, `MAX_FILES_PER_ITEM`, `ALLOWED_FILE_EXTENSIONS`, `STORAGE_QUOTA_MB` |
| API protection | `RATE_LIMIT_ENABLED`, `RATE_LIMIT_REQUESTS_PER_MINUTE`, `AUTH_RATE_LIMIT_PER_MINUTE`, `MAX_REQUEST_BODY_MB`, `TRUST_PROXY_HEADERS` |
| Backup | `MAX_BACKUP_SIZE_MB`, `MAX_BACKUP_ENTRIES`, `MAX_BACKUP_UNCOMPRESSED_MB`, `MAX_BACKUP_COMPRESSION_RATIO` |
| Redis | `REDIS_URL` |
| Google | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` |
| Reminders | `REMINDER_POLL_INTERVAL_SECONDS`, `REMINDER_MAX_RETRIES`, `REMINDER_BATCH_SIZE`, `REMINDER_PROCESSING_LEASE_SECONDS` |

Notes:

- `APP_ENV=production` enables strict startup validation: strong secrets, HTTPS public
  URLs, no wildcard/localhost CORS, PostgreSQL DB, positive limits and a valid Telegram
  Bot token are all required. Development and test stay permissive.
- Rate limits use Redis when reachable (multi-instance) and an in-memory fixed window
  otherwise (single instance / local dev).
- Backup archives are size- and content-bounded (see `MAX_BACKUP_*`); restore enforces
  manifest format, safe entry names, no symlinks/traversal, entry caps and checksums.
- Never commit `.env`. It is gitignored.

---

## Database Migrations

```bash
cd backend
alembic upgrade head      # apply
alembic downgrade -1      # roll back one
alembic revision -m "desc"  # create new
```

The initial migration `0001_initial_schema` creates `users`, `calendar_items`, `attachments`, and `reminders`.

---

## Running Services

| Service | Command | Purpose |
|---------|---------|---------|
| API | `uvicorn app.main:app` | REST, auth, file streaming, webhook |
| Bot | `python -m app.bot.polling` | Telegram commands & inline keyboards |
| Worker | `python worker.py` | Persistent reminder delivery |

In production, the bot can run in **webhook mode** instead of polling: set `TELEGRAM_WEBHOOK_URL` and `TELEGRAM_WEBHOOK_SECRET`, then configure Telegram's webhook to point at `/api/v1/bot/webhook`.

---

## Testing

```bash
cd backend
pytest -q
ruff check app tests
```

Tests use in-memory SQLite and cover: security primitives, auth flow, item CRUD & ownership, NLP parsing, date-detail grouping & timezones, file upload/validation/download, bot service logic, reminder delivery/retry/recovery, and Google OAuth helpers.

Frontend:

```bash
cd frontend
npm run typecheck
npm run build
```

---

## Telegram Bot Setup

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token into `TELEGRAM_BOT_TOKEN`.
2. Set the bot commands (done automatically at polling startup):

   ```
   /start /help /today /date /new /items /settings
   ```

3. Set the Mini App URL with `/setmenubutton` or via BotFather's `/mybots → Bot Settings → Menu Button`.
4. Optional: in webhook mode, set the webhook:

   ```bash
   curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook" \
        -d "url=https://yourdomain/api/v1/bot/webhook" \
        -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>"
   ```

---

## Google Calendar Setup

1. Create a project in [Google Cloud Console](https://console.cloud.google.com/), enable the **Google Calendar API**.
2. Create OAuth 2.0 credentials (Web application) and set the authorized redirect URI to:
   ```
   https://yourdomain/api/v1/integrations/google/callback
   ```
3. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`.
4. Users connect from **Settings → Google Calendar → Connect**. Tokens are Fernet-encrypted at rest.
5. **Sync now** pushes pending local items to Google and reports how many Google events were seen.

---

## Telegram Mini App Setup (opens inside the bot)

The Mini App is opened **from within Telegram chat** — there is no separate website for the user to visit. The bot provides three entry points:

- A persistent **Menu Button** ("Open ChronoMate") at the bottom of the chat — configured automatically when the bot starts
- A **🚀 Open App** button in the main menu inline keyboard
- The **`/app`** command

All three appear only when `TELEGRAM_MINI_APP_URL` is a public **HTTPS** URL.

1. Build the frontend: `cd frontend && npm run build`.
2. Host `frontend/dist/` on a public HTTPS URL (Netlify/Vercel/Cloudflare Pages, or the included Dockerfile + nginx behind a TLS proxy). For quick testing: `npx serve dist` + `ngrok http 3000`.
3. Set in `.env`:
   ```env
   TELEGRAM_MINI_APP_URL=https://your-miniapp-url.com
   ```
4. If the frontend is hosted on a different domain than the API, rebuild it with your public backend URL and allow that origin in CORS:
   ```env
   # frontend build-time
   VITE_API_URL=https://your-api-url.com
   # backend .env
   CORS_ORIGINS=https://your-miniapp-url.com,https://web.telegram.org
   ```
5. Restart the bot — it registers commands and sets the Menu Button automatically (no BotFather `/setmenubutton` needed).
6. The app authenticates by posting `window.Telegram.WebApp.initData` to `/api/v1/auth/telegram`; the server verifies the HMAC signature and issues a JWT.

---

## Security Notes

- Mini App `initData` is verified server-side with HMAC-SHA256 and freshness checks.
- Every item/attachment query enforces `user_id` ownership.
- OAuth tokens are encrypted with Fernet; the key never leaves the server.
- File access uses short-lived HMAC-signed tokens scoped to one attachment and user.
- Folders are user-owned and ownership-scoped; per-user storage quotas are enforced before upload.
- Uploads are validated by size, extension allow-list, and magic bytes.
- Storage keys are opaque (`<user_id>/<uuid>.bin`); path traversal is rejected.
- File responses set `Content-Disposition`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`.
- No secrets in source; no private file contents or sensitive event details logged.

---

## Production Deployment

ChronoMate deploys to **Render** (API + Telegram webhook, background reminder worker, PostgreSQL, Key Value) and **Vercel** (React Mini App), with **Cloudflare** optionally providing custom domains.

> **Rule:** One update mode per bot token — **webhook** in production (`TELEGRAM_WEBHOOK_URL` set on `chronomate-api`), **polling** only in local development (`TELEGRAM_WEBHOOK_URL` unset).

| Guide | Purpose |
|-------|---------|
| [`docs/deployment/setup-vercel-and-render.md`](docs/deployment/setup-vercel-and-render.md) | **Start here:** end-to-end guide to add and connect Vercel + Render |
| [`docs/deployment/render.md`](docs/deployment/render.md) | Render Blueprint deploy, verification, backups, rollback, troubleshooting |
| [`docs/deployment/vercel.md`](docs/deployment/vercel.md) | Vercel Mini App setup and build-time `VITE_API_URL` |
| [`docs/deployment/cloudflare.md`](docs/deployment/cloudflare.md) | Optional custom domains, Full (strict) TLS, `TRUSTED_PROXY_HOPS=2` |
| [`docs/deployment/environment-variables.md`](docs/deployment/environment-variables.md) | Full reference of backend `Settings` and frontend env vars |
| [`docs/deployment/architecture-decision.md`](docs/deployment/architecture-decision.md) | Architecture rationale, trade-offs, and rejected alternatives |
| [`docs/deployment/DEPLOYMENT_HANDOFF.md`](docs/deployment/DEPLOYMENT_HANDOFF.md) | Current deployment status and handoff checklist |
| [`docs/audit/REPOSITORY_AUDIT.md`](docs/audit/REPOSITORY_AUDIT.md) | Code/security audit, fixed bugs, remaining risks, check results |
| [`docs/audit/RELATIONSHIP_TO_ENGLISH_BOT.md`](docs/audit/RELATIONSHIP_TO_ENGLISH_BOT.md) | Separation from `English_bot` |

Quick path to add Vercel and Render (full walkthrough in [`docs/deployment/setup-vercel-and-render.md`](docs/deployment/setup-vercel-and-render.md)):

1. Create a dedicated `@BotFather` token and generate `TELEGRAM_WEBHOOK_SECRET` + `OAUTH_ENCRYPTION_KEY`.
2. Deploy [`frontend/`](frontend) on **Vercel** (`Root Directory: frontend`, `Preset: Vite`, `VITE_API_URL=https://chronomate-api.onrender.com`, [`frontend/vercel.json`](frontend/vercel.json)) and copy the `https://...` Mini App URL.
3. Deploy the backend on **Render** via **New -> Blueprint** using [`render.yaml`](render.yaml), filling in the `sync: false` secrets plus your Vercel URL in `TELEGRAM_MINI_APP_URL` and `CORS_ORIGINS`.
4. If Render assigns a different hostname, update `PUBLIC_BASE_URL` / `TELEGRAM_WEBHOOK_URL` / `GOOGLE_REDIRECT_URI` on Render and `VITE_API_URL` on Vercel, then redeploy both.
5. Verify `/api/v1/health`, `/api/v1/health/ready`, Telegram `getWebhookInfo`, `/start`, Mini App sign-in, reminders, and attachment persistence.

General production checklist:

1. Use HTTPS everywhere (TLS termination at a reverse proxy).
2. Set `APP_ENV=production` (disables `/docs` and `/redoc`).
3. Generate strong secrets and set them in `.env`.
4. Use managed PostgreSQL and Redis if available.
5. Put private storage on a restricted volume (`chmod 700`).
6. Run as non-root in containers; keep the uploads volume outside the web root.
7. Configure a retention job to purge soft-deleted attachments after a chosen period.
8. Monitor worker logs and set up alerting for reminder failures.
9. Run `alembic upgrade head` as a release step before starting API/bot/worker.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `/health` fails | Check Postgres is healthy and `DATABASE_URL` is correct. |
| Bot doesn't respond | Confirm token, check `python -m app.bot.polling` logs. |
| Mini App shows auth error | Ensure it's opened from Telegram (initData present) and bot token matches backend. |
| Reminders not delivered | Worker must be running; verify `TELEGRAM_BOT_TOKEN`. |
| File download 401 | Signed token expired (300s default) — reopen the item. |
| Google connect fails | Verify redirect URI matches exactly in Google Console. |

---

## License

MIT — see [`LICENSE`](LICENSE).
