import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { DeadlineAnalysis, DeadlineSettings, ItemType } from '@/types';
import { EmptyState, formatDate } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

const ICON: Record<string, string> = { critical: '🔴', warning: '🟠', info: '🔵' };
const TYPES: ItemType[] = ['assignment', 'exam', 'task', 'event'];

export function DeadlinesView() {
  const { showToast } = useApp();
  const [analysis, setAnalysis] = useState<DeadlineAnalysis | null>(null);
  const [settings, setSettings] = useState<DeadlineSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [a, s] = await Promise.all([api.getDeadlineAnalysis(), api.getDeadlineSettings()]);
      setAnalysis(a);
      setSettings(s);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load deadlines');
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function dismiss(id: string) {
    try {
      await api.dismissDeadlineWarning(id);
      showToast('Warning dismissed');
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function patch(body: Partial<DeadlineSettings>) {
    try {
      const updated = await api.updateDeadlineSettings(body);
      setSettings(updated);
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  if (loading && !analysis) return <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>;

  if (error) {
    return (
      <div className="empty">
        <div className="emoji">⚠️</div>
        <h3>Couldn't load deadlines</h3>
        <p className="small muted">{error}</p>
        <button className="btn" style={{ marginTop: 16 }} onClick={() => void load()}>🔄 Try again</button>
      </div>
    );
  }

  return (
    <div>
      <div className="page-title">Deadlines</div>
      <div className="page-sub">A quiet check on what needs attention.</div>

      {analysis && (
        <>
          <div className="date-hero">
            <p style={{ opacity: .85, fontSize: 12, fontWeight: 700, textTransform: 'uppercase' }}>Overview</p>
            <h2>{analysis.overdue + analysis.upcoming + analysis.clusters} signals</h2>
            <p>Overdue {analysis.overdue} • Upcoming {analysis.upcoming} • Clusters {analysis.clusters}</p>
          </div>

          <div className="section-title">Warnings</div>
          {analysis.warnings.length === 0 ? (
            <EmptyState emoji="✅" title="All clear" hint="No deadlines need attention right now." />
          ) : analysis.warnings.map((w) => (
            <div className="card" key={w.id}>
              <div className="row" style={{ gap: 8 }}>
                <span>{ICON[w.severity] ?? '⚪'}</span>
                <div className="grow" style={{ minWidth: 0 }}>
                  <div className="small bold">{w.title}</div>
                  <div className="tiny muted">
                    {w.kind} {w.due_at ? `• ${formatDate(w.due_at)}` : ''}
                  </div>
                </div>
              </div>
              <div className="small" style={{ marginTop: 8 }}>{w.message}</div>
              {w.suggestions.length > 0 && (
                <div className="small muted" style={{ marginTop: 6 }}>
                  💡 {w.suggestions[0]}
                </div>
              )}
              <button className="btn btn-outline btn-sm" style={{ marginTop: 10 }} onClick={() => dismiss(w.id)}>
                🙈 Dismiss
              </button>
            </div>
          ))}
        </>
      )}

      {settings && (
        <>
          <div className="section-title">Warning thresholds</div>
          <div className="card">
            <div className="row-between" style={{ marginBottom: 12 }}>
              <div className="small bold">Enable deadline warnings</div>
              <button className={`switch ${settings.enabled ? 'on' : ''}`} onClick={() => patch({ enabled: !settings.enabled })} />
            </div>
            {TYPES.map((t) => (
              <div className="row-between" key={t} style={{ padding: '6px 0' }}>
                <span className="small">{t}</span>
                <input className="input" type="number" min={1} max={720}
                  style={{ width: 80, textAlign: 'center' }}
                  value={settings.upcoming_hours[t] ?? 24}
                  onChange={(e) => patch({
                    upcoming_hours: { ...settings.upcoming_hours, [t]: Math.max(1, Number(e.target.value)) },
                  })} />
              </div>
            ))}
            <p className="tiny muted" style={{ marginTop: 8 }}>
              Hours before the deadline when a warning appears. Warnings never change your events.
            </p>
          </div>
        </>
      )}
    </div>
  );
}
