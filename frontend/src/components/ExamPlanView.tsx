import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { ExamPlanResponse, ExamPrepDraft } from '@/types';
import { formatDate, Modal } from './ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

export function ExamPlanView({
  examId,
  examTitle,
  onClose,
  onChanged,
}: {
  examId: string;
  examTitle: string;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { showToast } = useApp();
  const [draft, setDraft] = useState<ExamPrepDraft | null>(null);
  const [plan, setPlan] = useState<ExamPlanResponse | null>(null);
  const [title, setTitle] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setPlan(await api.getExamPlan(examId));
    } catch {
      try { setDraft(await api.suggestExamPlan(examId)); } catch (e) {
        notify(e instanceof Error ? e.message : 'Could not prepare plan');
      }
    } finally { setLoading(false); }
  }, [examId]);

  useEffect(() => { void load(); }, [load]);

  async function approve() {
    if (!draft) return;
    try {
      setPlan(await api.approveExamPlan({
        exam_item_id: examId,
        title: title || `Revision plan — ${examTitle}`,
        tasks: draft.tasks,
      }));
      setDraft(null);
      showToast('Study plan created');
      onChanged();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not approve');
    }
  }

  return (
    <Modal title="Exam preparation" onClose={onClose}>
      {loading ? <div className="center"><div className="spinner" style={{ margin: '30px auto' }} /></div> : (
        <>
          <div className="card">
            <div className="small bold">{examTitle}</div>
            {draft?.exam_at && <div className="tiny muted">Exam: {formatDate(draft.exam_at)}</div>}
          </div>

          {plan ? (
            <>
              <div className="section-title">Plan progress ({plan.completed}/{plan.total})</div>
              <div className="card">
                <div style={{ height: 8, background: 'var(--surface-3)', borderRadius: 99, overflow: 'hidden' }}>
                  <div style={{ width: `${plan.percent}%`, height: '100%', background: 'var(--primary)' }} />
                </div>
                {plan.tasks.map((t) => (
                  <div className="row" key={t.id} style={{ padding: '6px 0' }}>
                    <span>{t.status === 'completed' ? '✅' : '⬜'}</span>
                    <div className="grow"><div className="small">{t.title}</div>
                      <div className="tiny muted">{formatDate(t.due_at)}</div></div>
                  </div>
                ))}
              </div>
            </>
          ) : draft ? (
            <>
              <div className="section-title">Suggested study steps (editable)</div>
              <div className="card">
                <input className="input" placeholder="Plan title" value={title}
                       onChange={(e) => setTitle(e.target.value)} />
              </div>
              {draft.tasks.map((task, i) => (
                <div className="card" key={i}>
                  <input className="input" value={task.title}
                         onChange={(e) => {
                           const tasks = [...draft.tasks];
                           tasks[i] = { ...task, title: e.target.value };
                           setDraft({ ...draft, tasks });
                         }} />
                  <div className="tiny muted" style={{ marginTop: 4 }}>{formatDate(task.due_at)} • {task.minutes} min</div>
                </div>
              ))}
              <button className="btn btn-block" onClick={approve}>✅ Approve and create tasks</button>
            </>
          ) : null}
        </>
      )}
    </Modal>
  );
}
