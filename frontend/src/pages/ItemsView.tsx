import { useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { CalendarItem, ItemType } from '@/types';
import { EventCard } from '@/components/EventCard';
import { EmptyState } from '@/components/ui';

const FILTERS: { key: string; label: string; type?: ItemType }[] = [
  { key: 'all', label: 'All' },
  { key: 'assignment', label: '📚 Assignments', type: 'assignment' },
  { key: 'exam', label: '📝 Exams', type: 'exam' },
  { key: 'task', label: '✅ Tasks', type: 'task' },
  { key: 'event', label: '📅 Events', type: 'event' },
];

export function ItemsView({
  onEdit,
  onAttach,
  onWorkspace,
  onSeries,
  onExamPrep,
  refreshKey,
}: {
  onEdit: (item: CalendarItem) => void;
  onAttach: (item: CalendarItem) => void;
  onWorkspace: (item: CalendarItem) => void;
  onSeries: (item: CalendarItem) => void;
  onExamPrep: (item: CalendarItem) => void;
  refreshKey: number;
}) {
  const [filter, setFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [items, setItems] = useState<CalendarItem[]>([]);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const type = FILTERS.find((f) => f.key === filter)?.type;
      const params: Record<string, string> = {};
      if (type) params.item_type = type;
      if (search.trim()) params.search = search.trim();
      setItems(await api.listItems(params));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [filter, refreshKey]);
  useEffect(() => {
    const t = window.setTimeout(() => void load(), 250);
    return () => window.clearTimeout(t);
  }, [search]);

  return (
    <div>
      <div className="page-title">My items</div>
      <div className="page-sub">Every assignment, exam, task, and event in one place.</div>

      <input className="input" placeholder="🔍 Search items…" value={search} onChange={(e) => setSearch(e.target.value)} style={{ marginBottom: 12 }} />

      <div className="row wrap" style={{ marginBottom: 16 }}>
        {FILTERS.map((f) => (
          <button key={f.key} className={`chip ${filter === f.key ? 'chip-primary' : ''}`} onClick={() => setFilter(f.key)}>{f.label}</button>
        ))}
      </div>

      {loading ? (
        <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>
      ) : items.length === 0 ? (
        <EmptyState emoji="📋" title="No items found" hint="Try a different filter or create something new with +." />
      ) : (
        items.map((item) => (
          <EventCard key={item.id} item={item} onEdit={onEdit} onAttach={onAttach} onWorkspace={onWorkspace} onSeries={onSeries} onExamPrep={onExamPrep} onChanged={load} />
        ))
      )}
    </div>
  );
}
