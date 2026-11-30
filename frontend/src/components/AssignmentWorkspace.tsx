import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { AssignmentWorkspace as Workspace, AttachmentPurpose } from '@/types';
import { fileIcon, formatBytes, formatDate, Modal, PriorityChip, StatusChip } from './ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

const PURPOSES: AttachmentPurpose[] = ['instructions', 'reference', 'draft', 'final'];
const PURPOSE_ICON: Record<AttachmentPurpose, string> = {
  instructions: '📖', reference: '🔎', draft: '✏️', final: '✅',
};

export function AssignmentWorkspaceView({
  itemId,
  onClose,
  onChanged,
}: {
  itemId: string;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { showToast } = useApp();
  const [ws, setWs] = useState<Workspace | null>(null);
  const [newStep, setNewStep] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setWs(await api.getWorkspace(itemId));
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load workspace');
    }
  }, [itemId]);

  useEffect(() => { void load(); }, [load]);

  async function changed() {
    await load();
    onChanged();
  }

  async function addStep() {
    if (!newStep.trim()) return;
    setBusy(true);
    try {
      await api.addChecklistItem(itemId, newStep.trim());
      setNewStep('');
      await changed();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    } finally { setBusy(false); }
  }

  async function toggle(stepId: string) {
    try {
      await api.toggleChecklistItem(itemId, stepId);
      await changed();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function remove(stepId: string) {
    try {
      await api.removeChecklistItem(itemId, stepId);
      await changed();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function setPurpose(attId: string, purpose: AttachmentPurpose) {
    try {
      await api.setAttachmentPurpose(attId, purpose);
      await changed();
      showToast('File purpose updated');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  return (
    <Modal title="Assignment workspace" onClose={onClose}>
      {!ws ? <div className="center"><div className="spinner" style={{ margin: '30px auto' }} /></div> : (
        <>
          <div className="card">
            <div className="row wrap" style={{ gap: 6 }}>
              <PriorityChip priority={ws.priority} />
              <StatusChip status={ws.status} />
              {ws.course_name && <span className="chip chip-primary">{ws.course_name}</span>}
            </div>
            <div className="event-meta">
              {ws.release_at && <span>Released: {formatDate(ws.release_at)}</span>}
              {ws.due_at && <span>Due: {formatDate(ws.due_at)}</span>}
            </div>
            {ws.description && <div className="event-desc">{ws.description}</div>}
            {ws.notes && (
              <div className="card" style={{ marginTop: 12, marginBottom: 0 }}>
                <div className="small bold">📝 Notes</div>
                <div className="small muted" style={{ marginTop: 6, whiteSpace: 'pre-wrap' }}>{ws.notes}</div>
              </div>
            )}
            {ws.submission_link && (
              <a className="btn btn-ghost btn-sm" style={{ marginTop: 10 }}
                 href={ws.submission_link} target="_blank" rel="noreferrer">🔗 Submission link</a>
            )}
          </div>

          <div className="section-title">Progress ({ws.progress.done}/{ws.progress.total})</div>
          <div className="card">
            <div style={{ height: 8, borderRadius: 99, background: 'var(--surface-3)', overflow: 'hidden', marginBottom: 12 }}>
              <div style={{ width: `${ws.progress.percent}%`, height: '100%', background: 'var(--primary)' }} />
            </div>
            {ws.checklist.map((step) => (
              <div className="row" key={step.id} style={{ padding: '6px 0' }}>
                <input type="checkbox" checked={step.done} onChange={() => toggle(step.id)} />
                <span className={`grow small ${step.done ? 'muted' : ''}`}
                      style={step.done ? { textDecoration: 'line-through' } : undefined}>{step.text}</span>
                <button className="btn btn-ghost btn-sm" onClick={() => remove(step.id)}>✕</button>
              </div>
            ))}
            <div className="row" style={{ marginTop: 8 }}>
              <input className="input grow" placeholder="Add a step…" value={newStep}
                     onChange={(e) => setNewStep(e.target.value)}
                     onKeyDown={(e) => { if (e.key === 'Enter') addStep(); }} />
              <button className="btn btn-sm" onClick={addStep} disabled={busy || !newStep.trim()}>Add</button>
            </div>
          </div>

          <div className="section-title">Files by purpose</div>
          {ws.files_by_purpose.length === 0 && <div className="card small muted">No files attached yet.</div>}
          {ws.files_by_purpose.map((group) => (
            <div className="card" key={group.purpose}>
              <div className="small bold" style={{ marginBottom: 8 }}>
                {PURPOSE_ICON[group.purpose]} {group.purpose}
              </div>
              {group.attachments.map((att) => (
                <div className="attach-row" key={att.id}>
                  <div className="file-icon">{fileIcon(att.file_extension)}</div>
                  <div className="grow truncate" style={{ minWidth: 0 }}>
                    <div className="small bold truncate">{att.display_name}</div>
                    <div className="tiny muted">{formatBytes(att.size_bytes)}</div>
                    <select className="select" style={{ marginTop: 4, padding: '4px 6px', fontSize: 11 }}
                            value={att.purpose ?? 'reference'}
                            onChange={(e) => setPurpose(att.id, e.target.value as AttachmentPurpose)}>
                      {PURPOSES.map((p) => <option key={p} value={p}>{p}</option>)}
                    </select>
                  </div>
                  <a className="btn btn-sm" href={att.download_url.startsWith('http') ? att.download_url : `${import.meta.env.VITE_API_URL || ''}${att.download_url}`}
                     target="_blank" rel="noreferrer">↓</a>
                </div>
              ))}
            </div>
          ))}
        </>
      )}
    </Modal>
  );
}
