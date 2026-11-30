# ChronoMate Design System

## Principles
Premium, not decorative. Powerful, not overwhelming. Minimal, not empty.
Elegant, not childish. Consistent, not repetitive. Distinctive, not generic.

## Visual identity
- Midnight navy (`--navy-950` … `--navy-700`) with refined violet
  (`--violet-950` … `--violet-200`) as the brand family.
- Brand gradients (`--grad-brand`, `--grad-hero`, `--grad-soft`) create depth on
  hero cards, the timer ring, and premium workspace tiles.
- Dark theme is the default premium surface; a clean lilac-tinted light theme is
  available via `data-theme='light'`.
- Semantic colors (`--success`, `--warning`, `--danger`) are used only for
  status and priority, never as decoration.
- One radius scale (`--radius-xs` … `--radius-lg`), one shadow/elevation scale
  (`--shadow-sm` … `--shadow-lg`, `--elev-1`, `--elev-2`), one spacing scale
  (`--space-1` … `--space-6`), one motion scale (`--dur-fast`, `--dur`, `--ease`).
- Tabular numerals for times, counts, and metrics.

## Typography scale
`--fs-display` 27px · `--fs-title` 19px · `--fs-section` 11px ·
`--fs-body` 14px · `--fs-meta` 12px · `--fs-label` 11px.

## Information architecture
Six bottom destinations plus an integrated Create slot (seven equally spaced
items): **Home, Plan, Focus, Create, Library, Achieve, More**. Quick Create is a
bottom sheet launched from the Create nav item, so it never covers or displaces
a destination. Advanced features live in category workspaces rather than the
bottom bar:

- Home — daily overview, timeline, upcoming items, focus/deadline metrics, quick actions
- Plan — calendar, today, daily plan, tasks, courses, projects, deadlines, files, review, insights
- Focus — sessions (circular timer), habits, routines, statistics
- Library — files (folders, storage usage, upload/move/rename), notes, search, shared spaces
- Achieve — daily plan, weekly review, insights, academic/project progress, completed work
- More — settings, personalization, notifications, backup, integrations, help

Sub-pages show a compact back control (Telegram Back Button + in-app button) to
their parent workspace.

## Components
Cards, panels, workspace tiles, metric cards, hero cards, timeline rows,
agenda rows, folder chips, storage bars, circular focus ring, quick-action grid,
segmented controls, chips, forms, bottom sheet, modal, toast, skeletons, empty
states, loading states, and error states. All states are implemented with real
backend data.

Icons are dependency-free inline SVGs from `components/Icon.tsx` using
`currentColor`; no icon font or external icon package is required.

## Interaction
- Quick Create is a bottom sheet launched from the Create nav item and exposes
  eight real flows: Task, Event, Assignment, Exam, Project, Note, Habit, File.
- Command palette on `Ctrl/Cmd + K` executes real navigation and creation actions.
- Telegram category menus open the Mini App with `start_param`, which drives the
  initial page; all bot actions also work in chat without the Mini App.
- Reduced motion, high contrast and larger text are available in personalization.
- Telegram theme parameters are used only when hex-validated.

## Responsive & accessibility
Mobile-first, safe-area aware (`--safe-top` / `--safe-bottom`), no horizontal
overflow, readable touch targets, focus-visible outlines, ARIA labels on icon
controls, and explicit loading/empty/error states.
