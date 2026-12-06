# ChronoMate — Bot Chat Fix Progress

Branch: `fix/bot-chat`
Started: 2026-12-06

## Baseline (before changes)

- Backend suite: **214 passed**, 1 warning, 32.04s
- `ruff check app tests`: clean
- `.env` exists at project root (gitignored, contains TELEGRAM_BOT_TOKEN — recommend rotation, never print value)

## Confirmed root causes (before fixing)

| # | Root cause | Evidence |
|---|-----------|----------|
| A | Catch-all callback guard (`callback_guard.py`) imported **before** all feature routers in `handlers/__init__.py`, and calls `dp.include_router()` at import time. Its `@router.callback_query()` (no filter) is registered FIRST and shadows every handler registered after it. Confirmed at runtime: pressing `item:view|...` returns "❗ Unknown action" from guard instead of the item card handler. | `handlers/__init__.py` imports `callback_guard` 3rd; `callback_guard.py:62` calls `dp.include_router(router)`; every feature module imports after it and calls `dp.include_router` too. Runtime harness test shows guard answer. |
| E1 | `callbacks.py`: `F.data == CB_ITEM_BACK_DATE or F.data.startswith(...)` — Python `or` on magic filters short-circuits; only `F.data == CB_ITEM_BACK_DATE` is used. | `callbacks.py` source |

## In progress

- Fix A: explicit `register_routers(dp)` — feature routers first, catch-all guard last; remove per-module `dp.include_router` calls; call from `polling.py` and webhook startup.
