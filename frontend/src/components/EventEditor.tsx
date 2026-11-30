import { useEffect, useState } from 'react';
import { api } from '@/api/client';
import { useApp } from '@/context/AppContext';
import type { CalendarItem, Course, ItemCreate, ItemPriority, ItemType } from '@/types';
import { fromLocalInput, toLocalInput } from './ui';
import { Modal } from './ui';
import { notify, haptic } from '@/telegram';

const TYPES: { value: ItemType; label: string }[] = [
  { value: 'event', label: '📅 Event' },
  { value: 'assignment', label: '📚 Assignment' },
  { value: 'exam', label: '📝 Exam' },
  { value: 'task', label: '✅ Task' },
];
const PRIORITIES: ItemPriority[] = ['low', 'medium', 'high', 'urgent'];

export function EventEditor({
  item,
  defaultDate,
  defaultType,
  onClose,
  onSaved,
}: {
  item?: CalendarItem | null;
  defaultDate?: string;
  defaultType?: 'event' | 'assignment' | 'exam' | 'task';
  onClose: () => void;
  onSaved: () => void;
}) {
  const { user, showToast } = useApp();
  const [form, setForm] = useState<ItemCreate>({
    title: '',
    description: '',
    item_type: 'event',
    priority: 'medium',
    all_day: false,
    start_at: null,
    end_at: null,
    due_at: null,
    course_name: '',
    location: '',
    release_at: null,
    submission_link: '',
    notes: '',
    checklist: [],
    course_id: null,
  });
  const [nl, setNl] = useState('');
  const [newStep, setNewStep] = useState('');
  const [repeat, setRepeat] = useState<'none' | 'DAILY' | 'WEEKLY' | 'MONTHLY'>('none');
  const [repeatCount, setRepeatCount] = useState(4);
  const [newFile, setNewFile] = useState<File | null>(null);
  const [courses, setCourses] = useState<Course[]>([]);
  const [parsing, setParsing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [useDue, setUseDue] = useState(item?.item_type === 'assignment' || item?.item_type === 'task' || item?.item_type === 'exam');

  useEffect(() => { api.listCourses().then(setCourses).catch(() => undefined); }, []);

  useEffect(() => {
    if (item) {
      setForm({
        title: item.title,
        description: item.description ?? '',
        item_type: item.item_type,
        priority: item.priority,
        all_day: item.all_day,
        start_at: item.start_at,
        end_at: item.end_at,
        due_at: item.due_at,
        course_name: item.course_name ?? '',
        location: item.location ?? '',
        release_at: item.release_at,
        submission_link: item.submission_link ?? '',
        notes: item.notes ?? '',
        checklist: item.checklist ?? [],
        course_id: item.course_id ?? null,
      });
      setUseDue(!!item.due_at);
    } else if (defaultDate) {
      const iso = new Date(`${defaultDate}T09:00:00`).toISOString();
      setForm((f) => ({ ...f, start_at: iso, end_at: new Date(`${defaultDate}T10:00:00`).toISOString() }));
    }
    if (defaultType && !item) {
      setForm((f) => ({ ...f, item_type: defaultType, all_day: defaultType === 'event' ? false : f.all_day }));
    }
  }, [item, defaultDate, defaultType]);

  function set<K extends keyof ItemCreate>(key: K, value: ItemCreate[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function quickParse() {
    if (!nl.trim()) return;
    setParsing(true);
    try {
      const result = await api.parseItem(nl, false, user?.timezone);
      setForm({
        ...form,
        ...result.parsed,
        course_name: result.parsed.course_name ?? '',
      });
      if (result.parsed.due_at) setUseDue(true);
      showToast(`Parsed with ${Math.round(result.confidence * 100)}% confidence`);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not parse');
    } finally {
      setParsing(false);
    }
  }

  async function save() {
    if (!form.title?.trim()) {
      notify('Please enter a title');
      return;
    }
    setSaving(true);
    try {
      const payload: ItemCreate = {
        ...form,
        title: form.title.trim(),
        description: form.description || null,
        course_name: form.course_name || null,
        location: form.location || null,
        submission_link: form.submission_link || null,
        notes: form.notes || null,
        timezone: user?.timezone ?? null,
      };
      if (useDue) {
        payload.start_at = null;
        payload.end_at = null;
      } else {
        payload.due_at = null;
      }
      let targetId: string | null = null;
      if (item) {
        await api.updateItem(item.id, payload);
        targetId = item.id;
      } else if (repeat !== 'none') {
        const created = await api.createRecurring({
          ...payload,
          recurrence_rule: `FREQ=${repeat};INTERVAL=1;COUNT=${repeatCount}`,
        });
        targetId = created[0]?.id ?? null;
      } else {
        const created = await api.createItem(payload);
        targetId = created.id;
      }
      if (newFile && targetId) {
        await api.uploadAttachment(targetId, newFile);
      }
      haptic('success');
      showToast(
        `${item ? 'Item updated' : 'Item created'}${newFile ? ' with attachment' : ''}`,
      );
      onSaved();
      onClose();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not save');
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal title={item ? 'Edit item' : 'New item'} onClose={onClose}>
      {!item && (
        <div className="card" style={{ background: 'var(--primary-soft)', borderColor: 'transparent', marginBottom: 18 }}>
          <div className="label" style={{ color: 'var(--primary)' }}>⚡ Quick add — describe it naturally</div>
          <div className="row">
            <input
              className="input grow"
              placeholder="e.g. CS301 Lab due Friday 5pm high priority"
              value={nl}
              onChange={(e) => setNl(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') quickParse(); }}
            />
            <button className="btn btn-sm" onClick={quickParse} disabled={parsing}>{parsing ? '…' : 'Parse'}</button>
          </div>
        </div>
      )}

      <div className="field">
        <label className="label">Title</label>
        <input className="input" value={form.title ?? ''} onChange={(e) => set('title', e.target.value)} placeholder="What needs doing?" />
      </div>

      <div className="field">
        <label className="label">Type</label>
        <div className="row wrap">
          {TYPES.map((t) => (
            <button
              key={t.value}
              className={`chip ${form.item_type === t.value ? 'chip-primary' : ''}`}
              onClick={() => { set('item_type', t.value); setUseDue(t.value !== 'event'); }}
            >{t.label}</button>
          ))}
        </div>
      </div>

      <div className="field">
        <label className="label">Priority</label>
        <div className="row wrap">
          {PRIORITIES.map((p) => (
            <button key={p} className={`chip ${form.priority === p ? 'chip-primary' : ''}`} onClick={() => set('priority', p)}>
              {p[0].toUpperCase() + p.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {!item && (
        <div className="field">
          <label className="label">Repeat</label>
          <div className="row wrap">
            {(['none', 'DAILY', 'WEEKLY', 'MONTHLY'] as const).map((r) => (
              <button key={r} className={`chip ${repeat === r ? 'chip-primary' : ''}`}
                      onClick={() => setRepeat(r)}>
                {r === 'none' ? 'Once' : r[0] + r.slice(1).toLowerCase()}
              </button>
            ))}
          </div>
          {repeat !== 'none' && (
            <div className="row" style={{ marginTop: 8 }}>
              <span className="small muted">Occurrences</span>
              <input className="input" type="number" min={2} max={50} value={repeatCount}
                     onChange={(e) => setRepeatCount(Math.max(2, Math.min(50, Number(e.target.value))))}
                     style={{ width: 80, textAlign: 'center' }} />
            </div>
          )}
        </div>
      )}

      <div className="segmented">
        <button className={!useDue ? 'active' : ''} onClick={() => setUseDue(false)}>📅 Scheduled event</button>
        <button className={useDue ? 'active' : ''} onClick={() => setUseDue(true)}>⏰ Due date</button>
      </div>

      {useDue ? (
        <div className="field">
          <label className="label">Due at</label>
          <input className="input" type="datetime-local" value={toLocalInput(form.due_at)} onChange={(e) => set('due_at', fromLocalInput(e.target.value))} />
        </div>
      ) : (
        <>
          <div className="field-row">
            <div className="field">
              <label className="label">Starts</label>
              <input className="input" type="datetime-local" value={toLocalInput(form.start_at)} onChange={(e) => set('start_at', fromLocalInput(e.target.value))} />
            </div>
            <div className="field">
              <label className="label">Ends</label>
              <input className="input" type="datetime-local" value={toLocalInput(form.end_at)} onChange={(e) => set('end_at', fromLocalInput(e.target.value))} />
            </div>
          </div>
          <label className="row small" style={{ marginBottom: 14 }}>
            <input type="checkbox" checked={form.all_day ?? false} onChange={(e) => set('all_day', e.target.checked)} /> All day
          </label>
        </>
      )}

      <div className="field-row">
        <div className="field">
          <label className="label">Course name</label>
          <input className="input" value={form.course_name ?? ''} onChange={(e) => set('course_name', e.target.value)} placeholder="CS301" />
        </div>
        <div className="field">
          <label className="label">Location</label>
          <input className="input" value={form.location ?? ''} onChange={(e) => set('location', e.target.value)} placeholder="Hall B" />
        </div>
      </div>

      <div className="field">
        <label className="label">Link to course record</label>
        <select className="select" value={form.course_id ?? ''} onChange={(e) => set('course_id', e.target.value || null)}>
          <option value="">None</option>
          {courses.map((c) => <option key={c.id} value={c.id}>{c.code ? `${c.code} — ` : ''}{c.name}</option>)}
        </select>
      </div>

      <div className="field-row">
        <div className="field">
          <label className="label">Release date</label>
          <input className="input" type="datetime-local" value={toLocalInput(form.release_at)}
                 onChange={(e) => set('release_at', fromLocalInput(e.target.value))} />
        </div>
        <div className="field">
          <label className="label">Submission link</label>
          <input className="input" value={form.submission_link ?? ''}
                 onChange={(e) => set('submission_link', e.target.value)} placeholder="https://…" />
        </div>
      </div>

      <div className="field">
        <label className="label">Checklist / progress steps</label>
        {(form.checklist ?? []).map((step, idx) => (
          <div className="row" key={step.id} style={{ marginBottom: 6 }}>
            <input type="checkbox" checked={step.done}
                   onChange={(e) => {
                     const steps = [...(form.checklist ?? [])];
                     steps[idx] = { ...step, done: e.target.checked };
                     set('checklist', steps);
                   }} />
            <input className="input grow" value={step.text}
                   onChange={(e) => {
                     const steps = [...(form.checklist ?? [])];
                     steps[idx] = { ...step, text: e.target.value };
                     set('checklist', steps);
                   }} />
            <button className="btn btn-ghost btn-sm" onClick={() => set('checklist', (form.checklist ?? []).filter((_, i) => i !== idx))}>✕</button>
          </div>
        ))}
        <div className="row">
          <input className="input grow" placeholder="Add a step…" value={newStep}
                 onChange={(e) => setNewStep(e.target.value)} />
          <button className="btn btn-sm" disabled={!newStep.trim()} onClick={() => {
            set('checklist', [...(form.checklist ?? []), { id: crypto.randomUUID(), text: newStep.trim(), done: false }]);
            setNewStep('');
          }}>Add</button>
        </div>
      </div>

      <div className="field">
        <label className="label">Notes</label>
        <textarea className="textarea" value={form.notes ?? ''} onChange={(e) => set('notes', e.target.value)} placeholder="Workspace notes…" />
      </div>

      <div className="field">
        <label className="label">Description</label>
        <textarea className="textarea" value={form.description ?? ''} onChange={(e) => set('description', e.target.value)} placeholder="Additional details…" />
      </div>

      <div className="field">
        <label className="label">Attachment (optional)</label>
        <input className="input" type="file"
               onChange={(e) => setNewFile(e.target.files?.[0] ?? null)} />
        {newFile && <div className="tiny muted" style={{ marginTop: 6 }}>📎 {newFile.name}</div>}
      </div>

      <button className="btn btn-block" onClick={save} disabled={saving}>
        {saving ? 'Saving…' : item ? 'Save changes' : 'Create item'}
      </button>
    </Modal>
  );
}
