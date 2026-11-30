# ChronoMate — Expansion Roadmap (master continuation)

Prerequisite audit: [`continuation-audit.md`](continuation-audit.md) (historical Phase 0 baseline).
Current state: **104 tests passing**, migrations `0001`–`0019` applied, ruff clean,
frontend typecheck + build passing.

Previous 8 extension phases (Smart Capture, Workspace, Date Detail, Reminder Cards,
Deadline Intelligence, Recurrence, Focus, Personalization) are complete and preserved.

## New milestones

### P0 — Product foundation (current focus)
| # | Milestone | Status |
|---|-----------|--------|
| 0 | Audit + baseline | ✅ complete |
| 1 | Onboarding & availability | ✅ complete — wizard, planning modes, working hours, opt-in samples |
| 2 | Global search (DB-side) | ✅ complete — `/search`, filters, history, indexes |
| 3 | Command palette (Ctrl+K) | ✅ complete — keyboard-navigable, real actions |
| 4 | Backup & restore | ✅ complete — ZIP + manifest, signed download, preview + confirmed restore |
| 5 | Notification center | ✅ complete — history, filters, snooze/cancel |
| 6 | Accessibility & error states | ✅ complete — focus rings, ARIA loading, contrast/large-text tokens |

**P0 verification:** ruff clean, **72 tests passed**, migrations `0007`–`0009` applied,
frontend typecheck + build passed.

### P1 — Core productivity
| Milestone | Status |
|-----------|--------|
| Daily planner + deterministic scheduling engine | ✅ complete — migration `0010`, working hours/buffers/fixed events/priority/deadlines, explainable suggestions, confirm-to-save blocks, workload analysis, `/plan`, Planner tab, DST + ownership tests |
| Courses/semesters + grade calculator | ✅ complete — migration `0011`, CRUD APIs, weighted grade breakdown, course workspace, `/courses`, Courses tab, ownership tests |
| Exam prep + syllabus import | ✅ complete — migration `0012`, draft→approval study plans, CSV/JSON review workflow, no auto-creation, Mini App modals |

**P1 verification:** ruff clean, **80 tests passed**, migrations `0010`–`0012` applied,
frontend typecheck + build passed. **P1 is complete.**

### P2 — Personal organization
| Milestone | Status |
|-----------|--------|
| Habits/routines | ✅ complete — `0013`, logs, streaks, heatmap, rest days, routines, `/habits` |
| Projects/milestones/dependencies | ✅ complete — `0014`, cycle prevention, blocked tasks, workspace |
| Weekly review + availability UI | ✅ complete — `0015`, real-data review, saved history, `/review`, working-hours settings |

**P2 verification:** ruff clean, **84 tests passed**, migrations `0013`–`0015` applied,
frontend typecheck + build passed. **P2 is complete.**

### P3 — Advanced organization
| Milestone | Status |
|-----------|--------|
| Knowledge vault | ✅ complete — `0016`, notes/Markdown/tags/folders/favorites, links + backlinks, DB-side search, MD export, Notes tab |
| Deadline risk + suggestions + insights | ✅ complete — `0017`, transparent scoring with explanations, dismissible rule-based suggestions, descriptive summary, Insights tab, `/insights` |

**P3 verification:** ruff clean, **86 tests passed**, migrations `0016`–`0017` applied,
frontend typecheck + build passed. **P3 is complete.** AI remains optional/absent by design;
core features never require it.

### P4 — Advanced expansion
| Milestone | Status |
|-----------|--------|
| Shared workspaces + role-based permissions | ✅ complete — `0018`, workspace/member/invitation/permission/comment/activity tables, roles Owner/Admin/Editor/Viewer, ownership preserved, Spaces tab |
| Optional AI layer | 📋 intentionally not implemented — core features are AI-independent by design; integration point documented in `architecture.md` |
| Additional external integrations | 📋 intentionally not implemented — Google Calendar remains the only optional external integration |

**P4 verification:** ruff clean, **87 tests passed**, migration `0018` applied,
frontend typecheck + build passed.

### P5 — Premium product experience (current cycle)
| Milestone | Status |
|-----------|--------|
| Mini App UI redesign | ✅ complete — midnight/violet design tokens, six destinations + integrated Create, hero/metric cards, timeline, circular focus timer, folder chips, storage bar, SVG icons, Telegram Back Button |
| Telegram bot chat-first redesign | ✅ complete — branded `/start` + `/menu`, Plan/Focus/Achieve/Library/Settings hubs, real callback/FSM/service actions, optional WebApp button, `docs/bot-navigation.md` |
| Attachment folders + storage quota | ✅ complete — migration `0019`, user-owned folder trees, ownership-scoped API, `STORAGE_QUOTA_MB` with per-user override, row-locked quota check, `docs/folders-and-storage.md` |
| Quick Create consolidation | ✅ complete — one bottom-sheet entry point with eight real creation flows routed to existing editors |
| Documentation alignment | ✅ complete — design system, README, user guide and roadmap updated to match implementation |

**P5 verification:** ruff clean, **104 tests passed**, migrations `0001`–`0019`
generate clean offline upgrade/downgrade SQL (`alembic heads` = `0019_folders_and_storage_quota`),
frontend typecheck + build passed. Migration correctness was verified via pytest
and offline SQL; no live PostgreSQL migration was executed.

## Engineering rules
- Forward-only migrations; never rewrite applied history.
- Ownership filters on every query; business logic in services; thin bot handlers.
- Typed API client only; no direct DB access from frontend.
- Every feature is a complete vertical slice with tests and documentation.
- No fake data, placeholder buttons, or silently invented user data.

Progress and verification results are appended below each completed milestone.
