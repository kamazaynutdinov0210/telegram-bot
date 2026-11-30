# Telegram bot navigation

ChronoMate's Telegram bot is chat-first AND visual. Telegram does not let a bot
recolor native keyboard buttons or paint custom "cards", but it does let us send
and edit **media** messages. `app/bot/ui.py` is the visual message system:

- `/start`, `/menu`, `/settings`, the main menu, **Back to Menu**, and every
  category hub send/edit a real **photo card** (image + caption + inline keyboard)
  instead of a plain text menu.
- Real assets are checked in under `app/assets/` (regenerate with
  `python -m scripts.make_assets`): `chronomate_welcome.png`,
  `chronomate_plan.png`, `chronomate_focus.png`, `chronomate_achieve.png`,
  `chronomate_library.png`, `chronomate_settings.png`.
- Category landing cards use `send_photo()` for a new card and
  **`edit_message_media`** to swap image + caption + keyboard in place when
  navigating (no message flooding). `_safe_edit` for data views edits
  `edit_message_text`, or **`edit_message_caption`** on a media message, clears a
  stale keyboard before sending a new message, and safely ignores Telegram
  "message is not modified"/deleted errors.
- Every callback is always `answer()`ed once; ownership is re-checked server-side.
- If `TELEGRAM_MINI_APP_URL` is a public HTTPS URL, **🚀 Open ChronoMate** opens
  the WebApp; it never replaces the chat-only actions. If no image asset exists
  or Telegram rejects media, a safe text card is the last-resort fallback.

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
  (`hub:focus:status`), focus history (`hub:focus:history`), habits (`hub:habits`),
  focus settings (`hub:focus:settings`).
- **Achievement Center** — productivity overview (`hub:insights`),
  completed tasks (`hub:completed`), milestones (`hub:projects`),
  weekly review (`hub:review`), progress statistics (`hub:progress`).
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
