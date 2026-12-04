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

### P0 — security / data integrity / core flow

1. **No production configuration validation.** `Settings` accepts default JWT/file
   secrets, default DB password, HTTP public URLs, arbitrary JWT algorithms and an
   invalid Fernet key. `DEBUG` is unused. Production can boot in an unsafe state.
2. **No rate limiting.** `/api/v1/auth/telegram` can be brute-forced/abused; no
   per-IP or per-user throttling anywhere.
3. **Backup archive is trusted.** Restore/preview read the whole ZIP into memory and
   extract every `attachments/*` entry with only per-file and path checks. No cap on
   entry count, total uncompressed size or compression ratio → zip-bomb DoS.
   Backups larger than `MAX_FILE_SIZE_MB` (20 MB) cannot be restored at all.
4. **Reminder worker startup recovery is unsafe for multiple workers.** Every worker
   resets *all* `processing` reminders to `pending` on startup, including another
   worker's in-flight claim → duplicate deliveries. There is no processing lease
   timestamp. At-least-once is documented, but the duplicate window is avoidable.
5. **Worker ignores item lifecycle.** Reminders are delivered even when the item is
   deleted, completed or cancelled; rescheduled items can send stale times.
6. **Unbounded request bodies.** No global body-size limit; JSON endpoints can be fed
   arbitrarily large payloads (uploads are bounded separately).
7. **No security headers / request correlation.** API responses lack
   `X-Content-Type-Options`, frame/referrer policies, HSTS; logs have no request ID.

### P1 — reliability / major UX / deployment

8. Webhook secret comparison is not constant-time and the endpoint can run without a
   secret if misconfigured.
9. Docker backend image runs as **root**; Postgres is published on `0.0.0.0:5433`.
10. No CI pipeline; lint/format/tests/build/migrations are manual.
11. Worker treats Telegram `429 retry_after` as a generic failure; backoff ignores
    the server-provided delay.
12. `scripts/make_assets.py` fails lint (18 errors); 44 files are not format-clean.
13. Docs are stale in places (e.g. architecture claims 32 tests; actual 140).

### P2 — performance / polish

14. List endpoints (items, attachments, notes, notifications) are unpaginated.
15. No readiness probe for migrations/storage; no worker heartbeat/metrics.
16. Frontend has no automated test runner.
17. No measured query profiling; date-detail and insight paths may contain N+1s.

### P3 — nice-to-have

18. Mass `ruff format` of 44 files (large cosmetic diff).
19. Optional malware-scanning hook for uploads.

## 5. Fix plan (this cycle)

1. Production config validation + tests (P0-1).
2. Request middleware: request IDs, security headers, body cap, rate limiting with
   Redis + in-memory fallback + tests (P0-2, P0-6, P0-7).
3. Backup archive caps and dedicated backup size limit + zip-bomb tests (P0-3).
4. Worker: processing lease recovery, item lifecycle checks, 429 handling + tests
   (P0-4, P0-5, P1-11).
5. Docker hardening, compose bind addresses, healthcheck, CI workflow (P1-9, P1-10).
6. Docs: decisions, progress, env reference, deployment/rollback (P1-13).

Everything else is recorded as outstanding in the final report with a clear reason.
