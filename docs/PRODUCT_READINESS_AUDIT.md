# ChronoMate — Product Readiness Audit

Date: 2026-12-05
Branch: `chore/production-readiness`
Baseline commit: `759c492` (checkpoint on top of `5aaf5c1`)

This audit reflects verified code and executed checks, not documentation claims.

## 1. Stack (verified)

| Layer | Reality |
|---|---|
| Runtime | Python 3.12.10 (backend venv), Node 26.13.0 / npm 11.20.0 |
| API | FastAPI + Uvicorn, Pydantic v2 settings, async SQLAlchemy 2.0 |
| Bot | aiogram 3.15+, polling and webhook modes, FSM (Redis optional) |
| DB | PostgreSQL 16 via Docker, Alembic (19 migrations) |
| Cache | Redis 7 container (optional; in-memory FSM fallback) |
| Frontend | React 18 + TypeScript 5.6 + Vite 5, no external UI/icon libs |
| Tests | pytest + pytest-asyncio + httpx ASGITransport, SQLite in-memory |
| Lint | Ruff (`E,F,I,UP,B`, line length 100) |

## 2. Baseline checks (executed)

| Check | Command | Result |
|---|---|---|
| Backend tests | `.\.venv\Scripts\python.exe -m pytest -q` | **140 passed**, 1 warning, 16.97 s |
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check app tests` | clean |
| Ruff lint (scripts) | `... ruff check app tests scripts` | **18 errors**, all in `scripts/make_assets.py` |
| Ruff format check | `... ruff format --check app tests scripts` | **44 files would be reformatted**, 131 formatted |
| Alembic heads | `... -m alembic heads` | single head `0019_folders_and_storage_quota` |
| Migrations on empty DB | upgrade head → downgrade base → upgrade head (throwaway DB) | **passed** all three |
| Frontend typecheck | `npm run typecheck` | passed |
| Frontend build | `npm run build` | passed (312.46 kB JS / 24.85 kB CSS, 1.43 s) |
| Docker | `docker compose ps` | postgres + redis healthy |

Repo hygiene: `.env` is present but ignored and untracked; no `.venv`, `node_modules`,
caches, `dist`, uploads or secrets are tracked. No CI workflow exists.

## 3. Feature status

| Area | Status | Evidence / gap |
|---|---|---|
| Bot `/start`, hubs, callbacks | Verified (tests + synthetic update) | Live Telegram run still manual |
| Smart Capture + confirmation | Verified | `tests/test_bot_capture.py`, `test_capture_service.py` |
| Items CRUD, NLP, dates | Verified | `test_items_and_dates.py`, `test_nlp_parser.py` |
| Recurrence | Verified | `test_recurrence.py` |
| Reminders | Partial | Tests pass; worker concurrency + item-state gaps found (P0) |
| Focus sessions | Verified | `test_focus.py` |
| Habits / routines | Verified | `test_habits.py` |
| Insights / reviews | Verified | `test_insights.py`, `test_reviews.py` |
| Files, folders, quota | Verified | `test_attachments.py`, `test_folders_and_quota.py` |
| Notes / search | Verified | `test_notes.py`, `test_search.py` |
| Backup / restore | Partial | Works in tests; archive limits missing (P0) |
| Google Calendar | Implemented-untested (real account) | Mocked tests only; credentials absent |
| Settings / timezone / prefs | Verified | `test_preferences.py`, `test_onboarding.py` |
| Mini App pages | Implemented-untested (runtime) | Typecheck + build pass; browser/Telegram run manual |
| Auth (initData/JWT) | Verified | `test_security.py`, `test_health_and_auth.py` |
| Shared workspaces | Verified | `test_workspace.py`, `test_collaboration.py` |
| Ops / deployment | Partial | Root containers, no CI, no readiness probe |

## 4. Findings

> Status update (Phase 1): findings 1–7, 8, 9, 10, 11 were fixed during the
> `chore/production-readiness` hardening cycle; their fix plan items 1–5 landed.
> Finding 12 is deferred (cosmetic, P3). The remaining findings below are open.

### P0 — security / data integrity / core flow

1. **No production configuration validation.** `Settings` accepts default JWT/file
   secrets, default DB password, HTTP public URLs, arbitrary JWT algorithms and an
   invalid Fernet key. `DEBUG` is unused. Production can boot in an unsafe state.
   **FIXED** — `Settings.validate_runtime()` wired into API/bot/worker; regression tests
   in `tests/test_config_validation.py`. (Phase 1)
2. **No rate limiting.** `/api/v1/auth/telegram` can be brute-forced/abused; no
   per-IP or per-user throttling anywhere.
   **FIXED** — Redis-backed (in-memory fallback) rate limiting + auth throttling via
   `app/api/middleware.py`; tests in `tests/test_api_protection.py`. (Phase 1)
3. **Backup archive is trusted.** Restore/preview read the whole ZIP into memory and
   extract every `attachments/*` entry with only per-file and path checks. No cap on
   entry count, total uncompressed size or compression ratio → zip-bomb DoS.
   Backups larger than `MAX_FILE_SIZE_MB` (20 MB) cannot be restored at all.
   **FIXED** — archive caps (size/entries/uncompressed/compression ratio), safe entry
   names, symlink/duplicate/dir/encrypted rejection, attachment checksum verification
   and backup-sized restore reads. (Phase 1)
4. **Reminder worker startup recovery is unsafe for multiple workers.** Every worker
   resets *all* `processing` reminders to `pending` on startup, including another
   worker's in-flight claim → duplicate deliveries. There is no processing lease
   timestamp. At-least-once is documented, but the duplicate window is avoidable.
   **FIXED** — processing lease column (`0020_reminder_processing_lease`) + lease-based
   stale-claim recovery; claim committed before delivery; lifecycle/supersession skips.
   (Phase 1)
5. **Worker ignores item lifecycle.** Reminders are delivered even when the item is
   deleted, completed or cancelled; rescheduled items can send stale times.
   **FIXED** — worker now skips completed/cancelled items and reminders superseded by
   a newer pending schedule. (Phase 1)
6. **Unbounded request bodies.** No global body-size limit; JSON endpoints can be fed
   arbitrarily large payloads (uploads are bounded separately).
   **FIXED** — global body cap with streaming enforcement; backup restore exempted to
   its own cap. (Phase 1)
7. **No security headers / request correlation.** API responses lack
   `X-Content-Type-Options`, frame/referrer policies, HSTS; logs have no request ID.
   **FIXED** — `app/api/middleware.py` adds request IDs, security headers and request
   logging; error envelope adds `code` + `request_id`. (Phase 1)

### P1 — reliability / major UX / deployment

8. Webhook secret comparison is not constant-time and the endpoint can run without a
   secret if misconfigured.
   **FIXED** — `hmac.compare_digest` + fail-closed when unconfigured in production
   (Phase 1).
9. Docker backend image runs as **root**; Postgres is published on `0.0.0.0:5433`.
   **FIXED** — non-root runtime user, image healthcheck, compose binds Postgres to
   `127.0.0.1:5433`, adds backend healthcheck, `.dockerignore` added (Phase 1).
10. No CI pipeline; lint/format/tests/build/migrations are manual.
    **FIXED** — `.github/workflows/ci.yml` added (backend lint/tests/migrations on
    Postgres service, frontend typecheck/build). (Phase 1)
11. Worker treats Telegram `429 retry_after` as a generic failure; backoff ignores
    the server-provided delay.
    **FIXED** — `TelegramRetryAfter` handled with server-provided retry delay (Phase 1).

### P2 — performance / polish

12. List endpoints (items, attachments, notes, notifications) are unpaginated.
    N+1 on attachment access is already mitigated (`selectinload`); adding
    pagination is a remaining enhancement.
13. ~~No readiness probe for migrations/storage; no worker heartbeat/metrics.~~
    Readiness probe `/api/v1/health/ready` added (Phase 5 slice). Worker
    heartbeat/metrics remain a remaining enhancement.
14. Frontend has no automated test runner.
15. No measured query profiling; date-detail and insight paths use `selectinload`;
    no N+1 detected in list/date-detail paths.

### P3 — nice-to-have

16. Mass `ruff format` of 44 files (large cosmetic diff).
17. Optional malware-scanning hook for uploads.

## 5. Fix plan (this cycle)

1. ~~Production config validation + tests (P0-1).~~ DONE — `validate_runtime()` wired
   into API/bot/worker; 26 regression tests.
2. ~~Request middleware: request IDs, security headers, body cap, rate limiting with
   Redis + in-memory fallback + tests (P0-2, P0-6, P0-7).~~ DONE — `app/api/middleware.py`;
   16 tests in `tests/test_api_protection.py`.
3. ~~Backup archive caps and dedicated backup size limit + zip-bomb tests (P0-3).~~ DONE
   — 9 new archive-integrity tests in `tests/test_backup.py`.
4. ~~Worker: processing lease recovery, item lifecycle checks, 429 handling + tests
   (P0-4, P0-5, P1-11).~~ DONE — migration `0020`, 11 worker tests
   (`tests/test_reminder_worker.py`).
5. ~~Docker hardening, compose bind addresses, healthcheck, CI workflow (P1-9, P1-10).~~
   DONE — backend Dockerfile non-root + healthcheck, `.dockerignore`, compose
   `127.0.0.1:5433`, `.github/workflows/ci.yml`.
6. ~~Docs: decisions, progress, env reference, deployment/rollback (P1-13).~~ PARTIAL —
   env reference + decisions + progress updated; full deployment/rollback runbook in
   Phase 6.

Phase 2 (started): reminder delivery HTML escaping + Telegram 4096-char message cap
regression-tested.

Everything else is recorded as outstanding in the final report with a clear reason.
