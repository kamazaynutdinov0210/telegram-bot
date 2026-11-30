import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { CalendarItem, ItemPriority, ItemStatus } from '@/types';
import { Modal, formatDate, StatusChip } from './ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

const PRIORITIES: ItemPriority[] = ['low', 'medium', 'high', 'urgent'];
const STATUSES: ItemStatus[] = ['pending', 'in_progress', 'completed', 'cancelled'];

export function SeriesManager({
  seriesId,
  onClose,
  onChanged,
}: {
  seriesId: string;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { showToast } = useApp();
  const [items, setItems] = useState<CalendarItem[]>([]);
  const [draft, setDraft] = useState({ title: '', priority: 'medium' as ItemPriority, status: 'pending' as ItemStatus });
  const [editingStep, setEditingStep] = useState<string | null>(null);
  const [stepTitle, setStepTitle] = useState('');

  const load = useCallback(async () => {
    try {
      const data = await api.getSeries(seriesId);
      setItems(data);
      if (data[0]) {
        setDraft({ title: data[0].title, priority: data[0].priority, status: data[0].status });
      }
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load series');
    }
  }, [seriesId]);

  useEffect(() => { void load(); }, [load]);

  async function saveSeries() {
    try {
      await api.updateSeries(seriesId, draft);
      showToast('Series updated');
      await load();
      onChanged();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function saveOccurrence(id: string) {
    try {
      await api.updateOccurrence(id, { title: stepTitle });
      setEditingStep(null);
      showToast('Occurrence updated');
      await load();
      onChanged();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function cancelOccurrence(id: string) {
    try {
      await api.cancelOccurrence(id);
      showToast('Occurrence cancelled');
      await load();
      onChanged();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function removeSeries() {
    if (!window.confirm('Delete the entire series and all its attachments?')) return;
    try {
      await api.deleteSeries(seriesId);
      showToast('Series deleted');
      onChanged();
      onClose();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  return (
    <Modal title="Recurring series" onClose={onClose}>
      {items.length === 0 ? (
        <div className="center"><div className="spinner" style={{ margin: '30px auto' }} /></div>
      ) : (
        <>
          <div className="card">
            <div className="small bold">{items[0].recurrence_rule ?? 'Recurring series'}</div>
            <div className="tiny muted">{items.length} occurrence{items.length === 1 ? '' : 's'}</div>
          </div>

          <div className="section-title">All occurrences</div>
          {items.map((item) => (
            <div className="card" key={item.id}>
              <div className="row-between">
                <div className="grow" style={{ minWidth: 0 }}>
                  {editingStep === item.id ? (
                    <div className="row">
                      <input className="input grow" value={stepTitle} onChange={(e) => setStepTitle(e.target.value)} />
                      <button className="btn btn-sm" onClick={() => saveOccurrence(item.id)}>Save</button>
                    </div>
                  ) : (
                    <div className="small bold truncate">{item.title}</div>
                  )}
                  <div className="tiny muted">
                    {formatDate(item.start_at ?? item.due_at)}
                    {item.is_exception ? ' • modified' : ''}
                  </div>
                </div>
                <StatusChip status={item.status} />
              </div>
              <div className="event-actions">
                <button className="btn btn-ghost btn-sm" onClick={() => { setEditingStep(item.id); setStepTitle(item.title); }}>✏️ Edit one</button>
                {item.status !== 'cancelled' && (
                  <button className="btn btn-outline btn-sm" onClick={() => cancelOccurrence(item.id)}>🚫 Cancel one</button>
                )}
              </div>
            </div>
          ))}

          <div className="section-title">Edit every occurrence</div>
          <div className="card">
            <input className="input" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
            <div className="row wrap" style={{ marginTop: 10 }}>
              {PRIORITIES.map((p) => (
                <button key={p} className={`chip ${draft.priority === p ? 'chip-primary' : ''}`}
                        onClick={() => setDraft({ ...draft, priority: p })}>{p}</button>
              ))}
            </div>
            <div className="row wrap" style={{ marginTop: 8 }}>
              {STATUSES.map((s) => (
                <button key={s} className={`chip ${draft.status === s ? 'chip-primary' : ''}`}
                        onClick={() => setDraft({ ...draft, status: s })}>{s.replace('_', ' ')}</button>
              ))}
            </div>
            <button className="btn btn-block" style={{ marginTop: 14 }} onClick={saveSeries}>Apply to series</button>
          </div>

          <button className="btn btn-block btn-danger" onClick={removeSeries}>🗑️ Delete entire series</button>
        </>
      )}
    </Modal>
  );
}
