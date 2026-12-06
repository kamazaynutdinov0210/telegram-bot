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
| A | Catch-all callback guard (`callback_guard.py`) imported **before** all feature routers in `handlers/__init__.py`, and calls `dp.include_router()` at import time. Its `@router.callback_query()` (no filter) is registered FIRST and shadows every handler registered after it. | `handlers/__init__.py` imports `callback_guard` 3rd; `callback_guard.py:62` calls `dp.include_router(router)`; every feature module imports after it and calls `dp.include_router` too. |
| E1 | `callbacks.py`: `F.data == CB_ITEM_BACK_DATE or F.data.startswith(...)` — Python `or` on magic filters short-circuits; only `F.data == CB_ITEM_BACK_DATE` is used. | `callbacks.py` line with `F.data == CB_ITEM_BACK_DATE or ...` |

## Open hypotheses (to confirm/disprove)

- B: `F.state == "..."` filters never match (Message has no `state` attribute)
- C: Handler ordering — generic capture steals text from state flows
- D: `/new` creates item before confirmation
- Other: `F.text == "/cmd"` breaks with args/@botname; unescaped HTML; `callback.message.edit_text` raises on photos; `forward_from*` deprecated; no global error handler

## Plan

1. Build `tests/bot/harness.py` — real Dispatcher harness feeding `Update` objects through `dp.feed_update`
2. Dead-callback scan: enumerate every `callback_data=` literal vs handled callbacks
3. Fix root causes A–F with failing tests first
4. Add confirmation feedback and history
5. Full feature sweep + final report

## Resume commands

```powershell
cd "C:\Users\ASUS\Downloads\Telegram Bot project\backend"
\.\\.venv\Scripts\python.exe -m pytest tests/bot/ -q
\.\\.venv\Scripts\python.exe -m ruff check app tests
```
