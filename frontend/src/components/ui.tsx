import type { ReactNode } from 'react';
import type { ItemPriority, ItemStatus } from '@/types';

export function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div className="modal" onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div className="modal-title">{title}</div>
          <button className="icon-btn" onClick={onClose} aria-label="Close">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Loading() {
  return (
    <div className="loading" role="status" aria-label="Loading">
      <div className="spinner" />
    </div>
  );
}

export function EmptyState({ emoji, title, hint, action }: {
  emoji: string;
  title: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="emoji">{emoji}</div>
      <h3>{title}</h3>
      {hint && <p className="small">{hint}</p>}
      {action && <div style={{ marginTop: 18 }}>{action}</div>}
    </div>
  );
}

export function PriorityChip({ priority }: { priority: ItemPriority }) {
  const map: Record<ItemPriority, { cls: string; label: string; dot: string }> = {
    low: { cls: 'chip-success', label: 'Low', dot: '🟢' },
    medium: { cls: 'chip-warning', label: 'Medium', dot: '🟡' },
    high: { cls: 'chip', label: 'High', dot: '🟠' },
    urgent: { cls: 'chip-danger', label: 'Urgent', dot: '🔴' },
  };
  const m = map[priority];
  return <span className={`chip ${m.cls}`}>{m.dot} {m.label}</span>;
}

export function StatusChip({ status }: { status: ItemStatus }) {
  const map: Record<ItemStatus, { cls: string; label: string; icon: string }> = {
    pending: { cls: 'chip', label: 'Pending', icon: '⏳' },
    in_progress: { cls: 'chip-primary', label: 'In progress', icon: '🔄' },
    completed: { cls: 'chip-success', label: 'Done', icon: '✅' },
    cancelled: { cls: 'chip-danger', label: 'Cancelled', icon: '🚫' },
  };
  const m = map[status];
  return <span className={`chip ${m.cls}`}>{m.icon} {m.label}</span>;
}

export function TypeIcon({ type }: { type: string }) {
  const icons: Record<string, string> = { event: '📅', assignment: '📚', exam: '📝', task: '✅' };
  return <span>{icons[type] ?? '📌'}</span>;
}

export function fileIcon(ext: string): string {
  const e = ext.toLowerCase();
  if (['pdf'].includes(e)) return 'PDF';
  if (['docx', 'doc'].includes(e)) return 'DOC';
  if (['xlsx', 'xls', 'csv'].includes(e)) return 'XLS';
  if (['pptx', 'ppt'].includes(e)) return 'PPT';
  if (['png', 'jpg', 'jpeg', 'webp'].includes(e)) return 'IMG';
  if (['txt', 'md'].includes(e)) return 'TXT';
  return 'FILE';
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function formatDate(iso: string | null, opts?: Intl.DateTimeFormatOptions): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, opts ?? { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}
