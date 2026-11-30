import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { Course, CourseWorkspace, Semester, SyllabusPreview } from '@/types';
import { EmptyState, formatDate, Modal } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

export function CoursesView() {
  const { showToast } = useApp();
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [selected, setSelected] = useState<CourseWorkspace | null>(null);
  const [addingSemester, setAddingSemester] = useState(false);
  const [addingCourse, setAddingCourse] = useState(false);
  const [semForm, setSemForm] = useState({ name: '', start_date: '', end_date: '' });
  const [courseForm, setCourseForm] = useState({ name: '', code: '', semester_id: '' });
  const [importing, setImporting] = useState(false);
  const [preview, setPreview] = useState<SyllabusPreview | null>(null);
  const [accepted, setAccepted] = useState<number[]>([]);

  const load = useCallback(async () => {
    try {
      const [s, c] = await Promise.all([api.listSemesters(), api.listCourses()]);
      setSemesters(s);
      setCourses(c);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load courses');
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function openCourse(id: string) {
    try {
      setSelected(await api.getCourse(id));
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  async function addSemester() {
    try {
      await api.createSemester(semForm);
      setAddingSemester(false);
      setSemForm({ name: '', start_date: '', end_date: '' });
      await load();
      showToast('Semester created');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function addCourse() {
    try {
      await api.createCourse({
        name: courseForm.name,
        code: courseForm.code || null,
        semester_id: courseForm.semester_id || null,
      });
      setAddingCourse(false);
      setCourseForm({ name: '', code: '', semester_id: '' });
      await load();
      showToast('Course created');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function parseSyllabus(file: File) {
    try {
      setPreview(await api.parseSyllabus(file));
      setAccepted([]);
    } catch (e) { notify(e instanceof Error ? e.message : 'Could not parse syllabus'); }
  }

  async function importSelected() {
    if (!preview) return;
    try {
      const chosen = preview.candidates.filter((c) => accepted.includes(c.index));
      const created = await api.importSyllabus(chosen.map((c) => ({
        title: c.title, item_type: c.item_type, due_at: c.due_at,
        course_name: c.course_name, priority: c.priority, description: c.description,
      })));
      showToast(`Imported ${created.length} item(s)`);
      setImporting(false); setPreview(null);
      await load();
    } catch (e) { notify(e instanceof Error ? e.message : 'Import failed'); }
  }

  async function saveGrade(itemId: string, grade: string, max: string) {
    try {
      await api.updateGrade(itemId, {
        grade: grade ? Number(grade) : undefined,
        max_grade: max ? Number(max) : undefined,
        submitted_at: grade ? new Date().toISOString() : undefined,
      });
      await openCourse(selected!.course.id);
      showToast('Grade saved');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  return (
    <div>
      <div className="page-title">Courses</div>
      <div className="page-sub">Semesters, coursework and grades in one place.</div>

      <div className="section-title">Semesters</div>
      {semesters.length === 0 && <div className="card small muted">No semesters yet.</div>}
      {semesters.map((s) => (
        <div className="card" key={s.id}>
          <div className="row-between">
            <div><div className="small bold">{s.name}</div>
              <div className="tiny muted">{s.start_date} → {s.end_date} • {s.course_count} courses</div></div>
            <button className="btn btn-outline btn-sm" onClick={async () => { await api.deleteSemester(s.id); await load(); }}>🗑️</button>
          </div>
        </div>
      ))}
      {addingSemester ? (
        <div className="card">
          <input className="input" placeholder="Semester name" value={semForm.name} onChange={(e) => setSemForm({ ...semForm, name: e.target.value })} />
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <input className="input" type="date" value={semForm.start_date} onChange={(e) => setSemForm({ ...semForm, start_date: e.target.value })} />
            <input className="input" type="date" value={semForm.end_date} onChange={(e) => setSemForm({ ...semForm, end_date: e.target.value })} />
          </div>
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <button className="btn btn-sm" onClick={addSemester}>Save</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setAddingSemester(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <button className="btn btn-ghost btn-block" onClick={() => setAddingSemester(true)}>+ Add semester</button>
      )}

      <button className="btn btn-ghost btn-block" onClick={() => setImporting(true)}>📥 Import syllabus (CSV/JSON)</button>

      <div className="section-title">Courses</div>
      {courses.length === 0 ? (
        <EmptyState emoji="🎓" title="No courses yet" hint="Add a course to track assignments and grades." />
      ) : courses.map((c) => (
        <button className="card card-hover" key={c.id} style={{ width: '100%', textAlign: 'left' }} onClick={() => openCourse(c.id)}>
          <div className="row" style={{ gap: 8 }}>
            <span style={{ width: 6, height: 30, borderRadius: 4, background: `var(--cat-${c.color}, var(--primary))` }} />
            <div><div className="small bold">{c.name}</div>
              <div className="tiny muted">{c.code ?? '—'} • {c.item_count} items</div></div>
          </div>
        </button>
      ))}
      {addingCourse ? (
        <div className="card">
          <input className="input" placeholder="Course name" value={courseForm.name} onChange={(e) => setCourseForm({ ...courseForm, name: e.target.value })} />
          <input className="input" placeholder="Code (e.g. CS301)" style={{ marginTop: 8 }} value={courseForm.code} onChange={(e) => setCourseForm({ ...courseForm, code: e.target.value })} />
          <select className="select" style={{ marginTop: 8 }} value={courseForm.semester_id} onChange={(e) => setCourseForm({ ...courseForm, semester_id: e.target.value })}>
            <option value="">No semester</option>
            {semesters.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <button className="btn btn-sm" onClick={addCourse}>Save</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setAddingCourse(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <button className="btn btn-ghost btn-block" onClick={() => setAddingCourse(true)}>+ Add course</button>
      )}

      {importing && (
        <Modal title="Import syllabus" onClose={() => { setImporting(false); setPreview(null); }}>
          <input className="input" type="file" accept=".csv,.json"
                 onChange={(e) => { const f = e.target.files?.[0]; if (f) parseSyllabus(f); }} />
          {preview && (
            <>
              <div className="card" style={{ marginTop: 12 }}>
                <div className="small bold">Review {preview.candidates.length} candidate(s)</div>
                <div className="tiny muted">{preview.skipped} skipped • nothing created yet</div>
              </div>
              {preview.candidates.map((c) => (
                <div className="card" key={c.index}>
                  <label className="row" style={{ gap: 8 }}>
                    <input type="checkbox" checked={accepted.includes(c.index)}
                           onChange={(e) => setAccepted(e.target.checked
                             ? [...accepted, c.index]
                             : accepted.filter((i) => i !== c.index))} />
                    <div className="grow"><div className="small bold">{c.title}</div>
                      <div className="tiny muted">{c.item_type} • {formatDate(c.due_at)} • {Math.round(c.confidence * 100)}%</div>
                      {c.warnings.map((w) => <div className="tiny" style={{ color: 'var(--warning)' }} key={w}>⚠️ {w}</div>)}
                    </div>
                  </label>
                </div>
              ))}
              <button className="btn btn-block" onClick={importSelected} disabled={accepted.length === 0}>
                Import {accepted.length} selected
              </button>
            </>
          )}
        </Modal>
      )}

      {selected && (
        <Modal title={selected.course.name} onClose={() => setSelected(null)}>
          <div className="card">
            <div className="small bold">{selected.course.code ?? 'Course'}</div>
            <div className="tiny muted">{selected.course.instructor ?? 'No instructor'} • {selected.items.length} items</div>
          </div>

          {selected.grades && (
            <>
              <div className="section-title">Grades</div>
              <div className="card">
                <div className="row-between"><span className="small">Current</span>
                  <span className="small bold">{selected.grades.current_percent ?? '—'}%</span></div>
                <div className="row-between"><span className="small">Assessed weight</span>
                  <span className="small">{selected.grades.assessed_weight}%</span></div>
                <div className="row-between"><span className="small">Remaining</span>
                  <span className="small">{selected.grades.remaining_weight}%</span></div>
                {selected.grades.categories.map((c) => (
                  <div className="row-between" key={c.category} style={{ marginTop: 6 }}>
                    <span className="tiny muted">{c.category} ({c.weight}%)</span>
                    <span className="tiny">{c.percent === null ? '—' : `${c.percent}%`}</span>
                  </div>
                ))}
                <div className="tiny muted" style={{ marginTop: 8 }}>{selected.grades.note}</div>
              </div>
            </>
          )}

          <div className="section-title">Coursework</div>
          {selected.items.length === 0 && <div className="card small muted">No items linked to this course.</div>}
          {selected.items.map((item) => (
            <GradeRow key={item.id} item={item} onSave={saveGrade} />
          ))}
        </Modal>
      )}
    </div>
  );
}

function GradeRow({ item, onSave }: {
  item: CourseWorkspace['items'][number];
  onSave: (id: string, grade: string, max: string) => void;
}) {
  const [grade, setGrade] = useState(item.grade?.toString() ?? '');
  const [max, setMax] = useState(item.max_grade?.toString() ?? '');
  return (
    <div className="card">
      <div className="small bold">{item.title}</div>
      <div className="tiny muted">{formatDate(item.due_at)} • {item.status}</div>
      <div className="row" style={{ gap: 8, marginTop: 8 }}>
        <input className="input" placeholder="Grade" value={grade} onChange={(e) => setGrade(e.target.value)} style={{ width: 90 }} />
        <input className="input" placeholder="Max" value={max} onChange={(e) => setMax(e.target.value)} style={{ width: 90 }} />
        <button className="btn btn-sm" onClick={() => onSave(item.id, grade, max)}>Save</button>
      </div>
    </div>
  );
}
