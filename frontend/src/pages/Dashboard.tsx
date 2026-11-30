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

  return (
    <div>
      <div className="hero-card">
        <div className="row-between" style={{ alignItems: 'flex-start' }}>
          <div>
            <div className="hero-eyebrow">
              {now.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}
            </div>
            <div className="hero-title">{greeting}, {firstName}.</div>
            <div className="hero-note">
              {agenda.length ? `${agenda.length} item${agenda.length === 1 ? '' : 's'} on today's schedule.` : 'Your schedule is clear today.'}
            </div>
          </div>
          <div className="row" style={{ gap: 6 }}>
            <button className="icon-btn" onClick={() => go('notifications')} aria-label="Notifications"><Icon name="bell" size={17} /></button>
            <button className="icon-btn" onClick={() => go('settings')} aria-label="Settings"><Icon name="settings" size={17} /></button>
          </div>
        </div>
        <div className="row wrap" style={{ gap: 6, marginTop: 14 }}>
          <span className="chip">{detail?.summary.completed ?? 0} done today</span>
          {critical > 0 && <span className="chip chip-danger">{critical} critical deadline{critical === 1 ? '' : 's'}</span>}
          {focus && <span className="chip chip-success">Focus in progress</span>}
        </div>
        <div className="row" style={{ gap: 8, marginTop: 16 }}>
          <button className="btn btn-sm" onClick={onQuickCreate}><Icon name="plus" size={15} /> Quick create</button>
          <button className="btn btn-ghost btn-sm" onClick={() => onOpenDate(localDate())}>Open today <Icon name="next" size={14} /></button>
        </div>
      </div>

      {loading && !detail ? (
        <div className="stack">
          <div className="skeleton" style={{ height: 90 }} />
          <div className="skeleton" style={{ height: 160 }} />
        </div>
      ) : (
        <>
          <div className="metric-grid">
            <Metric icon="calendar" label="Scheduled today" value={detail?.summary.total ?? 0} note="events, tasks and deadlines" onClick={() => onOpenDate(localDate())} />
            <Metric icon="task" label="Pending tasks" value={openItems.filter((i) => i.item_type === 'task').length} note="not yet completed" onClick={() => go('items')} />
            <Metric icon="course" label="Assignments" value={openItems.filter((i) => i.item_type === 'assignment').length} note="still open" onClick={() => go('items')} />
            <Metric icon="deadline" label="Overdue" value={openItems.filter((i) => i.due_at && new Date(i.due_at) < now).length} note="need attention" onClick={() => go('deadlines')} />
            <Metric icon="focus" label="Focus time" value={`${focusMinutes}m`} note="this week, from sessions" onClick={() => go('focus')} />
            <Metric icon="achieve" label="Completed" value={insights?.completed_this_week ?? 0} note="items finished this week" onClick={() => go('achieveHome')} />
          </div>

          <div className="section-head">
            <div className="section-title">Today's schedule</div>
            <button className="text-link" onClick={() => onOpenDate(localDate())}>Open day <Icon name="next" size={13} /></button>
          </div>
          {agenda.length === 0 ? (
            <div className="banner"><Icon name="clock" size={16} /><span>No events or deadlines on this date. <button className="text-link" onClick={onQuickCreate}>Add something</button></span></div>
          ) : (
            <div className="panel-card" style={{ padding: '12px 14px' }}>
              <div className="timeline">
                {agenda.map((item) => {
                  const durationLabel = duration(item);
                  const when = item.start_at || item.due_at;
                  return (
                    <div className="timeline-row" key={item.id}>
                      <div className="timeline-time">{when ? formatDate(when, { hour: '2-digit', minute: '2-digit' }) : '—'}</div>
                      <div className="timeline-track">
                        <div className="timeline-item">
                          <div className="row-between" style={{ gap: 8 }}>
                            <button className="grow" style={{ textAlign: 'left' }} onClick={() => onEdit(item)}>
                              <span className="panel-row-title">{item.title}</span>
                              <span className="panel-row-meta" style={{ display: 'block' }}>
                                {item.item_type}{item.course_name ? ` · ${item.course_name}` : ''}
                                {item.location ? ` · ${item.location}` : ''}
                                {durationLabel ? ` · ${durationLabel}` : ''}
                              </span>
                            </button>
                            {item.status !== 'completed' && (
                              <button className="icon-btn" onClick={() => void complete(item)} disabled={busy === item.id} aria-label={`Complete ${item.title}`}>
                                <Icon name="check" size={15} />
                              </button>
                            )}
                          </div>
                          <div className="row wrap" style={{ gap: 5, marginTop: 8 }}>
                            <span className={`chip ${item.priority === 'urgent' ? 'chip-danger' : item.priority === 'high' ? 'chip-warning' : ''}`}>{item.priority}</span>
                            <span className="chip">{item.status.replace('_', ' ')}</span>
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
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
