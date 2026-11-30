import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { ReviewPreview, ReviewResponse } from '@/types';
import { EmptyState, formatDate } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

export function ReviewView() {
  const { showToast } = useApp();
  const [preview, setPreview] = useState<ReviewPreview | null>(null);
  const [history, setHistory] = useState<ReviewResponse[]>([]);
  const [notes, setNotes] = useState('');
  const [priority, setPriority] = useState('');
  const [priorities, setPriorities] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [p, h] = await Promise.all([api.getReviewPreview(), api.listReviews()]);
      setPreview(p);
      setHistory(h);
    } catch (e) { notify(e instanceof Error ? e.message : 'Could not load review'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function save() {
    if (!preview) return;
    try {
      await api.saveReview({ week_start: preview.week_start, notes, priorities });
      showToast('Weekly review saved');
      await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  if (loading) return <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>;

  return (
    <div>
      <div className="page-title">Weekly review</div>
      <div className="page-sub">A calm look back at real progress.</div>

      {preview && (
        <>
          <div className="date-hero">
            <p style={{ opacity: .85, fontSize: 12, fontWeight: 700, textTransform: 'uppercase' }}>Week of</p>
            <h2>{formatDate(preview.week_start, { dateStyle: 'medium' })}</h2>
            <p>{preview.completed_count} completed • {preview.focus_minutes}m focused • {preview.habit_completions} habit check-ins</p>
          </div>

          <div className="section-title">What needs attention</div>
          {preview.overdue.length === 0 && preview.unfinished_priorities.length === 0 ? (
            <EmptyState emoji="✅" title="Nothing overdue" hint="Enjoy the breathing room." />
          ) : (
            [...preview.overdue, ...preview.unfinished_priorities].map((item) => (
              <div className="card" key={item.id}>
                <div className="small bold">{item.title}</div>
                <div className="tiny muted">{item.date ? formatDate(item.date) : ''}</div>
              </div>
            ))
          )}

          {preview.upcoming.length > 0 && (
            <>
              <div className="section-title">Next two weeks</div>
              {preview.upcoming.slice(0, 5).map((item) => (
                <div className="card" key={item.id}>
                  <div className="small">{item.title}</div>
                  <div className="tiny muted">{item.date ? formatDate(item.date) : ''}</div>
                </div>
              ))}
            </>
          )}

          <div className="section-title">Save this review</div>
          <div className="card">
            <textarea className="textarea" placeholder="What went well? What would you change?"
                      value={notes} onChange={(e) => setNotes(e.target.value)} />
            <div className="row" style={{ gap: 8, marginTop: 8 }}>
              <input className="input grow" placeholder="Next week priority" value={priority}
                     onChange={(e) => setPriority(e.target.value)} />
              <button className="btn btn-sm" disabled={!priority.trim()} onClick={() => {
                setPriorities([...priorities, priority.trim()]); setPriority('');
              }}>Add</button>
            </div>
            {priorities.map((p, i) => (
              <div className="row-between" key={i} style={{ marginTop: 6 }}>
                <span className="small">{p}</span>
                <button className="btn btn-ghost btn-sm" onClick={() => setPriorities(priorities.filter((_, j) => j !== i))}>✕</button>
              </div>
            ))}
            <button className="btn btn-block" style={{ marginTop: 12 }} onClick={save}>💾 Save review</button>
            <p className="tiny muted" style={{ marginTop: 6 }}>{preview.note}</p>
          </div>
        </>
      )}

      {history.length > 0 && (
        <>
          <div className="section-title">Past reviews</div>
          {history.map((r) => (
            <div className="card" key={r.id}>
              <div className="small bold">{formatDate(r.week_start, { dateStyle: 'medium' })}</div>
              {r.notes && <div className="tiny muted" style={{ marginTop: 4 }}>{r.notes}</div>}
              {r.priorities.length > 0 && <div className="tiny" style={{ marginTop: 4 }}>🎯 {r.priorities.join(' · ')}</div>}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
