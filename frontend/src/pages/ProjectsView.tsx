import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { Project, ProjectWorkspace } from '@/types';
import { EmptyState, formatDate, Modal } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

export function ProjectsView({ autoOpen = false, onIntentHandled }: {
  autoOpen?: boolean;
  onIntentHandled?: () => void;
} = {}) {
  const { showToast } = useApp();
  const [projects, setProjects] = useState<Project[]>([]);
  const [selected, setSelected] = useState<ProjectWorkspace | null>(null);
  const [adding, setAdding] = useState(false);
  const [title, setTitle] = useState('');
  const [milestone, setMilestone] = useState('');
  const [depTask, setDepTask] = useState('');
  const [depOn, setDepOn] = useState('');

  const load = useCallback(async () => {
    try { setProjects(await api.listProjects()); }
    catch (e) { notify(e instanceof Error ? e.message : 'Could not load projects'); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (autoOpen) { setAdding(true); onIntentHandled?.(); }
  }, [autoOpen, onIntentHandled]);

  async function open(id: string) {
    try { setSelected(await api.getProject(id)); }
    catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function create() {
    if (!title.trim()) return;
    try {
      await api.createProject({ title: title.trim() });
      setTitle(''); setAdding(false); await load(); showToast('Project created');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function addMilestone() {
    if (!milestone.trim() || !selected) return;
    try {
      await api.addMilestone(selected.project.id, { title: milestone.trim() });
      setMilestone('');
      setSelected(await api.getProject(selected.project.id));
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function addDep() {
    if (!depTask || !depOn || !selected) return;
    try {
      await api.addDependency(depTask, depOn);
      setDepTask(''); setDepOn('');
      setSelected(await api.getProject(selected.project.id));
      showToast('Dependency added');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  return (
    <div>
      <div className="page-title">Projects</div>
      <div className="page-sub">Milestones, tasks and dependencies.</div>

      {projects.length === 0 ? (
        <EmptyState emoji="📁" title="No projects" hint="Group related tasks into a project." />
      ) : projects.map((p) => (
        <button className="card card-hover" key={p.id} style={{ width: '100%', textAlign: 'left' }} onClick={() => open(p.id)}>
          <div className="row-between">
            <div><div className="small bold">{p.title}</div>
              <div className="tiny muted">{p.completed_tasks}/{p.task_count} tasks • {p.milestone_count} milestones</div></div>
            <span className="chip chip-primary">{p.progress}%</span>
          </div>
          <div style={{ height: 6, background: 'var(--surface-3)', borderRadius: 99, marginTop: 8 }}>
            <div style={{ width: `${p.progress}%`, height: '100%', background: 'var(--primary)', borderRadius: 99 }} />
          </div>
        </button>
      ))}

      {adding ? (
        <div className="card">
          <input className="input" placeholder="Project title" value={title} onChange={(e) => setTitle(e.target.value)} />
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <button className="btn btn-sm" onClick={create}>Save</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setAdding(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <button className="btn btn-ghost btn-block" onClick={() => setAdding(true)}>+ Add project</button>
      )}

      {selected && (
        <Modal title={selected.project.title} onClose={() => setSelected(null)}>
          <div className="card">
            <div className="row-between"><span className="small">Progress</span><span className="small bold">{selected.project.progress}%</span></div>
            <div className="tiny muted">{selected.project.completed_tasks}/{selected.project.task_count} tasks complete</div>
          </div>

          <div className="section-title">Milestones</div>
          {selected.milestones.map((m) => (
            <div className="card" key={m.id}>
              <div className="row-between"><span className="small">{m.title}</span>
                <span className="tiny muted">{m.due_date ? formatDate(m.due_date) : '—'}</span></div>
            </div>
          ))}
          <div className="row" style={{ gap: 8 }}>
            <input className="input grow" placeholder="New milestone" value={milestone} onChange={(e) => setMilestone(e.target.value)} />
            <button className="btn btn-sm" onClick={addMilestone}>Add</button>
          </div>

          <div className="section-title">Tasks</div>
          {selected.tasks.map((t) => (
            <div className="card" key={t.id}>
              <div className="row-between"><span className="small">{t.title}</span><span className="chip">{t.status}</span></div>
            </div>
          ))}

          {selected.blocked.length > 0 && (
            <>
              <div className="section-title">Blocked</div>
              {selected.blocked.map((b) => (
                <div className="card" key={b.task_id}>
                  <div className="small">🚫 {b.title}</div>
                  <div className="tiny muted">Waiting on: {b.waiting_on.join(', ')}</div>
                  <button className="btn btn-outline btn-sm" style={{ marginTop: 6 }}
                          onClick={async () => { await api.removeDependency(b.task_id); setSelected(await api.getProject(selected.project.id)); }}>
                    Remove dependency
                  </button>
                </div>
              ))}
            </>
          )}

          <div className="section-title">Add dependency</div>
          <div className="card">
            <select className="select" value={depTask} onChange={(e) => setDepTask(e.target.value)}>
              <option value="">Task…</option>
              {selected.tasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
            </select>
            <select className="select" style={{ marginTop: 8 }} value={depOn} onChange={(e) => setDepOn(e.target.value)}>
              <option value="">Depends on…</option>
              {selected.tasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
            </select>
            <button className="btn btn-block" style={{ marginTop: 8 }} onClick={addDep} disabled={!depTask || !depOn}>Add</button>
          </div>

          <button className="btn btn-block btn-danger" style={{ marginTop: 16 }}
                  onClick={async () => { if (window.confirm('Delete this project?')) { await api.deleteProject(selected.project.id); setSelected(null); await load(); } }}>
            🗑️ Delete project
          </button>
        </Modal>
      )}
    </div>
  );
}
