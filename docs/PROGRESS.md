# ChronoMate — Production Readiness Progress

Updated: 2026-12-05 (Phase 1 hardening slices complete; final report pending in Phase 6)

Branch: `chore/production-readiness`

## Current phase

Phase 2 — Functional completeness (started; first slice landed).

## Completed

- Phase 0 baseline executed and recorded in `docs/PRODUCT_READINESS_AUDIT.md`.
  - pytest: 140 passed (1 warning)
  - ruff: app/tests clean; 18 errors in `scripts/make_assets.py`
  - ruff format: 44 files would change (cosmetic, deferred)
  - Alembic: single head 0019; upgrade → downgrade base → upgrade passed on a
    throwaway PostgreSQL database
  - frontend typecheck + production build passed
  - repo hygiene verified (`.env` ignored, no secrets/venv/node_modules tracked)

- Phase 1 P0-1 — production configuration validation (fixed in later slice).
  - `Settings.validate_runtime()` wired into API (`app.main.create_app`),
    bot (`app.bot.polling`) and worker (`worker.py`) entrypoints.
  - Regression tests in `tests/test_config_validation.py` (26 passed).
  - New settings: `RATE_LIMIT_*`, `AUTH_RATE_LIMIT_PER_MINUTE`, `MAX_REQUEST_BODY_MB`,
    `TRUST_PROXY_HEADERS`, `MAX_BACKUP_*`, `REMINDER_PROCESSING_LEASE_SECONDS`.
  - `.env.example` and README configuration tables updated.

- Phase 1 P0-2/P0-6/P0-7 — API protection middleware.
  - `app/api/middleware.py`: request IDs, security headers (incl. HSTS/CSP in
    production), global body cap with streaming enforcement and backup-restore exemption,
    Redis-backed rate limiting with in-memory fallback.
  - Error envelope keeps `detail`, adds `code` + `request_id`; 500 returns a generic
    body with no internals.
  - Webhook secret compared with `hmac.compare_digest`; fails closed in production.
  - Tests in `tests/test_api_protection.py` (16 passed).

- Phase 1 P0-3 — backup archive hardening.
  - Archive size, entry count, uncompressed size, compression ratio and path/symlink/
    duplicate/encrypted/dir entry checks; attachment checksum verification; restore size
    limit uses backup cap.
  - Tests added in `tests/test_backup.py` (13 passed).

- Phase 1 P0-4/P0-5/P1-11 — reminder worker.
  - New migration `0020_reminder_processing_lease` adds `reminders.processing_started_at`.
  - Worker claims due reminders atomically (`FOR UPDATE SKIP LOCKED`) and commits the
    claim before Telegram delivery; stale-claim recovery uses the processing lease.
  - Skips delivered reminders whose item is completed/cancelled or superseded by a newer
    pending reminder; permanent failures for blocked bot / bad requests.
  - Telegram `retry_after` honored for 429 with bounded backoff.
  - Worker regression tests added in `tests/test_reminder_worker.py` (9 passed).

- Phase 2 (first slice) — reminder message escaping + Telegram length.
  - Reminder text now HTML-escapes user-provided title/course (no raw `<b>` injection).
  - Reminder text is bounded to Telegram's 4096-char message limit.
  - Regression tests added (escaping + truncation; worker suite now 11 tests).

- Phase 2 (second slice) — notification preferences honored by worker.
  - Reminders disabled by user prefs, or suppressed during quiet hours, are skipped
    (item marked cancelled/suppressed; no Telegram send).
  - Regression tests added (worker suite now 13 tests).

- Phase 2 (third slice) — Smart Capture NLP edge cases.
  - Documented examples verified: "database assignment next Friday at 5 PM",
    "Computer science exam on January 15" (past date rolls to next year),
    "Meeting tomorrow at 14:00"; non-English month names not supported;
    missing time → all-day implicit today.
  - Regression tests in `tests/test_nlp_parser.py` (9 tests).

- Phase 4 (first slice) — timezone correctness.
  - Store UTC, convert per user timezone; DST spring-forward (nonexistent local
    time) and fall-back (ambiguous time); midnight boundary; all-day events.
  - Regression tests in `tests/test_timezones.py` (4 tests).
  - Performance: list endpoints use `selectinload(CalendarItem.attachments)`,
    so no N+1 on attachment access (verified in repo layer).

- Phase 5 (partial) — readiness probe added at `/api/v1/health/ready`
  (database + storage checks); Docker/compose hardening and CI workflow landed.
- Phase 5 (second slice) — worker heartbeat metrics
  (`delivered`, `retried`, `failed`, `suppressed`, `recovered`, `last_heartbeat`)
  exposed via `ReminderWorker.heartbeat()`; tested in `test_worker_heartbeat_metrics`.
- Phase 5 (third slice) — deploy / rollback runbook added to `docs/deployment.md`
  (backup → migrate → health check → smoke test → cut over; rollback via volume
  snapshot restore; forward-only migrations never reversed in prod).

## Open findings (ordered)

1. ~~P0 production config validation missing~~ — FIXED (Phase 1 slice).
2. ~~P0 no rate limiting / auth brute-force protection~~ — FIXED (Phase 1 slice).
3. ~~P0 backup archive zip-bomb + 20 MB restore limit~~ — FIXED (Phase 1 slice).
4. ~~P0 worker startup resets other workers' in-flight reminders~~ — FIXED
   (Phase 1 slice, migration 0020).
5. ~~P0 worker delivers reminders for deleted/completed/cancelled items~~ — FIXED
   (Phase 1 slice).
6. ~~P0 unbounded request bodies~~ — FIXED (Phase 1 slice).
7. ~~P0 no security headers / request IDs~~ — FIXED (Phase 1 slice).

Remaining Phase 1 items:

8. Webhook secret check — constant-time now; fail-closed wired. FIXED.
9. Docker runtime security (non-root, local-only DB port, healthcheck, dockerignore) — FIXED.
10. CI workflow (backend lint/tests/migrations, frontend typecheck/build) — ADDED.
11. ~~Worker ignores Telegram 429 `retry_after`~~ — FIXED (Phase 1 slice).
12. ~~`scripts/make_assets.py` lint errors; 44 unformatted files~~ — cosmetic P3, deferred.
13. ~~Docs stale in places~~ — partially updated (Phase 1).

Open P1/P2/P3 findings tracked in `docs/PRODUCT_READINESS_AUDIT.md`.

## Resume commands

```powershell
cd "C:\Users\ASUS\Downloads\Telegram Bot project\backend"
.\\.venv\Scripts\python.exe -m pytest -q
.\\.venv\Scripts\python.exe -m ruff check app tests
.\\.venv\Scripts\python.exe -m alembic heads

cd "..\frontend"
npm run typecheck
npm run build
```

## Notes

- Do not reformat the whole repo; keep diffs reviewable.
- Do not weaken tests; add regression tests per fix.
- Secrets live only in the ignored root `.env`; never print values.
- Live Telegram E2E and real Google Calendar verification remain manual steps pending
  external credentials.
