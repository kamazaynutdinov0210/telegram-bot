import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { SearchResponse } from '@/types';
import { EmptyState, formatDate } from '@/components/ui';
import { useApp } from '@/context/AppContext';

export function SearchView({ onOpenItem }: { onOpenItem: (id: string) => void }) {
  const { showToast } = useApp();
  const [query, setQuery] = useState('');
  const [entity, setEntity] = useState('all');
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');
  const [data, setData] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async (q: string) => {
    if (q.trim().length < 2) { setData(null); return; }
    setLoading(true);
    setError(null);
    try {
      const filters: Record<string, string> = {};
      if (entity !== 'all') filters.entity = entity;
      if (status) filters.status = status;
      if (priority) filters.priority = priority;
      setData(await api.search(q.trim(), filters));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Search failed');
    } finally { setLoading(false); }
  }, [entity, status, priority]);

  useEffect(() => {
    const timer = window.setTimeout(() => { void run(query); }, 250);
    return () => window.clearTimeout(timer);
  }, [query, run]);

  return (
    <div>
      <div className="page-title">Search</div>
      <div className="page-sub">Find anything across items, files and notes.</div>

      <input className="input" placeholder="🔍 Type at least 2 characters…"
             value={query} onChange={(e) => setQuery(e.target.value)} autoFocus />

      <div className="row wrap" style={{ marginTop: 10 }}>
        {['all', 'item', 'attachment'].map((e) => (
          <button key={e} className={`chip ${entity === e ? 'chip-primary' : ''}`}
                  onClick={() => setEntity(e)}>{e === 'all' ? 'All' : e === 'item' ? 'Items' : 'Files'}</button>
        ))}
        <select className="select" style={{ width: 130 }} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Any status</option>
          <option value="pending">Pending</option>
          <option value="in_progress">In progress</option>
          <option value="completed">Completed</option>
        </select>
        <select className="select" style={{ width: 120 }} value={priority} onChange={(e) => setPriority(e.target.value)}>
          <option value="">Any priority</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="urgent">Urgent</option>
        </select>
      </div>

      {data && data.history.length > 0 && (
        <div className="row wrap" style={{ marginTop: 12 }}>
          {data.history.slice(0, 5).map((h) => (
            <button key={h} className="chip" onClick={() => setQuery(h)}>🕘 {h}</button>
          ))}
        </div>
      )}

      {loading && <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>}
      {error && (
        <div className="empty">
          <div className="emoji">⚠️</div><h3>Search failed</h3>
          <p className="small muted">{error}</p>
          <button className="btn" style={{ marginTop: 12 }} onClick={() => run(query)}>🔄 Try again</button>
        </div>
      )}
      {!loading && !error && data && (
        <>
          <div className="section-title">Results ({data.total})</div>
          {data.results.length === 0 ? (
            <EmptyState emoji="🔍" title="No matches" hint="Try a different word or remove filters." />
          ) : data.results.map((r) => (
            <div className="card" key={`${r.entity}-${r.id}`}>
              <div className="row" style={{ gap: 8 }}>
                <span>{r.entity === 'attachment' ? '📎' : r.type === 'exam' ? '📝' : r.type === 'task' ? '✅' : r.type === 'assignment' ? '📚' : '📅'}</span>
                <div className="grow" style={{ minWidth: 0 }}>
                  <div className="small bold truncate">{r.title}</div>
                  <div className="tiny muted">{r.date ? formatDate(r.date) : r.type ?? ''} {r.status ? `• ${r.status}` : ''}</div>
                  {r.snippet && <div className="tiny muted truncate" style={{ marginTop: 4 }}>{r.snippet}</div>}
                </div>
                {r.entity === 'item' && (
                  <button className="btn btn-sm" onClick={() => { onOpenItem(r.id); showToast('Opening workspace'); }}>Open</button>
                )}
              </div>
            </div>
          ))}
        </>
      )}
    </div>
  );
}
