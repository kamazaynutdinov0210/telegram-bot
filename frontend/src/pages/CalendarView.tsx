import { useEffect, useMemo, useState } from 'react';
import { api } from '@/api/client';
import type { CalendarItem, DateDetail, ViewMode } from '@/types';
import { EventCard } from '@/components/EventCard';
import { formatDate } from '@/components/ui';

function toISO(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function CalendarView({
  mode,
  onModeChange,
  selected,
  onSelectDate,
  onEdit,
  onAttach,
  onWorkspace,
  onSeries,
  onExamPrep,
  refreshKey,
}: {
  mode: ViewMode;
  onModeChange: (m: ViewMode) => void;
  selected: string;
  onSelectDate: (date: string) => void;
  onEdit: (item: CalendarItem) => void;
  onAttach: (item: CalendarItem) => void;
  onWorkspace: (item: CalendarItem) => void;
  onSeries: (item: CalendarItem) => void;
  onExamPrep: (item: CalendarItem) => void;
  refreshKey: number;
}) {
  const [anchor, setAnchor] = useState(new Date(`${selected}T00:00:00`));
  const [detail, setDetail] = useState<DateDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [agendaItems, setAgendaItems] = useState<CalendarItem[]>([]);

  useEffect(() => {
    if (mode !== 'agenda') return;
    api.listItems().then(setAgendaItems).catch(() => undefined);
  }, [mode]);

  async function loadDetail(date: string) {
    setLoading(true);
    try {
      setDetail(await api.getDateDetail(date));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void loadDetail(selected); }, [selected, refreshKey]);

  const typeColors: Record<string, string> = {
    event: 'var(--primary)', assignment: 'var(--accent)', exam: 'var(--danger)', task: 'var(--success)',
  };

  const monthDays = useMemo(() => {
    const y = anchor.getFullYear();
    const m = anchor.getMonth();
    const first = new Date(y, m, 1);
    const startOffset = (first.getDay() + 6) % 7; // Monday first
    const days: { date: Date; iso: string; other: boolean }[] = [];
    for (let i = 0; i < 42; i++) {
      const d = new Date(y, m, 1 - startOffset + i);
      days.push({ date: d, iso: toISO(d), other: d.getMonth() !== m });
    }
    return days;
  }, [anchor]);

  const weekDays = useMemo(() => {
    const start = new Date(anchor);
    const offset = (start.getDay() + 6) % 7;
    start.setDate(start.getDate() - offset);
    return Array.from({ length: 7 }, (_, i) => {
      const d = new Date(start);
      d.setDate(start.getDate() + i);
      return { date: d, iso: toISO(d) };
    });
  }, [anchor]);

  function shift(delta: number) {
    const d = new Date(anchor);
    if (mode === 'month') d.setMonth(d.getMonth() + delta);
    else d.setDate(d.getDate() + 7 * delta);
    setAnchor(d);
  }

  const title = mode === 'month'
    ? anchor.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
    : `${weekDays[0].date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })} – ${weekDays[6].date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}`;

  return (
    <div>
      <div className="page-title">Calendar</div>
      <div className="page-sub">Plan your days, weeks, and months.</div>

      <div className="segmented">
        {(['month', 'week', 'day', 'agenda'] as ViewMode[]).map((m) => (
          <button key={m} className={mode === m ? 'active' : ''} onClick={() => onModeChange(m)}>
            {m[0].toUpperCase() + m.slice(1)}
          </button>
        ))}
      </div>

      <div className="card">
        <div className="calendar-head">
          <button className="icon-btn" onClick={() => shift(-1)}>‹</button>
          <div className="calendar-title">{title}</div>
          <button className="icon-btn" onClick={() => shift(1)}>›</button>
        </div>

        {mode !== 'day' && mode !== 'agenda' && (
          <div className="cal-grid" style={{ marginBottom: 8 }}>
            {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => (
              <div key={d} className="cal-dow">{d}</div>
            ))}
          </div>
        )}

        {mode === 'month' && (
          <div className="cal-grid">
            {monthDays.map(({ date, iso, other }) => (
              <button
                key={iso}
                className={`cal-day ${other ? 'other' : ''} ${toISO(new Date()) === iso ? 'today' : ''} ${selected === iso ? 'selected' : ''}`}
                onClick={() => { onSelectDate(iso); setAnchor(date); }}
              >
                {date.getDate()}
                <span className="cal-dots">
                  {typeColors && ['event', 'assignment'].map((_, i) => <i key={i} className="cal-dot" style={{ background: i === 0 ? 'var(--primary)' : 'var(--accent)' }} />)}
                </span>
              </button>
            ))}
          </div>
        )}

        {mode === 'agenda' && (
          <div>
            {agendaItems.length === 0 ? (
              <div className="card small muted">No upcoming items.</div>
            ) : agendaItems.slice(0, 12).map((item) => (
              <button className="agenda-item" key={item.id} style={{ width: '100%', textAlign: 'left', marginBottom: 6 }}
                      onClick={() => onEdit(item)}>
                <span className="agenda-title">{item.title}</span>
                <span className="agenda-meta">
                  {formatDate(item.start_at ?? item.due_at)} · {item.item_type} · {item.priority}
                </span>
              </button>
            ))}
          </div>
        )}

        {mode === 'week' && (
          <div className="cal-grid">
            {weekDays.map(({ date, iso }) => (
              <button
                key={iso}
                className={`cal-day ${toISO(new Date()) === iso ? 'today' : ''} ${selected === iso ? 'selected' : ''}`}
                onClick={() => onSelectDate(iso)}
              >
                <span className="tiny muted">{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][(date.getDay() + 6) % 7]}</span>
                {date.getDate()}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="section-title">{mode === 'day' ? 'Schedule' : 'Selected day'}</div>
      <div className="row-between" style={{ marginBottom: 12 }}>
        <div className="bold">{formatDate(`${selected}T12:00:00`, { weekday: 'long', month: 'long', day: 'numeric' })}</div>
        <button className="btn btn-sm btn-ghost" onClick={() => { const d = new Date(`${selected}T00:00:00`); d.setDate(d.getDate() + 1); onSelectDate(toISO(d)); }}>Next day →</button>
      </div>

      {loading && !detail ? <div className="center"><div className="spinner" style={{ margin: '24px auto' }} /></div> : (
        detail?.items.length ? (
          <div className="timeline-day">
            {detail.items.map((item) => (
              <EventCard key={item.id} item={item} onEdit={onEdit} onAttach={onAttach} onWorkspace={onWorkspace} onSeries={onSeries} onExamPrep={onExamPrep} onChanged={() => loadDetail(selected)} />
            ))}
          </div>
        ) : (
          <div className="card center muted small" style={{ padding: 32 }}>
            No items on this date. Tap + to add one.
          </div>
        )
      )}
    </div>
  );
}
