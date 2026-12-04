# ChronoMate — Production Readiness Progress

Updated: 2026-12-05
Branch: `chore/production-readiness`

## Current phase

Phase 1 — Security & reliability core.

## Completed

- Phase 0 baseline executed and recorded in `docs/PRODUCT_READINESS_AUDIT.md`.
  - pytest: 140 passed (1 warning)
  - ruff: app/tests clean; 18 errors in `scripts/make_assets.py`
  - ruff format: 44 files would change (cosmetic, deferred)
  - Alembic: single head 0019; upgrade → downgrade base → upgrade passed on a
    throwaway PostgreSQL database
  - frontend typecheck + production build passed
  - repo hygiene verified (`.env` ignored, no secrets/venv/node_modules tracked)

## In progress

- P0-1 production configuration validation.

## Open findings (ordered)

1. P0 production config validation missing
2. P0 no rate limiting / auth brute-force protection
3. P0 backup archive zip-bomb + 20 MB restore limit
4. P0 worker startup resets other workers' in-flight reminders
5. P0 worker delivers reminders for deleted/completed/cancelled items
6. P0 unbounded request bodies
7. P0 no security headers / request IDs
8. P1 webhook secret non-constant-time / optional
9. P1 root containers; Postgres published on all interfaces
10. P1 no CI
11. P1 worker ignores Telegram 429 `retry_after`
12. P1 `scripts/make_assets.py` lint errors; 44 unformatted files
13. P1 stale docs
14. P2 unpaginated lists
15. P2 no readiness/metrics
16. P2 no frontend tests
17. P2 no query profiling

## Resume commands

```powershell
cd "C:\Users\ASUS\Downloads\Telegram Bot project\backend"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m alembic heads

cd "..\frontend"
npm run typecheck
npm run build
```

## Notes

- Do not reformat the whole repo; keep diffs reviewable.
- Do not weaken tests; add regression tests per fix.
- Secrets live only in the ignored root `.env`; never print values.
