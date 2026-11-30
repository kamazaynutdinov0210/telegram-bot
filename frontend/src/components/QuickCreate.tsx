import { Icon, type IconName } from './Icon';
import { Modal } from './ui';

export type QuickCreateType =
  | 'event' | 'assignment' | 'exam' | 'task'
  | 'project' | 'note' | 'file' | 'habit';

const ACTIONS: { type: QuickCreateType; icon: IconName; label: string; hint: string }[] = [
  { type: 'task', icon: 'task', label: 'Task', hint: 'To-do or errand' },
  { type: 'event', icon: 'calendar', label: 'Event', hint: 'Scheduled time' },
  { type: 'assignment', icon: 'course', label: 'Assignment', hint: 'Coursework' },
  { type: 'exam', icon: 'exam', label: 'Exam', hint: 'Test or quiz' },
  { type: 'project', icon: 'project', label: 'Project', hint: 'Group related work' },
  { type: 'note', icon: 'note', label: 'Note', hint: 'Capture an idea' },
  { type: 'habit', icon: 'habit', label: 'Habit', hint: 'Repeatable action' },
  { type: 'file', icon: 'upload', label: 'File', hint: 'Private upload' },
];

export function QuickCreate({
  onClose,
  onCreate,
}: {
  onClose: () => void;
  onCreate: (type: QuickCreateType) => void;
}) {
  return (
    <Modal title="Quick create" onClose={onClose}>
      <p className="small muted" style={{ marginBottom: 14 }}>Choose what you want to add.</p>
      <div className="sheet-grid">
        {ACTIONS.map((action) => (
          <button className="sheet-action" key={action.type} onClick={() => { onClose(); onCreate(action.type); }}>
            <span className="sheet-action-icon"><Icon name={action.icon} size={16} /></span>
            <span className="grow" style={{ minWidth: 0 }}>
              <span className="small bold" style={{ display: 'block' }}>{action.label}</span>
              <span className="tiny" style={{ display: 'block' }}>{action.hint}</span>
            </span>
          </button>
        ))}
      </div>
    </Modal>
  );
}
