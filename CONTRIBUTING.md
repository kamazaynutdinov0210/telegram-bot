# Contributing to ChronoMate

Thank you for contributing to ChronoMate.

## Development Commands

### Backend (`backend/`, Python 3.12 + `uv`)
```bash
cd backend
uv sync --frozen
uv run ruff check app tests
uv run pytest -q
```

### Frontend (`frontend/`, Node 20 + `npm`)
```bash
cd frontend
npm ci
npm run typecheck
npm run build
```

## Rules & Conventions

- **Tests:** Write or update tests for every behavior change and bug fix. Never weaken or delete tests to make CI pass.
- **Database migrations:**
  - Keep a single Alembic head (`uv run alembic heads`).
  - Migrations must be forward-only and tested cleanly (`uv run alembic upgrade head`).
- **Secrets:** Never commit `.env` files, tokens, passwords, private keys, or uploaded user files.
- **Bot update mode:** Use long polling (`python -m app.bot.polling`) in local development only when `TELEGRAM_WEBHOOK_URL` is unset; production uses webhook mode inside the API.
- **Formatting:** Follow `.editorconfig` and `ruff` configuration in `backend/pyproject.toml` (`line-length = 100`).
