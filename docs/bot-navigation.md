# Telegram bot navigation

ChronoMate's Telegram bot is chat-first. The branded `/start` message explains
the five categories and presents a compact callback keyboard that works without
the Mini App. If `TELEGRAM_MINI_APP_URL` is a public HTTPS URL, an additional
**Open ChronoMate** button opens the WebApp inside Telegram; it never replaces
the chat-only actions.

## Main menu

| Button | Callback | Destination |
| --- | --- | --- |
| Plan | `hub:plan` | Schedule, capture, deadlines, courses, files |
| Focus | `hub:focus` | Sessions, habits, statistics |
| Achieve | `hub:achieve` | Daily overview, review, progress, completed work |
| Library | `hub:library` | Files and search |
| Settings & Help | `hub:settings` | Timezone, Google Calendar, backup, help |

`/menu` reopens the same home card. `/app` explains how to configure the WebApp
when no HTTPS URL is available, and still returns a working chat menu.

## Category actions

Every category card uses `category_card_text()` and `category_keyboard()` from
`app/bot/formatting.py` and `app/bot/keyboards.py`. All actions are backed by an
existing `BotService` method, an existing callback, or an existing FSM state:

- **Plan** — today (`date:today`), add task/event/assignment (Smart Capture
  `capture_edit` FSM with a preselected type), deadlines, courses, files.
- **Focus** — start a focus session (`focus:start|none`), habits, weekly
  statistics.
- **Achieve** — daily overview, weekly review, progress, completed tasks.
- **Library** — my files, search (`hub_search` FSM → `BotService.search`).
- **Settings & Help** — timezone, Google Calendar, private backup, help.

Hub callbacks carry no user identifiers. Each callback checks
`callback.from_user`, resolves the user through `BotService`, and uses
ownership-scoped service methods. Message edits use the `_safe_edit` pattern so
stale or repeated button presses do not fail the handler.

## Not exposed in the bot yet

Some workspace features exist only in the API/Mini App and are deliberately not
shown as bot buttons: projects, routines, folders, standalone notes,
personalization, and notification preferences. Item-level reminders remain
available from each event card.
