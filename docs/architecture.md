# ChronoMate Architecture & Development Roadmap

## 1. System Architecture

ChronoMate is a modular, security-first personal calendar and academic organizer built around a shared Python domain layer serving both the Telegram Bot and the Telegram Mini App (React + TypeScript).

```mermaid
flowchart TB
    User["User (Telegram App / Mini App)"]
    TG["Telegram Bot API"]
    MiniApp["Telegram Mini App (React + TypeScript)"]
    API["FastAPI Backend (REST + Auth + File Streaming)"]
    Bot["Telegram Bot Service (aiogram 3)"]
    Worker["Persistent Reminder Worker"]
    NLP["Natural Language Parser"]
    Services["Domain Services & Repositories"]
    DB[("PostgreSQL + Alembic")]
    Storage[("Private File Storage (UUID Keys)")]
    GCal["Google Calendar API (OAuth 2.0)"]
    Redis[("Redis / FSM + Rate Limits")]

    User <--> TG
    User <--> MiniApp
    TG <--> Bot
    MiniApp <-- "HTTPS + initData / JWT" --> API
    Bot --> Services
    Bot --> Redis
    API --> Services
    Bot --> NLP
    API --> NLP
    Services <--> DB
    Services <--> Storage
    Services <--> GCal
    Worker <--> DB
    Worker --> TG
    Worker --> Redis
```

## 2. Date-Based Event & File Data Flow

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Telegram Bot / Mini App
    participant API as FastAPI / Services
    participant DB as PostgreSQL
    participant FS as Private Storage

    U->>UI: Open Date (e.g., 2026-12-01, Asia/Singapore)
    UI->>API: GET /api/v1/dates/2026-12-01
    API->>DB: Query items overlapping date in user's TZ + non-deleted attachments
    DB-->>API: Items grouped with individual Attachment lists
    API->>API: Sign short-lived preview/download tokens (per user_id + attachment_id)
    API-->>UI: DateDetailResponse (date, tz, items[], attachments_by_item)
    U->>UI: Click Attachment Preview/Download
    UI->>API: GET /api/v1/attachments/{id}/download?token=...
    API->>API: Verify token + ownership
    API->>FS: Stream file by opaque storage_key
    FS-->>U: File bytes (Content-Disposition + nosniff)
```

## 3. Development Milestones & Status

| # | Milestone | Status | Key Deliverables |
|---|-----------|--------|------------------|
| 1 | Foundation, DB Schema, Security & Core API | ✅ Complete | Settings, JWT, Telegram initData HMAC, Fernet OAuth encryption, signed file tokens, path-traversal protection, SQLAlchemy 2.0 models, Alembic `0001_initial_schema`, FastAPI app, Docker Compose |
| 2 | Calendar Items, NLP Creation & Date-Based Detail API | ✅ Complete | CRUD repositories/services, NLP date/time/type/priority parser, timezone-aware date detail with grouped attachments, ownership enforcement |
| 3 | Secure File Storage & Attachment Management | ✅ Complete | UUID-keyed private storage, magic-byte/size validation, upload/rename/soft-delete/purge, signed short-lived download/preview URLs, no storage path leakage |
| 4 | Telegram Bot & Interactive Event Cards | ✅ Complete | aiogram 3 bot, `/start`/`/today`/`/date`/`/new`/`/items`/`/settings`, NLP quick-add, document upload & forward-to-attach, inline event cards, edit/reschedule/complete/attach callbacks, polling + webhook modes |
| 5 | Persistent Reminder Worker & Google Calendar Sync | ✅ Complete | DB-backed reminder scheduler (`FOR UPDATE SKIP LOCKED`), exponential backoff, idempotency keys, crash recovery, OAuth 2.0 with Fernet-encrypted tokens, push/pull Google Calendar sync, signed OAuth state |
| 6 | Telegram Mini App (React + TypeScript) | ✅ Complete | Dashboard, Month/Week/Day views, Date Detail page with grouped attachments, Event Editor with NL quick-add, File Manager, Settings, Google Calendar integration, dark/light themes, typed API client |

All milestones complete. 32 backend tests passing; frontend typechecks and builds.

## 4. Optional AI / External Integration Boundary

All core features (capture, scheduling, deadlines, reminders, notes, storage) are
implemented without AI or third-party services. The optional extension point is
`app/services/` behind an explicit user-consent gate: any future adapter must
remain opt-in, must never receive private notes/attachments/calendar data without
consent, and must not become required for core operation. Google Calendar is the
only optional external integration currently implemented.

## 5. Security Controls (Implemented & Enforced)

- Telegram Mini App `initData` validated server-side via HMAC-SHA256 (`verify_telegram_init_data`)
- Ownership check on every item/attachment/repository query
- OAuth 2.0 tokens encrypted at rest with Fernet (`TokenCipher`)
- Short-lived HMAC-signed file access tokens (TTL configurable, default 300s)
- File size, extension, and magic-byte validation; per-item upload limit
- Opaque `storage_key` (`<user_id>/<uuid>.bin`), never exposed to clients
- `resolve_safe_storage_path` rejects path traversal and absolute paths
- `Content-Disposition`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store` on file responses
- No secrets in source code (`.env` gitignored, `.env.example` template)
- No private file contents or sensitive event info in logs
