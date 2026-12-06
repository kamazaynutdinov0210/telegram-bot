# ChronoMate — Bot Chat Fix Progress

Branch: `fix/bot-chat`
Started: 2026-12-06

## Baseline (before changes)

- Backend suite: **214 passed**, 1 warning, 32.04s
- `ruff check app tests`: clean
- `.env` exists at project root (gitignored, contains TELEGRAM_BOT_TOKEN — recommend rotation, never print value)

## Confirmed root causes (before fixing) → A FIXED

| # | Root cause | Evidence | Status |
|---|-----------|----------|--------|
| A | Catch-all callback guard (`callback_guard.py`) imported **before** all feature routers in `handlers/__init__.py`, and calls `dp.include_router()` at import time. Its `@router.callback_query()` (no filter) is registered FIRST and shadows every handler registered after it. Confirmed at runtime: pressing `item:view|...` returns "❗ Unknown action" from guard instead of the item card handler. | `handlers/__init__.py` imports `callback_guard` 3rd; `callback_guard.py:62` calls `dp.include_router(router)`; every feature module imports after it and calls `dp.include_router` too. Runtime harness test shows guard answer. | **FIXED** — routers now registered via `register_routers(dp)` with guard last; `test_item_view_reaches_feature_handler_not_guard` passes |
| E1 | `callbacks.py`: `F.data == CB_ITEM_BACK_DATE or F.data.startswith(...)` — Python `or` on magic filters short-circuits; only `F.data == CB_ITEM_BACK_DATE` is used. | `callbacks.py` source | In progress |

## In progress

- Fix E1: `F.data == CB_ITEM_BACK_DATE or F.data.startswith(...)` short-circuit in `callbacks.py`
- Other: B–F hypotheses (state filters, generic capture, `/new` ordering, etc.)
- Full feature sweep + final report

## Resume commands

```powershell
cd "C:\Users\ASUS\Downloads\Telegram Bot project\backend"
\.\\.venv\Scripts\python.exe -m pytest tests/bot/ -q
\.\\.venv\Scripts\python.exe -m ruff check app tests
```
