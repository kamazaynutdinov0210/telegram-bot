import { useState } from 'react';
import { api } from '@/api/client';
import { useApp } from '@/context/AppContext';
import type { CalendarItem } from '@/types';
import { formatBytes, formatDate, fileIcon, PriorityChip, StatusChip, TypeIcon } from './ui';
import { haptic, notify } from '@/telegram';

export function EventCard({
  item,
  onEdit,
  onChanged,
  onAttach,
  onWorkspace,
  onSeries,
  onExamPrep,
}: {
  item: CalendarItem;
  onEdit?: (item: CalendarItem) => void;
  onChanged: () => void;
  onAttach?: (item: CalendarItem) => void;
  onWorkspace?: (item: CalendarItem) => void;
  onSeries?: (item: CalendarItem) => void;
  onExamPrep?: (item: CalendarItem) => void;
}) {
  const { showToast } = useApp();
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState(false);

  const when = item.due_at ?? item.start_at;
  const accent = `priority-${item.priority}`;

  async function complete() {
    setBusy(true);
    try {
      await api.completeItem(item.id);
      haptic('success');
      showToast('Marked as complete');
      onChanged();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm(`Delete "${item.title}"? Attached files will be removed.`)) return;
    setBusy(true);
    try {
      await api.deleteItem(item.id);
      showToast('Item deleted');
      onChanged();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card card-hover event-card">
      <div className={`event-accent ${accent}`} />
      <div className="row-between">
        <div className="row grow" style={{ minWidth: 0 }}>
          <span style={{ fontSize: 18 }}><TypeIcon type={item.item_type} /></span>
          <div className="grow" style={{ minWidth: 0 }}>
            <div className="event-title truncate">{item.title}</div>
            <div className="event-meta">
              <span>{formatDate(when)}</span>
              {item.all_day && <span>• All day</span>}
              {item.course_name && <span>• {item.course_name}</span>}
            </div>
          </div>
        </div>
      </div>

      <div className="row wrap" style={{ marginTop: 10 }}>
        <StatusChip status={item.status} />
        <PriorityChip priority={item.priority} />
        {item.attachments.length > 0 && (
          <span className="chip chip-primary event-attachments-chip">📎 {item.attachments.length}</span>
        )}
        {item.recurrence_rule && <span className="chip chip-primary">🔁 Repeats</span>}
        {item.is_occurrence && <span className="chip">Occurrence{item.is_exception ? ' *' : ''}</span>}
      </div>

      {item.description && <div className="event-desc">{item.description}</div>}

      {item.attachments.length > 0 && (
        <div className="attach-group">
          {item.attachments.slice(0, expanded ? undefined : 2).map((att) => (
            <div className="attach-row" key={att.id}>
              <div className="file-icon">{fileIcon(att.file_extension)}</div>
              <div className="grow truncate" style={{ minWidth: 0 }}>
                <div className="small bold truncate">{att.display_name}</div>
                <div className="tiny muted">{formatBytes(att.size_bytes)}</div>
              </div>
              <a className="btn btn-ghost btn-sm" href={att.download_url.startsWith('http') ? att.download_url : `${import.meta.env.VITE_API_URL || 'http://localhost:8000'}${att.download_url}`} target="_blank" rel="noreferrer">↓</a>
            </div>
          ))}
          {item.attachments.length > 2 && (
            <button className="small" style={{ color: 'var(--primary)', fontWeight: 700 }} onClick={() => setExpanded(!expanded)}>
              {expanded ? 'Show less' : `+${item.attachments.length - 2} more`}
            </button>
          )}
        </div>
      )}

      {(item.release_at || item.notes || (item.checklist?.length ?? 0) > 0) && (
        <div className="event-meta" style={{ marginTop: 8 }}>
          {item.release_at && <span>🔓 {formatDate(item.release_at, { dateStyle: 'medium' })}</span>}
          {(item.checklist?.length ?? 0) > 0 && (
            <span>☑️ {item.checklist.filter((s) => s.done).length}/{item.checklist.length}</span>
          )}
          {item.notes && <span className="truncate">📝 {item.notes}</span>}
        </div>
      )}
      {item.submission_link && (
        <a className="btn btn-ghost btn-sm" style={{ marginTop: 8 }}
           href={item.submission_link} target="_blank" rel="noreferrer">🔗 Submission link</a>
      )}

      <div className="event-actions">
        {item.status !== 'completed' && (
          <button className="btn btn-sm" disabled={busy} onClick={complete}>✅ Complete</button>
        )}
        {onWorkspace && (
          <button className="btn btn-ghost btn-sm" onClick={() => onWorkspace(item)}>📋 Workspace</button>
        )}
        {onSeries && (item.series_id || item.recurrence_rule) && (
          <button className="btn btn-ghost btn-sm" onClick={() => onSeries(item)}>🔁 Series</button>
        )}
        {onExamPrep && item.item_type === 'exam' && (
          <button className="btn btn-ghost btn-sm" onClick={() => onExamPrep(item)}>📝 Exam prep</button>
        )}
        {onEdit && <button className="btn btn-ghost btn-sm" onClick={() => onEdit(item)}>✏️ Edit</button>}
        {onAttach && <button className="btn btn-ghost btn-sm" onClick={() => onAttach(item)}>📎 Attach</button>}
        <button className="btn btn-outline btn-sm" disabled={busy} onClick={remove}>🗑️</button>
      </div>
    </div>
  );
}
