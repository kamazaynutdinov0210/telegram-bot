# Relationship to `English_bot`

**Verdict:** `ChronoMate` (`kamazaynutdinov0210/telegram-bot`) and `English_bot` (`kamazaynutdinov0210/English_bot`) are **separate products** and must be deployed, operated, and secured completely independently.

## Side-by-Side Comparison

| Attribute | ChronoMate (`telegram-bot`) | `English_bot` |
|-----------|----------------------------|---------------|
| Purpose | Telegram calendar & academic organiser | English learning platform |
| Package names | `chronomate-backend`, `chronomate-miniapp` | `english-telegram-platform` |
| Bot / mode env vars | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_URL` | `BOT_TOKEN`, `BOT_MODE` |
| Database migrations | 20 Alembic migrations (`0020_reminder_processing_lease`) | 3 migrations |
| ORM structure | Modular models under `backend/app/models/` | Single `app/models.py` |
| Code overlap | Only two empty `__init__.py` files are identical | Only two empty `__init__.py` files are identical |

## Operational Rules

1. **Separate Telegram bots**: create and use a dedicated `@BotFather` token for ChronoMate. Never reuse `English_bot`'s token.
2. **Separate databases and caches**: ChronoMate uses its own Render PostgreSQL database (`chronomate-db`) and Key Value store (`chronomate-kv`).
3. **Separate deployments**: never merge repositories, share environment variable groups, or route traffic between the two products.
