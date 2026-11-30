import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { CalendarItem, FocusSession, FocusSettings } from '@/types';
import { EmptyState } from '@/components/ui';
import { FocusItemPicker } from '@/components/FocusItemPicker';
import { useApp } from '@/context/AppContext';
import { Icon } from '@/components/Icon';
import { haptic, notify } from '@/telegram';

function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}

export function FocusView() {
  const { showToast } = useApp();
  const [active, setActive] = useState<FocusSession | null>(null);
  const [settings, setSettings] = useState<FocusSettings | null>(null);
  const [history, setHistory] = useState<FocusSession[]>([]);
  const [items, setItems] = useState<CalendarItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const [picking, setPicking] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [a, s, h, i] = await Promise.all([
        api.getActiveFocus(),
        api.getFocusSettings(),
        api.getFocusHistory(),
        api.listItems(),
      ]);
      setActive(a);
      setSettings(s);
      setHistory(h);
      setItems(i.slice(0, 8));
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load focus data');
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    const id = window.setInterval(() => setTick((t) => t + 1), 1000);
    return () => window.clearInterval(id);
  }, []);

  async function action(id: string, act: 'pause' | 'resume' | 'finish' | 'cancel') {
    try {
      await api.focusAction(id, act);
      haptic(act === 'finish' ? 'success' : 'light');
      showToast(`Session ${act}ed`);
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function start(itemId?: string) {
    try {
      await api.startFocus(itemId ?? null);
      haptic('success');
      showToast('Focus session started');
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function patch(body: Partial<FocusSettings>) {
    try {
      setSettings(await api.updateFocusSettings(body));
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  if (loading && !active && !settings) return <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>;

  const shownElapsed = active
    ? active.elapsed_seconds + (active.status === 'active' ? tick : 0)
    : 0;
  const plannedSeconds = active ? Math.max(60, active.planned_minutes * 60) : 0;
  const remaining = active ? Math.max(0, plannedSeconds - shownElapsed) : 0;
  const progress = active ? Math.min(360, (shownElapsed / plannedSeconds) * 360) : 0;
  const weekStart = Date.now() - 7 * 86400000;
  const weeklyMinutes = history
    .filter((s) => s.status === 'completed' && new Date(s.started_at).getTime() >= weekStart)
    .reduce((sum, s) => sum + Math.round(s.elapsed_seconds / 60), 0);

  return (
    <div>
      <div className="hero-card">
        <div className="hero-eyebrow">Focus workspace</div>
        <div className="hero-title">Protect your attention.</div>
        <div className="hero-note">Sessions are private, deliberate and always under your control.</div>
        <div className="row wrap" style={{ gap: 6, marginTop: 12 }}>
          <span className="chip">{history.filter((s) => s.status === 'completed').length} completed sessions</span>
          <span className="chip">{weeklyMinutes}m this week</span>
        </div>
      </div>

      {active ? (
        <div className="card" style={{ textAlign: 'center' }}>
          <div className="timer-shell">
            <div className="timer-ring" style={{ ['--progress' as string]: `${progress}deg` }}>
              <div className="timer-face">
                <div className="timer-value">{clock(remaining)}</div>
                <div className="timer-label">{active.status === 'paused' ? 'Paused' : 'Remaining'}</div>
                <div className="timer-sub">{clock(shownElapsed)} elapsed · {active.planned_minutes}m session</div>
              </div>
            </div>
          </div>
          {active.item_title && <div className="small bold" style={{ marginTop: 12 }}>{active.item_title}</div>}
          <div className="row" style={{ justifyContent: 'center', gap: 8, marginTop: 14 }}>
            {active.status === 'active' ? (
              <button className="btn btn-ghost" onClick={() => action(active.id, 'pause')}><Icon name="pause" size={15} /> Pause</button>
            ) : (
              <button className="btn btn-ghost" onClick={() => action(active.id, 'resume')}><Icon name="play" size={15} /> Resume</button>
            )}
            <button className="btn" onClick={() => action(active.id, 'finish')}><Icon name="check" size={15} /> Finish</button>
          </div>
          <button className="small muted" style={{ marginTop: 10 }} onClick={() => action(active.id, 'cancel')}>Cancel session</button>
        </div>
      ) : (
        <EmptyState emoji="◎" title="No active session" hint="Pick an item below or start a general session." />
      )}

      {active?.item_notes && (
        <div className="card"><div className="small bold">📝 Notes</div>
          <div className="small muted" style={{ marginTop: 6, whiteSpace: 'pre-wrap' }}>{active.item_notes}</div></div>
      )}
      {active && active.files.length > 0 && (
        <div className="card">
          <div className="small bold">📎 Relevant files</div>
          {active.files.map((f) => (
            <a key={f.id} className="attach-row" href={f.download_url.startsWith('http') ? f.download_url : `${import.meta.env.VITE_API_URL || ''}${f.download_url}`}
               target="_blank" rel="noreferrer" style={{ marginTop: 6 }}>
              <span className="grow small">{f.display_name}</span><span className="tiny muted">📄</span>
            </a>
          ))}
        </div>
      )}

      {!active && (
        <>
          <div className="section-title">Start on an item</div>
          {items.length === 0 ? (
            <div className="card small muted">No items yet — start a general session.</div>
          ) : items.map((item) => (
            <button className="card card-hover" key={item.id} style={{ width: '100%', textAlign: 'left' }}
                    onClick={() => start(item.id)}>
              <span className="small bold">{item.title}</span>
              <span className="tiny muted" style={{ display: 'block', marginTop: 4 }}>{item.item_type}</span>
            </button>
          ))}
          <button className="btn btn-block btn-ghost" onClick={() => setPicking(true)}>🔍 Choose any item</button>
          <button className="btn btn-block btn-ghost" onClick={() => start()}>🎯 General session</button>
        </>
      )}

      {picking && (
        <FocusItemPicker
          onClose={() => setPicking(false)}
          onSelect={(itemId) => start(itemId)}
        />
      )}

      <div className="section-title">Session preferences</div>
      {settings && (
        <div className="card">
          <div className="row-between">
            <span className="small">Session length (min)</span>
            <input className="input" type="number" min={1} max={180} value={settings.session_minutes}
                   style={{ width: 80, textAlign: 'center' }}
                   onChange={(e) => patch({ session_minutes: Math.max(1, Number(e.target.value)) })} />
          </div>
          <div className="row-between" style={{ marginTop: 8 }}>
            <span className="small">Break length (min)</span>
            <input className="input" type="number" min={0} max={60} value={settings.break_minutes}
                   style={{ width: 80, textAlign: 'center' }}
                   onChange={(e) => patch({ break_minutes: Math.max(0, Number(e.target.value)) })} />
          </div>
          <div className="row-between" style={{ marginTop: 8 }}>
            <span className="small">Record completed sessions</span>
            <button className={`switch ${settings.record_completed ? 'on' : ''}`}
                    onClick={() => patch({ record_completed: !settings.record_completed })} />
          </div>
        </div>
      )}

      {history.length > 0 && (
        <>
          <div className="section-title">Recent sessions</div>
          {history.slice(0, 5).map((s) => (
            <div className="card" key={s.id}>
              <div className="row-between">
                <span className="small bold">{s.item_title ?? 'General session'}</span>
                <span className="chip">{clock(s.elapsed_seconds)}</span>
              </div>
              <div className="tiny muted">{s.status} • {new Date(s.started_at).toLocaleString()}</div>
            </div>
          ))}
        </>
      )}
    </div>
  );
}
