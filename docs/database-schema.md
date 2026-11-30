# ChronoMate Database Schema

Migrations `0001`–`0009` are applied in order. Never edit an applied migration.

| Migration | Changes |
|-----------|---------|
| 0001 | `users`, `calendar_items`, `attachments`, `reminders` |
| 0002 | workspace fields on items; `purpose` on attachments |
| 0003 | `deadline_settings`, `dismissed_warnings` on users |
| 0004 | recurrence fields on items |
| 0005 | `focus_sessions`; `focus_settings` on users |
| 0006 | `ui_preferences` on users |
| 0007 | onboarding/availability fields; `is_sample` on items |
| 0008 | `search_history`; title/display-name indexes |
| 0009 | `backups` table |
| 0010 | `daily_plans`, `time_blocks` |
| 0011 | `semesters`, `courses`; academic + grade fields on `calendar_items` |
| 0012 | `exam_plans`; `exam_plan_id` on `calendar_items` (study tasks reuse items) |
| 0013 | `habits`, `habit_logs`, `routines` |
| 0014 | `projects`, `project_milestones`, `task_dependencies`; `project_id` on items |
| 0015 | `weekly_reviews` |
| 0016 | `notes`, `note_links` |
| 0017 | `dismissed_suggestions` on users |
| 0018 | `workspaces`, `workspace_members`, `invitations`, `item_permissions`, `comments`, `activity_log` |

## Tables

- **users** — Telegram identity, timezone, language, planning mode, working hours,
  buffer, notification/dashboard/deadline/focus/UI preferences, encrypted Google tokens,
  search history.
- **calendar_items** — unified events/assignments/exams/tasks with times, priority, status,
  workspace fields, recurrence metadata, sample flag, Google sync fields.
- **attachments** — private file metadata with purpose, soft delete, opaque `storage_key`.
- **reminders** — persistent schedule with status, retries, idempotency key, delivery history.
- **focus_sessions** — optional timed sessions linked to an owned item.
- **backups** — generated ZIP archives stored in private storage with checksum + metadata.
- **daily_plans / time_blocks** — confirmed time blocks (manual or suggested) with source labels.

## Ownership

Every repository query filters by `user_id`. Restore reassigns all imported records to the
authenticated user and generates new IDs when a global ID collision exists.

Apply with: `alembic upgrade head`.
