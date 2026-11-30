import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { Note } from '@/types';
import { EmptyState, formatDate, Modal } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

const empty = { title: '', content: '', tags: [] as string[], folder: '' };

export function NotesView({ autoOpen = false, onIntentHandled }: {
  autoOpen?: boolean;
  onIntentHandled?: () => void;
} = {}) {
  const { showToast } = useApp();
  const [notes, setNotes] = useState<Note[]>([]);
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<Note | 'new' | null>(null);
  const [form, setForm] = useState({ ...empty });
  const [tagInput, setTagInput] = useState('');

  const load = useCallback(async () => {
    try { setNotes(await api.listNotes()); }
    catch (e) { notify(e instanceof Error ? e.message : 'Could not load notes'); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (query.length < 2) { void load(); return; }
    const timer = window.setTimeout(async () => {
      try { setNotes((await api.searchNotes(query)).results); }
      catch { /* keep existing */ }
    }, 250);
    return () => window.clearTimeout(timer);
  }, [query, load]);

  useEffect(() => {
    if (autoOpen) { open('new'); onIntentHandled?.(); }
  }, [autoOpen, onIntentHandled]);

  function open(note: Note | 'new') {
    setEditing(note);
    if (note === 'new') setForm({ ...empty });
    else setForm({
      title: note.title, content: note.content,
      tags: [...note.tags], folder: note.folder ?? '',
    });
  }

  async function save() {
    if (!form.title.trim()) return;
    try {
      const body = {
        title: form.title.trim(), content: form.content,
        tags: form.tags, folder: form.folder || null,
      };
      if (editing && editing !== 'new') await api.updateNote(editing.id, body);
      else await api.createNote(body);
      setEditing(null); await load(); showToast('Note saved');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function exportNote(note: Note) {
    try {
      const markdown = await api.exportNote(note.id);
      const blob = new Blob([markdown], { type: 'text/markdown' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = `${note.title.replace(/[^a-z0-9]/gi, '_')}.md`; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  return (
    <div>
      <div className="page-title">Knowledge</div>
      <div className="page-sub">Notes linked to your courses, tasks and projects.</div>

      <input className="input" placeholder="🔍 Search notes…" value={query} onChange={(e) => setQuery(e.target.value)} />

      <div className="section-title">Notes</div>
      {notes.length === 0 ? (
        <EmptyState emoji="📓" title="No notes yet" hint="Capture lecture notes, briefs and ideas." />
      ) : notes.map((note) => (
        <div className="card" key={note.id}>
          <div className="row-between">
            <div className="grow" style={{ minWidth: 0 }}>
              <div className="small bold truncate">{note.title}</div>
              <div className="tiny muted">{formatDate(note.updated_at)}</div>
              <div className="row wrap" style={{ marginTop: 4 }}>
                {note.tags.map((tag) => <span className="chip" key={tag}>#{tag}</span>)}
              </div>
            </div>
            <span>{note.favorite ? '⭐' : '📄'}</span>
          </div>
          <div className="event-actions">
            <button className="btn btn-ghost btn-sm" onClick={() => open(note)}>✏️ Edit</button>
            <button className="btn btn-ghost btn-sm" onClick={() => exportNote(note)}>⬇️ MD</button>
            <button className="btn btn-outline btn-sm" onClick={async () => { if (window.confirm('Delete note?')) { await api.deleteNote(note.id); await load(); } }}>🗑️</button>
          </div>
        </div>
      ))}

      <button className="btn btn-block" onClick={() => open('new')}>+ New note</button>

      {editing && (
        <Modal title={editing === 'new' ? 'New note' : 'Edit note'} onClose={() => setEditing(null)}>
          <input className="input" placeholder="Title" value={form.title}
                 onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <textarea className="textarea" style={{ marginTop: 10, minHeight: 180 }}
                    placeholder="Markdown content…" value={form.content}
                    onChange={(e) => setForm({ ...form, content: e.target.value })} />
          <input className="input" style={{ marginTop: 10 }} placeholder="Folder" value={form.folder}
                 onChange={(e) => setForm({ ...form, folder: e.target.value })} />
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <input className="input grow" placeholder="Add tag" value={tagInput}
                   onChange={(e) => setTagInput(e.target.value)} />
            <button className="btn btn-sm" onClick={() => {
              if (tagInput.trim()) { setForm({ ...form, tags: [...form.tags, tagInput.trim()] }); setTagInput(''); }
            }}>Add</button>
          </div>
          <div className="row wrap" style={{ marginTop: 6 }}>
            {form.tags.map((tag) => (
              <button className="chip" key={tag} onClick={() => setForm({ ...form, tags: form.tags.filter((t) => t !== tag) })}>
                #{tag} ✕
              </button>
            ))}
          </div>
          <button className="btn btn-block" style={{ marginTop: 14 }} onClick={save}>Save note</button>
        </Modal>
      )}
    </div>
  );
}
