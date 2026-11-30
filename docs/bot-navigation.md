# Telegram bot navigation

ChronoMate's Telegram bot is chat-first. The branded `/start` message explains
the five categories and presents a callback keyboard that works without the
Mini App. If `TELEGRAM_MINI_APP_URL` is a public HTTPS URL, an additional
**Open ChronoMate** button opens the WebApp inside Telegram; it never replaces
the chat-only actions.

The `/start` welcome is a branded photo card (caption + the same keyboard) when
a custom welcome illustration is available: `TELEGRAM_WELCOME_IMAGE` may point
at any image, otherwise the bundled `app/assets/welcome.png` is used, and if
neither is readable the bot falls back to a text-only welcome card.

## Main menu

| Button | Callback | Destination |
| --- | --- | --- |
| 📅 Plan | `hub:plan` | Schedule, capture, deadlines, courses, files |
| 🎯 Focus | `hub:focus` | Sessions, habits, statistics |
| 📈 Achieve | `hub:achieve` | Daily overview, review, progress, completed work |
| 📚 Library | `hub:library` | Files, folders, notes, search |
| ⚙️ Settings & Help | `hub:settings` | Profile, timezone, notifications, personalization, Google Calendar, help, support |

`/menu` reopens the same home card. `/app` explains how to configure the WebApp
when no HTTPS URL is available, and still returns a working chat menu.

## Category actions

Every category card uses `category_card_text()` and `category_keyboard()` from
`app/bot/formatting.py` and `app/bot/keyboards.py`. All actions are backed by an
existing `BotService` method, an existing callback, or an existing FSM state:

- **Plan Center** — today (`date:today`), add event/task/assignment (Smart
  Capture `capture_edit` FSM with a preselected type), manage deadlines, list
  courses, recurring events, files & folders.
- **Focus Center** — start a focus session (`focus:start|none`), active session
  (`hub:focus:status`), focus history (`hub:insights`), habits (`hub:habits`),
  focus settings (`hub:focus:settings`).
- **Achievement Center** — productivity overview (`hub:insights`),
  completed tasks (`hub:completed`), milestones (`hub:projects`),
  weekly review (`hub:review`).
- **Your Library** — my files (`menu:files`), folders (`hub:folders`), notes
  (`hub:notes`), upload file (`hub:upload`), search (`hub:search` FSM →
  `BotService.search`), recent documents (`hub:recent`).
- **Settings & Support** — profile (`hub:profile`), timezone
  (`settings:tz`), notifications (`hub:notifications`), personalization
  (`hub:personalization`), Google Calendar (`settings:gcal`), backup
  (`hub:backup`), help and support.

Hub callbacks carry no user identifiers. Each callback checks
`callback.from_user`, resolves the user through `BotService`, and uses
ownership-scoped service methods. Message edits use the `_safe_edit` pattern so
stale or repeated button presses do not fail the handler.

## Not exposed in the bot yet

Some workspace features exist only in the API/Mini App and are deliberately not
shown as bot buttons with fake actions: standalone routines and collaboration
workspaces. Item-level reminders remain available from each event card, and
focus settings remain editable from the Focus Center card.
