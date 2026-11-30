# ChronoMate User Guide

## Getting started
Open the Mini App from the bot's **Open ChronoMate** button or send `/app`. On first run a
short wizard sets timezone, planning mode, working hours, notifications and optional samples.

## Capturing information
Send any text, announcement, forwarded message or document to the bot. ChronoMate extracts a
draft (title, type, date, priority, course, link, source) and asks for clarification when the
date is ambiguous. Nothing is created until you press **Create**.

## Bot commands
`/start` `/help` `/menu` `/app` `/today` `/date` `/new` `/items` `/settings` `/deadlines`
`/focus` `/search` `/backup` `/courses` `/habits` `/review` `/insights` `/plan`

`/start` and `/menu` open a compact chat-first category keyboard (Plan, Focus,
Achieve, Library, Settings & Help). Every category action works in chat without
the Mini App; **Open ChronoMate** appears only when a public HTTPS URL is set.
See [`bot-navigation.md`](bot-navigation.md).

## Mini App navigation
The bottom bar has six destinations plus a central **Create** slot:

- **Home** — greeting, today's timeline, real metrics, upcoming items and quick actions
- **Plan** — calendar, today, daily plan, tasks, courses, projects, deadlines, files, review, insights
- **Focus** — circular timer sessions, habits, routines and statistics
- **Create** — bottom sheet for task, event, assignment, exam, project, note, habit or file
- **Library** — files and folders with storage usage, notes, search and shared spaces
- **Achieve** — weekly review, insights, academic/project progress and completed work
- **More** — settings, personalization, notifications, backup, integrations and help

Sub-pages show a back control (including the Telegram Back Button) to their parent workspace.

## Keyboard shortcut
`Ctrl+K` (or `Cmd+K`) opens the command palette for real application actions.

## Files and backups
Attachments stay private and are never given permanent public URLs. Backups are ZIP files
containing a manifest plus attachment bytes; restore requires preview and confirmation.
