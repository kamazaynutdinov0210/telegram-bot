# ChronoMate — Engineering Decisions

Format: context → decision → reason. Newest last.

## D-001 — Work on a dedicated branch with checkpoint commits

Context: the repo is on `main` with uncommitted welcome artwork.
Decision: create `chore/production-readiness`, commit the existing artwork as a
checkpoint, then one commit per phase.
Reason: keeps `main` stable and makes the hardening work reviewable and revertible.

## D-002 — Keep the existing architecture

Context: bot and API already share domain services and repositories.
Decision: no rewrite, no new frameworks. Fix inside `app/api`, `app/core`,
`app/services`, `app/worker`, keeping handlers thin.
Reason: the architecture is sound; the defects are boundary/validation issues.

## D-003 — Production validation is fail-fast and explicit

Context: default secrets silently work today.
Decision: `Settings.validate_runtime()` raises a readable error at startup when
`APP_ENV=production` and any security invariant fails. Development/test stay
permissive. Validation is invoked by API, bot and worker entrypoints.
Reason: prevents an insecure deployment without breaking local workflows.

## D-004 — Rate limiting uses Redis when present, memory otherwise

Context: Redis is optional and must stay optional.
Decision: a small fixed-window limiter with a Redis backend when reachable and an
in-memory backend for single-instance/dev. Limits are configurable; auth is stricter
than general API traffic. Failures to reach Redis fall back to memory with a warning.
Reason: satisfies multi-instance correctness when Redis exists, keeps zero-dependency
local runs working. Documented limitation: memory backend is per-process.

## D-005 — Error responses stay backward compatible

Context: the Mini App reads `body.detail`.
Decision: keep `detail` and add `code` + `request_id`; unhandled exceptions return a
generic 500 with the same shape. Never return stack traces.
Reason: hardening must not break the existing client contract.

## D-006 — Backup archives get hard limits

Context: restore reads arbitrary ZIPs into memory.
Decision: enforce max archive bytes (dedicated `MAX_BACKUP_SIZE_MB`, default 100),
max entries, max total uncompressed bytes and max compression ratio; reject absolute
paths, traversal, backslashes and symlink entries before reading content.
Reason: prevents zip bombs and memory exhaustion while keeping valid backups working.

## D-007 — Reminder delivery is at-least-once with a lease

Context: startup recovery resets every `processing` row.
Decision: add a processing lease timestamp and only recover rows older than
`REMINDER_PROCESSING_LEASE_SECONDS`; skip reminders whose item is deleted, completed
or cancelled; honor Telegram `retry_after` for 429.
Reason: removes cross-worker duplicate deliveries without pretending exactly-once.

## D-008 — Reminder worker commits the delivery claim before sending

Context: delivery ran inside a single transaction that committed after the Telegram call,
and recovery reset any `processing` row.
Decision: atomically claim due reminders (status + `processing_started_at`) and commit
before sending; retries use the processing lease; item lifecycle and supersession checks
gate delivery.
Reason: avoids holding row locks during Telegram I/O and gives stale-claim recovery a
meaningful lease window. Delivery stays at-least-once; duplicates are mitigated by
re-checking item lifecycle before sending.
