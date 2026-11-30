import { useCallback, useEffect, useState } from 'react';
import { api, attachmentDownloadUrl, attachmentPreviewUrl } from '@/api/client';
import type { Attachment, CalendarItem, Folder, StorageUsage } from '@/types';
import { EmptyState, Modal, fileIcon, formatBytes } from '@/components/ui';
import { Icon } from '@/components/Icon';
import { useApp } from '@/context/AppContext';
import { haptic, notify } from '@/telegram';

export function FilesView({
  refreshKey,
  autoOpen = false,
  onIntentHandled,
}: {
  refreshKey: number;
  autoOpen?: boolean;
  onIntentHandled?: () => void;
} = { refreshKey: 0 }) {
  const { showToast } = useApp();
  const [files, setFiles] = useState<Attachment[]>([]);
  const [folders, setFolders] = useState<Folder[]>([]);
  const [usage, setUsage] = useState<StorageUsage | null>(null);
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [newName, setNewName] = useState('');
  const [folderForm, setFolderForm] = useState(false);
  const [folderName, setFolderName] = useState('');
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadItems, setUploadItems] = useState<CalendarItem[]>([]);
  const [uploadItemId, setUploadItemId] = useState('');
  const [uploadFolderId, setUploadFolderId] = useState('');
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [allFiles, allFolders, storage] = await Promise.all([
        api.listAttachments(), api.listFolders().catch(() => []), api.getStorageUsage().catch(() => null),
      ]);
      setFiles(allFiles);
      setFolders(allFolders);
      setUsage(storage);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load your library');
    } finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load, refreshKey]);
  useEffect(() => {
    if (!autoOpen) return;
    setUploadOpen(true);
    void api.listItems().then((items) => setUploadItems(items)).catch(() => setUploadItems([]));
    onIntentHandled?.();
  }, [autoOpen, onIntentHandled]);

  async function rename(att: Attachment) {
    if (!newName.trim()) return;
    try {
      await api.renameAttachment(att.id, newName.trim());
      setRenaming(null); showToast('File renamed'); await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function remove(att: Attachment) {
    if (!window.confirm(`Remove "${att.display_name}"? This cannot be undone.`)) return;
    try {
      await api.deleteAttachment(att.id);
      showToast('File removed'); haptic('success'); await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function move(att: Attachment, folderId: string) {
    try {
      await api.moveAttachmentToFolder(att.id, folderId || null);
      showToast(folderId ? 'Moved to folder' : 'Moved to All files'); await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function createFolder() {
    if (!folderName.trim()) return;
    try {
      await api.createFolder({ name: folderName.trim() });
      setFolderName(''); setFolderForm(false); showToast('Folder created'); await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function deleteSelectedFolder() {
    const folder = folders.find((f) => f.id === selectedFolder);
    if (!folder || !window.confirm(`Delete empty folder "${folder.name}"?`)) return;
    try {
      await api.deleteFolder(folder.id);
      setSelectedFolder(null); showToast('Folder deleted'); await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function upload() {
    if (!uploadFile || !uploadItemId) return;
    setBusy(true);
    try {
      const created = await api.uploadAttachment(uploadItemId, uploadFile);
      if (uploadFolderId) {
        await api.moveAttachmentToFolder(created.id, uploadFolderId);
      }
      setUploadOpen(false); setUploadFile(null); setUploadItemId(''); setUploadFolderId('');
      showToast('File uploaded'); haptic('success'); await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Upload failed'); }
    finally { setBusy(false); }
  }

  const visible = files
    .filter((f) => (selectedFolder ? f.folder_id === selectedFolder : true))
    .filter((f) => !search.trim() || f.display_name.toLowerCase().includes(search.trim().toLowerCase()));
  const percent = usage && usage.quota_bytes > 0 ? Math.min(100, (usage.used_bytes / usage.quota_bytes) * 100) : 0;

  return (
    <div>
      <div className="hero-card">
        <div className="hero-eyebrow">Library</div>
        <div className="hero-title">Everything in its place.</div>
        <div className="hero-note">Private files, notes and folders — always owned by you.</div>
        <div className="row" style={{ gap: 8, marginTop: 14 }}>
          <button className="btn btn-sm" onClick={() => { setUploadOpen(true); void api.listItems().then(setUploadItems).catch(() => setUploadItems([])); }}>
            <Icon name="upload" size={15} /> Upload file
          </button>
          <button className="btn btn-ghost btn-sm" onClick={() => setFolderForm(true)}><Icon name="folder" size={15} /> New folder</button>
        </div>
      </div>

      <div className="card">
        <div className="row-between">
          <span className="small bold">Storage</span>
          <span className="tiny">{usage ? `${formatBytes(usage.used_bytes)} of ${formatBytes(usage.quota_bytes)}` : '—'}</span>
        </div>
        <div className="storage-bar"><span style={{ width: `${percent}%` }} /></div>
        <div className="tiny muted" style={{ marginTop: 6 }}>
          {usage ? `${usage.file_count} active file${usage.file_count === 1 ? '' : 's'} · ${formatBytes(usage.free_bytes)} available` : 'Storage summary unavailable.'}
        </div>
      </div>

      <div className="section-head"><div className="section-title">Folders</div></div>
      <div className="folder-strip">
        <button className={`folder-chip ${selectedFolder === null ? 'active' : ''}`} onClick={() => setSelectedFolder(null)}>
          <Icon name="library" size={14} /> All files
        </button>
        {folders.map((folder) => (
          <button className={`folder-chip ${selectedFolder === folder.id ? 'active' : ''}`} key={folder.id} onClick={() => setSelectedFolder(folder.id)}>
            <Icon name="folder" size={14} /> {folder.name} <span className="tiny">{folder.attachment_count}</span>
          </button>
        ))}
      </div>
      {folderForm && (
        <div className="card">
          <input className="input" placeholder="Folder name" value={folderName} onChange={(e) => setFolderName(e.target.value)} autoFocus />
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <button className="btn btn-sm" onClick={createFolder}>Create</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setFolderForm(false)}>Cancel</button>
          </div>
        </div>
      )}
      {selectedFolder && (
        <div className="banner" style={{ marginTop: 6 }}>
          <Icon name="folder" size={16} />
          <span className="grow">{folders.find((f) => f.id === selectedFolder)?.name}</span>
          <button className="text-link" onClick={deleteSelectedFolder}>Delete empty folder</button>
        </div>
      )}

      <div className="section-head"><div className="section-title">Files</div></div>
      <input className="input" placeholder="Search files…" value={search} onChange={(e) => setSearch(e.target.value)} style={{ marginBottom: 12 }} />

      {loading ? (
        <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>
      ) : visible.length === 0 ? (
        <EmptyState emoji="▤" title="No files here" hint="Attach a document to any event or assignment, then organize it into a folder." />
      ) : (
        visible.map((att) => (
          <div className="card" key={att.id}>
            <div className="row">
              <div className="file-icon" style={{ width: 42, height: 42, fontSize: 13 }}>{fileIcon(att.file_extension)}</div>
              <div className="grow" style={{ minWidth: 0 }}>
                {renaming === att.id ? (
                  <div className="row">
                    <input className="input grow" value={newName} onChange={(e) => setNewName(e.target.value)} autoFocus />
                    <button className="btn btn-sm" onClick={() => rename(att)}>Save</button>
                  </div>
                ) : (
                  <>
                    <div className="small bold truncate">{att.display_name}</div>
                    <div className="tiny muted">{formatBytes(att.size_bytes)} · {new Date(att.created_at).toLocaleDateString()}</div>
                  </>
                )}
              </div>
            </div>
            <div className="field" style={{ marginTop: 12 }}>
              <label className="label" htmlFor={`move-${att.id}`}>Folder</label>
              <select id={`move-${att.id}`} className="select" value={att.folder_id ?? ''} onChange={(e) => void move(att, e.target.value)}>
                <option value="">All files</option>
                {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
            </div>
            <div className="event-actions">
              {att.previewable && <a className="btn btn-ghost btn-sm" href={attachmentPreviewUrl(att)} target="_blank" rel="noreferrer">Preview</a>}
              <a className="btn btn-sm" href={attachmentDownloadUrl(att)} target="_blank" rel="noreferrer">Download</a>
              <button className="btn btn-outline btn-sm" onClick={() => { setRenaming(att.id); setNewName(att.display_name); }}>Rename</button>
              <button className="btn btn-outline btn-sm" onClick={() => void remove(att)} aria-label="Delete file"><Icon name="trash" size={14} /></button>
            </div>
          </div>
        ))
      )}

      {uploadOpen && (
        <Modal title="Upload a private file" onClose={() => setUploadOpen(false)}>
          <p className="small muted" style={{ marginBottom: 12 }}>Files stay private and can be moved into a folder afterwards.</p>
          <div className="field">
            <label className="label" htmlFor="upload-item">Attach to item</label>
            <select id="upload-item" className="select" value={uploadItemId} onChange={(e) => setUploadItemId(e.target.value)}>
              <option value="">Choose an item…</option>
              {uploadItems.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
            </select>
          </div>
          <div className="field">
            <label className="label" htmlFor="upload-folder">Folder</label>
            <select id="upload-folder" className="select" value={uploadFolderId} onChange={(e) => setUploadFolderId(e.target.value)}>
              <option value="">All files</option>
              {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </div>
          <input className="input" type="file" onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)} />
          <button className="btn btn-block" style={{ marginTop: 14 }} disabled={!uploadFile || !uploadItemId || busy} onClick={upload}>
            {busy ? 'Uploading…' : 'Upload file'}
          </button>
        </Modal>
      )}
    </div>
  );
}
