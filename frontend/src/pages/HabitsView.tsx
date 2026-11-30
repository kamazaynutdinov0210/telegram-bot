import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { Habit, HabitStats, Routine } from '@/types';
import { EmptyState, Modal } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

function localDate(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function HabitsView({ autoOpen = false, onIntentHandled }: {
  autoOpen?: boolean;
  onIntentHandled?: () => void;
} = {}) {
  const { showToast } = useApp();
  const [habits, setHabits] = useState<Habit[]>([]);
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState('');
  const [frequency, setFrequency] = useState<'daily' | 'weekly' | 'custom'>('daily');
  const [target, setTarget] = useState(1);
  const [stats, setStats] = useState<{ habit: Habit; data: HabitStats } | null>(null);
  const [routineName, setRoutineName] = useState('');
  const [addingRoutine, setAddingRoutine] = useState(false);

  const load = useCallback(async () => {
    try {
      const [h, r] = await Promise.all([api.listHabits(), api.listRoutines()]);
      setHabits(h);
      setRoutines(r);
    } catch (e) { notify(e instanceof Error ? e.message : 'Could not load habits'); }
  }, []);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (autoOpen) { setAdding(true); onIntentHandled?.(); }
  }, [autoOpen, onIntentHandled]);

  async function checkIn(habit: Habit, skipped = false) {
    try {
      await api.logHabit(habit.id, {
        log_date: localDate(),
        count: skipped ? 0 : Math.max(1, habit.target_count - habit.today_count),
        skipped,
      });
      await load();
      showToast(skipped ? 'Marked as rest day' : 'Checked in');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function openStats(habit: Habit) {
    try {
      setStats({ habit, data: await api.getHabitStats(habit.id) });
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function addHabit() {
    if (!name.trim()) return;
    try {
      await api.createHabit({ name: name.trim(), frequency_type: frequency, target_count: target });
      setName(''); setTarget(1); setAdding(false); await load(); showToast('Habit created');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function addRoutine() {
    if (!routineName.trim()) return;
    try {
      await api.createRoutine({ name: routineName.trim(), steps: [] });
      setRoutineName(''); setAddingRoutine(false); await load(); showToast('Routine created');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  return (
    <div>
      <div className="page-title">Habits</div>
      <div className="page-sub">Small, optional routines — no streaks pressure.</div>

      {habits.length === 0 ? (
        <EmptyState emoji="🌱" title="No habits yet" hint="Track something small and repeatable." />
      ) : habits.map((habit) => (
        <div className="card" key={habit.id}>
          <div className="row-between">
            <div className="row" style={{ gap: 8 }}>
              <span style={{ width: 5, height: 30, borderRadius: 4, background: `var(--cat-${habit.color}, var(--primary))` }} />
              <div>
                <div className="small bold">{habit.name}</div>
                <div className="tiny muted">
                  {habit.frequency_type} • {habit.today_count}/{habit.target_count} today • 🔥 {habit.streak}
                </div>
              </div>
            </div>
            <button className="btn btn-outline btn-sm" onClick={() => openStats(habit)}>📊</button>
          </div>
          <div className="event-actions">
            <button className="btn btn-sm" onClick={() => checkIn(habit)} disabled={habit.today_count >= habit.target_count}>
              ✅ Check in
            </button>
            <button className="btn btn-ghost btn-sm" onClick={() => checkIn(habit, true)}>☕ Rest day</button>
            <button className="btn btn-outline btn-sm" onClick={async () => { await api.deleteHabit(habit.id); await load(); }}>🗑️</button>
          </div>
        </div>
      ))}

      {adding ? (
        <div className="card">
          <input className="input" placeholder="Habit name" value={name} onChange={(e) => setName(e.target.value)} />
          <div className="field-row" style={{ marginTop: 8 }}>
            <select className="select" value={frequency} onChange={(e) => setFrequency(e.target.value as 'daily' | 'weekly' | 'custom')} aria-label="Frequency">
              <option value="daily">Daily</option><option value="weekly">Weekly</option><option value="custom">Custom</option>
            </select>
            <input className="input" type="number" min={1} max={100} value={target} onChange={(e) => setTarget(Math.max(1, Number(e.target.value)))} aria-label="Daily target" />
          </div>
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <button className="btn btn-sm" onClick={addHabit}>Save</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setAdding(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <button className="btn btn-ghost btn-block" onClick={() => setAdding(true)}>+ Add habit</button>
      )}

      <div className="section-title">Routines</div>
      {routines.length === 0 && <div className="card small muted">No routines yet.</div>}
      {routines.map((routine) => (
        <div className="card" key={routine.id}>
          <div className="row-between">
            <div className="small bold">{routine.name}</div>
            <button className="btn btn-outline btn-sm" onClick={async () => { await api.deleteRoutine(routine.id); await load(); }}>🗑️</button>
          </div>
          {routine.steps.map((step, i) => (
            <div className="tiny muted" key={i}>{i + 1}. {step.title} {step.minutes ? `(${step.minutes}m)` : ''}</div>
          ))}
        </div>
      ))}
      {addingRoutine ? (
        <div className="card">
          <input className="input" placeholder="Routine name" value={routineName} onChange={(e) => setRoutineName(e.target.value)} />
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <button className="btn btn-sm" onClick={addRoutine}>Save</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setAddingRoutine(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <button className="btn btn-ghost btn-block" onClick={() => setAddingRoutine(true)}>+ Add routine</button>
      )}

      {stats && (
        <Modal title={`${stats.habit.name} — stats`} onClose={() => setStats(null)}>
          <div className="card">
            <div className="row-between"><span className="small">30-day completion</span><span className="small bold">{stats.data.completion_rate_30d}%</span></div>
            <div className="row-between"><span className="small">Current streak</span><span className="small bold">{stats.data.current_streak} days</span></div>
            <div className="row-between"><span className="small">Longest streak</span><span className="small">{stats.data.longest_streak} days</span></div>
            <div className="row-between"><span className="small">Rest days</span><span className="small">{stats.data.skipped_days}</span></div>
          </div>
          <div className="section-title">Last 30 days</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {stats.data.heatmap.map((day) => (
              <div key={day.date} title={`${day.date}: ${day.count}${day.skipped ? ' (rest)' : ''}`}
                   style={{
                     width: 16, height: 16, borderRadius: 4,
                     background: day.skipped ? 'var(--surface-3)'
                       : day.count > 0 ? 'var(--success)' : 'var(--surface-2)',
                   }} />
            ))}
          </div>
        </Modal>
      )}
    </div>
  );
}
