import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { BackupRecord, RestorePreview } from '@/types';
import { EmptyState, formatDate } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

function size(bytes: number): string {
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

export function BackupView() {
  const { showToast } = useApp();
  const [backups, setBackups] = useState<BackupRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<RestorePreview | null>(null);
  const [strategy, setStrategy] = useState<'skip' | 'overwrite'>('skip');
  const [confirm, setConfirm] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setBackups((await api.listBackups()).backups);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load backups');
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function exportNow() {
    setBusy(true);
    try {
      await api.exportBackup();
      showToast('Backup created');
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Export failed');
    } finally { setBusy(false); }
  }

  async function remove(id: string) {
    if (!window.confirm('Delete this backup permanently?')) return;
    try {
      await api.deleteBackup(id);
      await load();
      showToast('Backup deleted');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function inspect() {
    if (!file) return;
    try {
      setPreview(await api.previewRestore(file));
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Invalid archive');
    }
  }

  async function restore() {
    if (!file || !confirm) return;
    setBusy(true);
    try {
      const result = await api.applyRestore(file, strategy, true);
      showToast(`Restored ${result.items} items and ${result.attachments} files`);
      setPreview(null);
      setFile(null);
      setConfirm(false);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Restore failed');
    } finally { setBusy(false); }
  }

  return (
    <div>
      <div className="page-title">Backup &amp; restore</div>
      <div className="page-sub">Your data stays yours — export it anytime.</div>

      <button className="btn btn-block" onClick={exportNow} disabled={busy}>
        {busy ? 'Creating…' : '📦 Create backup'}
      </button>

      <div className="section-title">Saved backups</div>
      {loading ? <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div> : backups.length === 0 ? (
        <EmptyState emoji="📦" title="No backups yet" hint="Create one to protect your data." />
      ) : backups.map((b) => (
        <div className="card" key={b.id}>
          <div className="row-between">
            <div>
              <div className="small bold">{formatDate(b.created_at)}</div>
              <div className="tiny muted">
                {size(b.size_bytes)} • {b.details.items ?? 0} items • {b.details.attachments ?? 0} files
              </div>
            </div>
            <span className="chip">ZIP</span>
          </div>
          <div className="row" style={{ gap: 8, marginTop: 10 }}>
            <a className="btn btn-sm" href={b.download_url.startsWith('http') ? b.download_url : `${import.meta.env.VITE_API_URL || ''}${b.download_url}`}>
              ⬇️ Download
            </a>
            <button className="btn btn-outline btn-sm" onClick={() => remove(b.id)}>🗑️ Delete</button>
          </div>
        </div>
      ))}

      <div className="section-title">Restore</div>
      <div className="card">
        <input className="input" type="file" accept=".zip" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setPreview(null); }} />
        <button className="btn btn-ghost btn-sm" style={{ marginTop: 10 }} onClick={inspect} disabled={!file}>🔍 Preview contents</button>

        {preview && (
          <>
            <div className="card" style={{ marginTop: 12 }}>
              <div className="small bold">Archive summary</div>
              <div className="tiny muted">
                {preview.items} items • {preview.attachments} files • {preview.reminders} reminders
              </div>
              {preview.conflicts > 0 && (
                <div className="small" style={{ marginTop: 6, color: 'var(--warning)' }}>
                  ⚠️ {preview.conflicts} conflict(s) — choose a strategy below.
                </div>
              )}
            </div>
            <div className="row wrap" style={{ marginTop: 10 }}>
              {(['skip', 'overwrite'] as const).map((s) => (
                <button key={s} className={`chip ${strategy === s ? 'chip-primary' : ''}`} onClick={() => setStrategy(s)}>
                  {s === 'skip' ? 'Skip conflicts' : 'Overwrite conflicts'}
                </button>
              ))}
            </div>
            <label className="row" style={{ gap: 8, marginTop: 12 }}>
              <input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
              <span className="small">I understand this will import data into my account</span>
            </label>
            <button className="btn btn-block" style={{ marginTop: 12 }} onClick={restore} disabled={!confirm || busy}>
              {busy ? 'Restoring…' : 'Restore backup'}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
