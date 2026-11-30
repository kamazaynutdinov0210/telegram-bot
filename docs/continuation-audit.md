# ChronoMate — Continuation Audit (Phase 0)

Audit date: 2026-11-29. Baseline: **64 backend tests passing**, 6 applied migrations
(`0001`–`0006`), frontend typecheck + build passing. No pre-existing failures.

## 1. Existing implemented features (verified in repository)

| Area | Evidence |
|------|----------|
| Auth & security | `core/security.py` (initData HMAC, JWT, Fernet, signed file tokens, path traversal), `api/deps.py` |
| Data layer | 6 models, ownership-scoped repositories, Alembic `0001`–`0006` |
| Calendar items | CRUD, NLP parse, date detail with grouped attachments, recurrence + DST tests |
| Attachments | private storage, magic-byte validation, purpose labels, signed download |
| Bot | aiogram 3, 11 commands, FSM capture, event cards, callbacks, webhook + polling |
| Reminders | persistent worker, `SKIP LOCKED`, retries, idempotency, actionable cards |
| Google Calendar | OAuth 2.0, encrypted tokens, push/pull sync, RRULE sync |
| Mini App | 9 pages, typed API client, design tokens, light/dark themes |
| Extension phases 1–8 | capture, workspace, date detail, deadline intelligence, focus, personalization |

## 2. Partially implemented

| Feature | Gap |
|---------|-----|
| Onboarding | `/start` creates a user only; no wizard, no planning mode, working hours or notifications config |
| Search | Only per-page filters (`search` param on items/attachments); no global cross-entity search |
| Command palette | Absent |
| Notifications | Reminder delivery exists; no reminder-center history/status page |
| Backup/export | Absent — no JSON/CSV/ICS export or restore |
| Availability | User timezone exists; no working hours, buffers, breaks |
| Accessibility | Basic CSS only; no ARIA/focus/skeleton system |
| Error states | Partial (date detail, deadlines); most pages lack explicit retry states |

## 3. Missing (new expansion)

Courses/semesters, grade calculator, syllabus import, habits/routines, projects/dependencies,
knowledge vault/notes/backlinks, daily planner + scheduling engine, workload analysis,
weekly review + insights, advanced deadline risk + suggestions, drag-and-drop time blocking,
file recovery/duplicate detection, account deletion, sharing/collaboration, notification policies.

## 4. Architectural risks

- `CalendarItem` is intentionally overloaded (event/assignment/exam/task + recurrence + workspace).
  New task-like systems must reuse it; habits and notes need separate tables.
- Adding many JSON preference blobs to `users` is acceptable short-term, but a dedicated
  `user_onboarding`/`availability` model may be cleaner once fields grow.
- Global search must be DB-side (indexes/pagination), never client-side full loads.
- Collaboration must not bypass existing `user_id` ownership filters — requires a separate
  permission layer evaluated in addition to ownership.

## 5. Security risks to watch

- Export endpoints must re-verify ownership and never expose raw storage keys or tokens.
- Restore must not overwrite user data silently; all imports require preview + confirmation.
- File archive export must reuse signed tokens / private packaging, not public URLs.
- Input validation for syllabus import and note content (no raw HTML execution).
- Rate limiting absent — recommended before production.

## 6. Database changes required

Forward-only migrations (never edit `0001`–`0006`):
- `0007`: onboarding + availability (user fields / new tables)
- `0008`: courses, semesters, enrollments, grades
- `0009`: habits, habit_logs, routines
- `0010`: projects, milestones, task dependencies, notes/tags/backlinks
- `0011`: daily plans, time blocks, weekly reviews
- `0012`: backups metadata, notification policies, shared workspaces (later phase)

## 7. Reusable services

`CalendarService`, `AttachmentService`, `DeadlineService`, `RecurrenceService`, `FocusService`,
`CaptureService`, `GoogleCalendarService`, `PrivateFileStorage`, `TokenCipher`, repositories.

## 8. Dependencies between proposed features

- Scheduling engine depends on availability + tasks + deadlines.
- Deadline risk depends on scheduling + workload.
- Weekly review depends on habits, focus, deadlines, tasks.
- Courses depend on assignments/exams (existing) + grades.
- Projects depend on tasks + attachments + dependencies.
- Collaboration depends on all single-user models being stable.

## 9. Implementation sequence

P0 (this cycle): onboarding, global search, command palette, backup/restore, notification center,
accessibility/error handling.
P1: planner/scheduling/workload, courses/semesters/grades/exam prep.
P2: habits/routines, projects/dependencies, weekly review, availability.
P3: knowledge vault, insights, suggestions, deadline risk.
P4: collaboration, AI layer, external integrations.

Each milestone: migration → model → repository → service → API → frontend/bot → tests → docs.
