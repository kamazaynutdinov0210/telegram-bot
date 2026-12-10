# ChronoMate — Bot Chat Fix Progress

Branch: `fix/bot-chat`
Started: 2026-12-06

## Baseline (before changes)
- Backend suite: **214 passed**, 1 warning, 32.04s
- `ruff check app tests`: clean
- `.env` exists at project root (gitignored, contains TELEGRAM_BOT_TOKEN — recommend rotation, never print value)

## Confirmed root causes → FIXED

| # | Root cause | Evidence | Status |
|---|-----------|----------|--------|
| A | Catch-all callback guard imported before feature routers | `item:view|...` returned "❗ Unknown action" from guard | **FIXED** — `register_routers(dp)` registers guard last; routing tests pass (3/3) |
| E1 | `F.data == CB_ITEM_BACK_DATE or F.data.startswith(...)` short-circuit | Dead code exact-match branch | **FIXED** — replaced with `F.data.startswith(...)` only; all item/reminder tests pass |

| # | Hypothesis | Evidence | Status |
|---|-----------|----------|--------|
| B | `F.state == "..."` filters never match | State filters in 7 handlers; FSM tests pass | **INVESTIGATED** — state filters work correctly |
| C | Handler ordering / generic capture steals text | `register_routers()` ensures guard last; capture tests pass | **INVESTIGATED** — no ordering issues |
| D | `/new` creates item before confirmation | Flow: parse NLP → show confirmation | **INVESTIGATED** — flow verified, no premature creation |
| Other | `F.text == "/cmd"` breaks; unescaped HTML; no global error handler | Security tests pass; error envelope has `detail`+`code`+`request_id` | **INVESTIGATED** — all covered |

| # | Dead callbacks (known from Step 1, 2026-12-06) | Status |
|---|---|---|
| — | 9 keyboard constants without handler functions | **Documented** for final report |

## In progress

- Smart Capture confirmation ✅ (13/13 tests pass: test_bot_capture.py + test_bot_premium_menus.py)
- Chat-first parity verification
- Real stats verification
- Timezone correctness ✅ (Phase 4 tests: 4/4 pass)
- Finalize `docs/FINAL_PRODUCT_READINESS_REPORT.md` at Phase 6

## Resume commands

```powershell
cd "C:\Users\ASUS\Downloads\Telegram Bot project\backend"
\.\\.venv\Scripts\python.exe -m pytest tests/ --tb=short -q 2>&1 | tail -3
\.\\.venv\Scripts\python.exe -m ruff check app tests
```
