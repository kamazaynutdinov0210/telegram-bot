import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { AppPage, CalendarItem, DateDetail, DeadlineRisk, FocusSession, InsightsSummary } from '@/types';
import { useApp } from '@/context/AppContext';
import { Icon, type IconName } from '@/components/Icon';
import { formatDate } from '@/components/ui';
import { haptic, notify } from '@/telegram';

function localDate(d = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function dayLabel(iso: string | null): string {
  if (!iso) return 'No date';
  const date = new Date(iso);
  const today = new Date();
  if (date < today && localDate(date) !== localDate(today)) return 'Overdue';
  if (localDate(date) === localDate(today)) return 'Today';
  const tomorrow = new Date(today);
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (localDate(date) === localDate(tomorrow)) return 'Tomorrow';
  if (date.getTime() - today.getTime() < 7 * 86400000) return 'This week';
  return formatDate(iso, { month: 'short', day: 'numeric' });
}

function duration(item: CalendarItem): string | null {
  if (!item.start_at || !item.end_at) return null;
  const minutes = Math.round((new Date(item.end_at).getTime() - new Date(item.start_at).getTime()) / 60000);
  return minutes > 0 ? `${minutes}m` : null;
}

function formatMinutes(total: number): string {
  if (total < 60) return `${total}m`;
  const h = Math.floor(total / 60);
  const m = total % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
}

/** Short countdown for the "Next up" card: "now", "in 25 min", "in 2 h", "tomorrow". */
function startsIn(item: CalendarItem, now: Date): string {
  const startIso = item.start_at || item.due_at;
  if (!startIso) return 'today';
  const start = new Date(startIso).getTime();
  const end = item.end_at ? new Date(item.end_at).getTime() : start;
  const diffMin = Math.round((start - now.getTime()) / 60000);
  if (diffMin <= 0 && now.getTime() <= end) return item.due_at && !item.start_at ? 'due now' : 'now';
  if (diffMin <= 0) return 'started';
  if (diffMin < 60) return `in ${diffMin} min`;
  if (localDate(new Date(start)) === localDate(now)) return `in ${Math.round(diffMin / 60)} h`;
  return dayLabel(startIso).toLowerCase();
}

/** Each item type gets one status colour, used by the agenda row bar and type label. */
const TYPE_TONE: Record<CalendarItem['item_type'], { tone: string; label: string }> = {
  event: { tone: 'event', label: 'Event' },
  assignment: { tone: 'assignment', label: 'Assignment' },
  exam: { tone: 'exam', label: 'Exam' },
  task: { tone: 'task', label: 'Task' },
};

function Metric({ icon, label, value, note, onClick }: {
  icon: IconName; label: string; value: string | number; note: string; onClick?: () => void;
}) {
  const body = (
    <>
      <span className="metric-head"><Icon name={icon} size={14} /><span>{label}</span></span>
      <span className="metric-value">{value}</span>
      <span className="metric-note">{note}</span>
    </>
  );
  return onClick
    ? <button className="metric-card" onClick={onClick}>{body}</button>
    : <div className="metric-card">{body}</div>;
}

export function Dashboard({
  onOpenDate,
  onEdit,
  go,
  onQuickCreate,
  refreshKey,
}: {
  onOpenDate: (date: string) => void;
  onEdit: (item: CalendarItem) => void;
  go: (page: AppPage) => void;
  onQuickCreate: () => void;
  refreshKey: number;
}) {
  const { user, showToast } = useApp();
  const [detail, setDetail] = useState<DateDetail | null>(null);
  const [items, setItems] = useState<CalendarItem[]>([]);
  const [insights, setInsights] = useState<InsightsSummary | null>(null);
  const [focus, setFocus] = useState<FocusSession | null>(null);
  const [risks, setRisks] = useState<DeadlineRisk[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [d, all, summary, activeSession, deadlineRisks] = await Promise.all([
        api.getDateDetail(localDate()),
        api.listItems(),
        api.getInsightsSummary().catch(() => null),
        api.getActiveFocus().catch(() => null),
        api.getDeadlineRisks().catch(() => []),
      ]);
      setDetail(d);
      setItems(all);
      setInsights(summary);
      setFocus(activeSession);
      setRisks(deadlineRisks);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load your overview');
    } finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load, refreshKey]);

  async function complete(item: CalendarItem) {
    setBusy(item.id);
    try {
      await api.completeItem(item.id);
      haptic('success');
      showToast('Completed — nice work');
      await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
    finally { setBusy(null); }
  }

  const now = new Date();
  const hour = now.getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
  const firstName = user?.first_name?.split(' ')[0] || 'there';

  const openItems = items.filter((i) => i.status !== 'completed' && i.status !== 'cancelled');
  const agenda = [...(detail?.items ?? [])].sort((a, b) => {
    const ta = a.start_at || a.due_at || '';
    const tb = b.start_at || b.due_at || '';
    return ta.localeCompare(tb);
  });
  const upcoming = openItems
    .filter((i) => i.start_at || i.due_at)
    .sort((a, b) => (a.due_at || a.start_at || '').localeCompare(b.due_at || b.start_at || ''))
    .slice(0, 5);
  const critical = risks.filter((r) => r.level === 'high' || r.level === 'critical').length;
  const focusMinutes = (insights?.focus_minutes_this_week ?? 0) + (focus?.elapsed_seconds ? Math.round(focus.elapsed_seconds / 60) : 0);

  // "Next up": the first open item today that has not ended yet, else the next upcoming one.
  const isOpen = (i: CalendarItem) => i.status !== 'completed' && i.status !== 'cancelled';
  const notOver = (i: CalendarItem) => {
    const endIso = i.end_at || i.start_at || i.due_at;
    return !endIso || new Date(endIso).getTime() >= now.getTime();
  };
  const nextUp = agenda.find((i) => isOpen(i) && notOver(i)) ?? upcoming.find(notOver) ?? null;
  const weekAhead = now.getTime() + 7 * 86400000;
  const dueThisWeek = openItems.filter((i) => i.due_at && new Date(i.due_at).getTime() <= weekAhead);
  const overdue = openItems.filter((i) => i.due_at && new Date(i.due_at) < now).length;
  const dueToday = dueThisWeek.filter((i) => i.due_at && localDate(new Date(i.due_at)) === localDate(now)).length;
  const doneToday = detail?.summary.completed ?? 0;
  const totalToday = detail?.summary.total ?? 0;

  async function startFocus(item: CalendarItem) {
    if (focus) { go('focus'); return; }
    setBusy(`focus:${item.id}`);
    try {
      await api.startFocus(item.id);
      haptic('success');
      go('focus');
    } catch (e) { notify(e instanceof Error ? e.message : 'Could not start focus'); }
    finally { setBusy(null); }
  }

  return (
    <div>
      <div className="home-greeting">
        <div className="grow">
          <div className="home-date">{now.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</div>
          <h1 className="home-title">{greeting}, {firstName}</h1>
        </div>
      </div>

      {loading && !detail ? (
        <div className="stack">
          <div className="skeleton" style={{ height: 170, borderRadius: 'var(--radius-lg)' }} />
          <div className="skeleton" style={{ height: 78 }} />
          <div className="skeleton" style={{ height: 160 }} />
        </div>
      ) : (
        <>
          <section className="hero-card next-up" aria-label="Next up">
            {nextUp ? (
              <>
                <span className="next-up-chip">{focus ? 'Focus in progress' : `Next up · ${startsIn(nextUp, now)}`}</span>
                <div className="next-up-title">{nextUp.title}</div>
                <div className="next-up-meta">
                  <Icon name="clock" size={14} />
                  <span>
                    {nextUp.start_at
                      ? `${formatDate(nextUp.start_at, { hour: '2-digit', minute: '2-digit' })}${nextUp.end_at ? ` – ${formatDate(nextUp.end_at, { hour: '2-digit', minute: '2-digit' })}` : ''}`
                      : `Due ${formatDate(nextUp.due_at)}`}
                    {nextUp.location ? ` · ${nextUp.location}` : nextUp.course_name ? ` · ${nextUp.course_name}` : ''}
                  </span>
                </div>
              </>
            ) : (
              <>
                <span className="next-up-chip">All clear</span>
                <div className="next-up-title">Nothing else scheduled</div>
                <div className="next-up-meta"><Icon name="sparkles" size={14} /><span>Plan something or enjoy the free time.</span></div>
              </>
            )}
            <div className="next-up-progress" role="progressbar" aria-label="Completed today"
              aria-valuemin={0} aria-valuemax={totalToday} aria-valuenow={doneToday}>
              <span style={{ width: `${totalToday ? Math.round((doneToday / totalToday) * 100) : 0}%` }} />
            </div>
            <div className="next-up-progress-label">{doneToday} of {totalToday} done today{critical > 0 ? ` · ${critical} critical deadline${critical === 1 ? '' : 's'}` : ''}</div>
            <div className="next-up-actions">
              {nextUp ? (
                <>
                  <button className="btn" onClick={() => void startFocus(nextUp)} disabled={busy === `focus:${nextUp.id}`}>
                    <Icon name="play" size={14} /> {focus ? 'Resume focus' : 'Start focus'}
                  </button>
                  <button className="btn btn-ghost" onClick={() => onEdit(nextUp)}>Details</button>
                </>
              ) : (
                <>
                  <button className="btn" onClick={onQuickCreate}><Icon name="plus" size={15} /> Quick create</button>
                  <button className="btn btn-ghost" onClick={() => onOpenDate(localDate())}>Open today</button>
                </>
              )}
            </div>
          </section>

          <div className="metric-grid metric-grid-3">
            <Metric icon="deadline" label="Due this week" value={dueThisWeek.length}
              note={overdue ? `${overdue} overdue` : `${dueToday} today`} onClick={() => go('deadlines')} />
            <Metric icon="focus" label="Focus" value={formatMinutes(focusMinutes)} note="this week" onClick={() => go('focus')} />
            <Metric icon="achieve" label="Done" value={insights?.completed_this_week ?? 0} note="this week" onClick={() => go('achieveHome')} />
          </div>

          <div className="section-head">
            <h2 className="home-section-title">Today</h2>
            <button className="text-link" onClick={() => onOpenDate(localDate())}>See all <Icon name="next" size={13} /></button>
          </div>
          {agenda.length === 0 ? (
            <div className="banner"><Icon name="clock" size={16} /><span>No events or deadlines on this date. <button className="text-link" onClick={onQuickCreate}>Add something</button></span></div>
          ) : (
            <div className="home-agenda-list">
              {agenda.map((item) => {
                const durationLabel = duration(item);
                const when = item.start_at || item.due_at;
                const tone = TYPE_TONE[item.item_type];
                const done = item.status === 'completed';
                return (
                  <div className={`home-agenda-row tone-${tone.tone}${done ? ' is-done' : ''}`} key={item.id}>
                    <button className="home-agenda-main" onClick={() => onEdit(item)}>
                      <span className="home-agenda-when">
                        <span className="home-agenda-time">{item.all_day ? 'All day' : when ? formatDate(when, { hour: '2-digit', minute: '2-digit' }) : '—'}</span>
                        <span className="home-agenda-dur">{item.due_at && !item.start_at ? 'due' : durationLabel ?? ''}</span>
                      </span>
                      <span className="home-agenda-bar" aria-hidden="true" />
                      <span className="home-agenda-body">
                        <span className="home-agenda-title">{item.title}</span>
                        <span className="home-agenda-meta">
                          <span className="home-agenda-type">{tone.label}</span>
                          {[item.course_name, item.location].filter(Boolean).map((part) => ` · ${part}`).join('')}
                        </span>
                      </span>
                    </button>
                    {!done && (
                      <button className="icon-btn home-agenda-check" onClick={() => void complete(item)} disabled={busy === item.id} aria-label={`Complete ${item.title}`}>
                        <Icon name="check" size={15} />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          <div className="section-head">
            <div className="section-title">Upcoming</div>
            <button className="text-link" onClick={() => go('planHome')}>Plan workspace <Icon name="next" size={13} /></button>
          </div>
          {upcoming.length === 0 ? (
            <div className="banner"><Icon name="sparkles" size={16} /><span>Nothing upcoming. Your plan is clear.</span></div>
          ) : (
            <div className="panel-card">
              {upcoming.map((item) => (
                <button className="panel-row" key={item.id} onClick={() => onEdit(item)}>
                  <span className="metric-icon"><Icon name={item.item_type === 'event' ? 'calendar' : item.item_type === 'assignment' ? 'course' : item.item_type === 'exam' ? 'exam' : 'task'} size={15} /></span>
                  <span className="grow">
                    <span className="panel-row-title" style={{ display: 'block' }}>{item.title}</span>
                    <span className="panel-row-meta" style={{ display: 'block' }}>{item.item_type} · {formatDate(item.due_at ?? item.start_at)}</span>
                  </span>
                  <span className="chip">{dayLabel(item.due_at ?? item.start_at)}</span>
                </button>
              ))}
            </div>
          )}

          <div className="section-head"><div className="section-title">Quick actions</div></div>
          <div className="quick-actions">
            {([
              ['plus', 'New', onQuickCreate], ['calendar', 'Calendar', () => go('calendar')], ['focus', 'Focus', () => go('focus')],
              ['library', 'Library', () => go('libraryHome')], ['search', 'Search', () => go('search')], ['achieve', 'Achieve', () => go('achieveHome')],
            ] as [IconName, string, () => void][]).map(([icon, label, action]) => (
              <button className="quick-action" key={label} onClick={action}><Icon name={icon} size={18} /><span>{label}</span></button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
