import { useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { CalendarItem } from '@/types';
import { formatDate, Modal } from './ui';

export function FocusItemPicker({
  onClose,
  onSelect,
}: {
  onClose: () => void;
  onSelect: (itemId: string) => void;
}) {
  const [search, setSearch] = useState('');
  const [items, setItems] = useState<CalendarItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setLoading(true);
      try {
        const params: Record<string, string> = {};
        if (search.trim()) params.search = search.trim();
        const data = await api.listItems(params);
        if (!cancelled) setItems(data);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 200);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [search]);

  return (
    <Modal title="Choose a focus item" onClose={onClose}>
      <input className="input" placeholder="🔍 Search assignments and tasks…"
             value={search} onChange={(e) => setSearch(e.target.value)} />
      <div style={{ marginTop: 12 }}>
        {loading && <div className="center"><div className="spinner" style={{ margin: '20px auto' }} /></div>}
        {!loading && items.length === 0 && (
          <div className="card small muted">No items found.</div>
        )}
        {items.map((item) => (
          <button className="card card-hover" key={item.id} style={{ width: '100%', textAlign: 'left' }}
                  onClick={() => { onSelect(item.id); onClose(); }}>
            <div className="row" style={{ gap: 8 }}>
              <span>{item.item_type === 'assignment' ? '📚' : item.item_type === 'exam' ? '📝' : item.item_type === 'task' ? '✅' : '📅'}</span>
              <div className="grow" style={{ minWidth: 0 }}>
                <div className="small bold truncate">{item.title}</div>
                <div className="tiny muted">{formatDate(item.due_at ?? item.start_at)}</div>
              </div>
            </div>
          </button>
        ))}
      </div>
    </Modal>
  );
}
