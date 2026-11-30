import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { DeadlineRisk, InsightsSummary, Suggestion } from '@/types';
import { EmptyState, formatDate } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

const LEVEL: Record<string, string> = {
  low: '🟢', medium: '🟡', high: '🟠', critical: '🔴',
};

export function InsightsView() {
  const { showToast } = useApp();
  const [risks, setRisks] = useState<DeadlineRisk[]>([]);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [summary, setSummary] = useState<InsightsSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [r, s, u] = await Promise.all([
        api.getDeadlineRisks(), api.getSuggestions(), api.getInsightsSummary(),
      ]);
      setRisks(r);
      setSuggestions(s.suggestions);
      setSummary(u);
    } catch (e) { notify(e instanceof Error ? e.message : 'Could not load insights'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function dismiss(key: string) {
    try {
      await api.dismissSuggestion(key);
      setSuggestions((prev) => prev.filter((s) => s.key !== key));
      showToast('Suggestion dismissed');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  if (loading) return <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>;

  return (
    <div>
      <div className="page-title">Insights</div>
      <div className="page-sub">Transparent signals from your own data.</div>

      {summary && (
        <div className="date-hero">
          <p style={{ opacity: .85, fontSize: 12, fontWeight: 700, textTransform: 'uppercase' }}>This week</p>
          <h2>{summary.completed_this_week} completed</h2>
          <p>{summary.focus_minutes_this_week}m focused • {summary.habit_completions} habit check-ins • {summary.overdue_count} overdue</p>
        </div>
      )}

      <div className="section-title">Suggestions</div>
      {suggestions.length === 0 ? (
        <EmptyState emoji="✨" title="All clear" hint="No suggestions right now." />
      ) : suggestions.map((s) => (
        <div className="card" key={s.key}>
          <div className="row-between">
            <div><div className="small bold">{s.title}</div>
              <div className="tiny muted">{s.kind}</div></div>
            <button className="btn btn-outline btn-sm" onClick={() => dismiss(s.key)}>🙈 Dismiss</button>
          </div>
          <div className="small muted" style={{ marginTop: 6 }}>{s.message}</div>
        </div>
      ))}

      <div className="section-title">Deadline risk</div>
      {risks.length === 0 ? (
        <EmptyState emoji="✅" title="No deadline pressure" hint="Everything has comfortable runway." />
      ) : risks.map((r) => (
        <div className="card" key={r.item_id}>
          <div className="row-between">
            <span className="small bold">{r.title}</span>
            <span className="chip">{LEVEL[r.level]} {r.risk_score}</span>
          </div>
          <div className="tiny muted">{formatDate(r.due_at)}</div>
          <div className="small" style={{ marginTop: 6 }}>{r.explanation}</div>
        </div>
      ))}

      {summary && <p className="tiny muted center" style={{ marginTop: 16 }}>{summary.note}</p>}
    </div>
  );
}
