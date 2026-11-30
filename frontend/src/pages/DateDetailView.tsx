import { useCallback, useEffect, useState } from 'react';
import { api, attachmentPreviewUrl } from '@/api/client';
import type { CalendarItem, DateDetail } from '@/types';
import { EventCard } from '@/components/EventCard';
import {
  EmptyState,
  fileIcon,
  formatBytes,
  formatDate,
} from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { haptic, notify } from '@/telegram';

export function DateDetailView({
  date,
  onEdit,
  onAttach,
  onWorkspace,
  onSeries,
  onExamPrep,
  refreshKey,
}: {
  date: string;
  onEdit: (item: CalendarItem) => void;
  onAttach: (item: CalendarItem) => void;
  onWorkspace: (item: CalendarItem) => void;
  onSeries: (item: CalendarItem) => void;
  onExamPrep: (item: CalendarItem) => void;
  refreshKey: number;
}) {
  const { user, showToast } = useApp();
  const [detail, setDetail] = useState<DateDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [groupExpanded, setGroupExpanded] = useState<Record<string, boolean>>({});
  const [renaming, setRenaming] = useState<string | null>(null);
  const [newName, setNewName] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setDetail(await api.getDateDetail(date, user?.timezone));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load this date');
    } finally {
      setLoading(false);
    }
  }, [date, user?.timezone]);

  useEffect(() => { void load(); }, [load, refreshKey]);

  async function rename(attId: string) {
    if (!newName.trim()) return;
    try {
      await api.renameAttachment(attId, newName.trim());
      setRenaming(null);
      showToast('File renamed');
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function remove(attId: string) {
    if (!window.confirm('Remove this attachment?')) return;
    try {
      await api.deleteAttachment(attId);
      showToast('File removed');
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  if (loading && !detail) {
    return <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>;
  }

  if (error) {
    return (
      <div className="empty">
        <div className="emoji">⚠️</div>
        <h3>Couldn't load this date</h3>
        <p className="small muted">{error}</p>
        <button className="btn" style={{ marginTop: 16 }} onClick={() => void load()}>🔄 Try again</button>
      </div>
    );
  }

  if (!detail) return null;

  const titles = new Map(detail.items.map((i) => [i.id, i.title]));

  return (
    <div>
      <div className="date-hero">
        <p style={{ opacity: .85, fontSize: 12, fontWeight: 700, textTransform: 'uppercase', letterSpacing: .6 }}>Date detail</p>
        <h2>{new Date(`${date}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}</h2>
        <p>🌐 Timezone: {detail.timezone}</p>
        <div className="stat-grid">
          <div className="stat"><b>{detail.summary.events}</b><span>Events</span></div>
          <div className="stat"><b>{detail.summary.assignments}</b><span>Assignments</span></div>
          <div className="stat"><b>{detail.summary.exams + detail.summary.tasks}</b><span>Exams/Tasks</span></div>
          <div className="stat"><b>{detail.summary.total_attachments}</b><span>Files</span></div>
        </div>
      </div>

      {detail.reminders.length > 0 && (
        <>
          <div className="section-title">Reminders ({detail.reminders.length})</div>
          <div className="card">
            {detail.reminders.map((r) => (
              <div className="row" key={r.id} style={{ padding: '6px 0' }}>
                <span>🔔</span>
                <div className="grow truncate" style={{ minWidth: 0 }}>
                  <div className="small bold truncate">{titles.get(r.item_id) ?? 'Item'}</div>
                  <div className="tiny muted">{formatDate(r.remind_at)} • {r.status}</div>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      <div className="section-title">Schedule ({detail.summary.total})</div>
      {detail.items.length === 0 ? (
        <EmptyState emoji="🗓️" title="Nothing on this date" hint="Tap + to create an event or assignment." />
      ) : (
        detail.items.map((item) => (
          <EventCard key={item.id} item={item} onEdit={onEdit} onAttach={onAttach}
                     onWorkspace={onWorkspace} onSeries={onSeries} onExamPrep={onExamPrep} onChanged={() => void load()} />
        ))
      )}

      {detail.attachments_by_item.length > 0 && (
        <>
          <div className="section-title">Files by item ({detail.attachments_by_item.length})</div>
          {detail.attachments_by_item.map((group) => (
            <div className="card" key={group.item_id}>
              <div className="row-between" onClick={() => setGroupExpanded((g) => ({ ...g, [group.item_id]: !g[group.item_id] }))} style={{ cursor: 'pointer' }}>
                <div className="row grow" style={{ minWidth: 0 }}>
                  <span>{group.item_type === 'assignment' ? '📚' : group.item_type === 'exam' ? '📝' : group.item_type === 'task' ? '✅' : '📅'}</span>
                  <div className="grow truncate bold small">{group.item_title}</div>
                </div>
                <span className="chip chip-primary">{group.attachments.length} 📎</span>
              </div>
              {(groupExpanded[group.item_id] !== false) && (
                <div className="attach-group">
                  {group.attachments.map((att) => (
                    <div key={att.id}>
                      <div className="attach-row">
                        <div className="file-icon">{fileIcon(att.file_extension)}</div>
                        <div className="grow truncate" style={{ minWidth: 0 }}>
                          {renaming === att.id ? (
                            <div className="row">
                              <input className="input grow" value={newName} onChange={(e) => setNewName(e.target.value)} autoFocus />
                              <button className="btn btn-sm" onClick={() => rename(att.id)}>Save</button>
                            </div>
                          ) : (
                            <>
                              <div className="small bold truncate">{att.display_name}</div>
                              <div className="tiny muted">{formatBytes(att.size_bytes)}</div>
                            </>
                          )}
                        </div>
                        <button className="btn btn-ghost btn-sm" onClick={() => { setRenaming(att.id); setNewName(att.display_name); }}>✏️</button>
                        <button className="btn btn-outline btn-sm" onClick={() => remove(att.id)}>🗑️</button>
                      </div>
                      <div className="row" style={{ gap: 6, margin: '-4px 0 8px 44px' }}>
                        {att.previewable && (
                          <a className="btn btn-ghost btn-sm" href={attachmentPreviewUrl(att)} target="_blank" rel="noreferrer" onClick={() => haptic()}>👁️ Preview</a>
                        )}
                        <a className="btn btn-sm" href={att.download_url.startsWith('http') ? att.download_url : `${import.meta.env.VITE_API_URL || ''}${att.download_url}`} target="_blank" rel="noreferrer">⬇️ Download</a>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
