import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { CalendarItem, PlanResponse, PlanSuggestion } from '@/types';
import { EmptyState, formatDate } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

function localDate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function PlannerView() {
  const { showToast } = useApp();
  const [date, setDate] = useState(localDate(new Date()));
  const [items, setItems] = useState<CalendarItem[]>([]);
  const [selected, setSelected] = useState<Record<string, number>>({});
  const [suggestion, setSuggestion] = useState<PlanSuggestion | null>(null);
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPlan = useCallback(async () => {
    try {
      setPlan(await api.getPlan(date));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load plan');
    }
  }, [date]);

  useEffect(() => { void loadPlan(); }, [loadPlan]);
  useEffect(() => {
    api.listItems({ status: 'pending' }).then((data) => setItems(data.slice(0, 20))).catch(() => undefined);
  }, []);

  const taskIds = Object.keys(selected);
  const durations: Record<string, number> = Object.fromEntries(
    Object.entries(selected).map(([id, minutes]) => [id, minutes || 30]),
  );

  async function suggest() {
    setBusy(true);
    setError(null);
    try {
      setSuggestion(await api.suggestPlan(date, taskIds, durations));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not build suggestion');
    } finally { setBusy(false); }
  }

  async function apply() {
    setBusy(true);
    try {
      setPlan(await api.applyPlan(date, taskIds, durations));
      setSuggestion(null);
      showToast('Plan applied');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not apply plan');
    } finally { setBusy(false); }
  }

  async function removeBlock(blockId: string) {
    try {
      setPlan(await api.deleteBlock(date, blockId));
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  return (
    <div>
      <div className="page-title">Daily plan</div>
      <div className="page-sub">Realistic time blocking using your working hours.</div>

      <input className="input" type="date" value={date} onChange={(e) => { setDate(e.target.value); setSuggestion(null); }} />

      {plan && (
        <>
          <div className="section-title">Workload</div>
          <div className="card">
            <div className="row-between"><span className="small">Available</span><span className="small bold">{plan.workload.available_hours}h</span></div>
            <div className="row-between"><span className="small">Scheduled</span><span className="small bold">{plan.workload.scheduled_hours}h</span></div>
            <div className="row-between"><span className="small">Pressure</span><span className={`chip ${plan.workload.pressure === 'high' ? 'chip-danger' : 'chip-primary'}`}>{plan.workload.pressure}</span></div>
            {plan.workload.warnings.map((w) => <div className="tiny" style={{ color: 'var(--warning)', marginTop: 6 }} key={w}>⚠️ {w}</div>)}
          </div>

          <div className="section-title">Time blocks</div>
          {plan.blocks.length === 0 ? (
            <EmptyState emoji="🗓️" title="No blocks yet" hint="Select tasks below and generate a suggestion." />
          ) : plan.blocks.map((b) => (
            <div className="card" key={b.id}>
              <div className="row-between">
                <div><div className="small bold">{b.title}</div>
                  <div className="tiny muted">{formatDate(b.start_at)} – {formatDate(b.end_at)}</div></div>
                <button className="btn btn-outline btn-sm" onClick={() => removeBlock(b.id)}>🗑️</button>
              </div>
            </div>
          ))}
        </>
      )}

      <div className="section-title">Select tasks</div>
      {items.length === 0 ? (
        <div className="card small muted">No pending tasks yet.</div>
      ) : items.map((item) => (
        <div className="card" key={item.id}>
          <div className="row-between">
            <label className="row" style={{ gap: 8, flex: 1 }}>
              <input type="checkbox" checked={item.id in selected}
                     onChange={(e) => {
                       const next = { ...selected };
                       if (e.target.checked) next[item.id] = 30;
                       else delete next[item.id];
                       setSelected(next);
                     }} />
              <span className="small bold truncate">{item.title}</span>
            </label>
            {item.id in selected && (
              <input className="input" type="number" min={5} max={480} value={selected[item.id]}
                     onChange={(e) => setSelected({ ...selected, [item.id]: Number(e.target.value) })}
                     style={{ width: 80, textAlign: 'center' }} />
            )}
          </div>
        </div>
      ))}

      <button className="btn btn-block" onClick={suggest} disabled={busy || taskIds.length === 0}>
        {busy ? 'Working…' : '✨ Suggest a schedule'}
      </button>

      {error && <div className="card small" style={{ color: 'var(--danger)', marginTop: 12 }}>{error}</div>}

      {suggestion && (
        <>
          <div className="section-title">Suggested blocks (not saved yet)</div>
          {suggestion.blocks.map((b, i) => (
            <div className="card" key={i}>
              <div className="small bold">{b.title}</div>
              <div className="tiny muted">{formatDate(b.start_at)} – {formatDate(b.end_at)} ({b.duration_minutes}m)</div>
              <div className="tiny" style={{ marginTop: 4 }}>💡 {b.reason}</div>
            </div>
          ))}
          {suggestion.unscheduled.map((u) => (
            <div className="card" key={u.item_id}>
              <div className="small">⚠️ {u.title}: {u.reason}</div>
            </div>
          ))}
          <button className="btn btn-block" style={{ marginTop: 12 }} onClick={apply} disabled={busy}>
            ✅ Confirm and save plan
          </button>
        </>
      )}
    </div>
  );
}
