import { useEffect, useState, type ReactNode } from 'react';
import { api } from '@/api/client';
import { useApp } from '@/context/AppContext';
import { Icon, type IconName } from '@/components/Icon';
import type { AppPage, DateDetail, DeadlineRisk, FocusSession, InsightsSummary } from '@/types';

interface Tile {
  key: string;
  icon: IconName;
  title: string;
  hint: string;
  page: AppPage;
}

function TileGrid({ tiles, go }: { tiles: Tile[]; go: (page: AppPage) => void }) {
  return (
    <div className="workspace-grid">
      {tiles.map((tile) => (
        <button className="workspace-tile" key={tile.key} onClick={() => go(tile.page)}>
          <span className="tile-icon"><Icon name={tile.icon} size={19} /></span>
          <span className="tile-title">{tile.title}</span>
          <span className="tile-hint">{tile.hint}</span>
        </button>
      ))}
    </div>
  );
}

function Intro({ eyebrow, title, sub, icon, action }: {
  eyebrow: string; title: string; sub: string; icon: IconName; action?: ReactNode;
}) {
  return (
    <div className="hero-card">
      <div className="row-between" style={{ alignItems: 'flex-start' }}>
        <div>
          <div className="hero-eyebrow">{eyebrow}</div>
          <div className="hero-title">{title}</div>
          <div className="hero-note">{sub}</div>
        </div>
        <span className="metric-icon" style={{ background: 'rgba(255,255,255,.14)', color: '#fff', width: 38, height: 38 }}>
          <Icon name={icon} size={20} />
        </span>
      </div>
      {action && <div style={{ marginTop: 14 }}>{action}</div>}
    </div>
  );
}

function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <>
      <div className="section-head"><div className="section-title">{title}</div>{action}</div>
      {children}
    </>
  );
}

function todayISO(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function PlanHome({ go }: { go: (page: AppPage) => void }) {
  const [detail, setDetail] = useState<DateDetail | null>(null);
  const [risks, setRisks] = useState<DeadlineRisk[]>([]);
  useEffect(() => {
    void Promise.all([
      api.getDateDetail(todayISO()).catch(() => null),
      api.getDeadlineRisks().catch(() => []),
    ]).then(([d, r]) => { setDetail(d); setRisks(r); });
  }, []);
  return (
    <div>
      <Intro eyebrow="Workspace" title="Plan" sub="Schedule, tasks and academic work in one place." icon="calendar"
             action={<button className="btn btn-sm" onClick={() => go('calendar')}>Open calendar <Icon name="next" size={14} /></button>} />
      <Section title="Today" action={<button className="text-link" onClick={() => go('date')}>Open day</button>}>
        <div className="metric-grid">
          <div className="metric-card"><span className="metric-head"><Icon name="calendar" size={14} /> Scheduled</span><span className="metric-value">{detail?.summary.total ?? '—'}</span><span className="metric-note">items today</span></div>
          <div className="metric-card"><span className="metric-head"><Icon name="deadline" size={14} /> Deadline risk</span><span className="metric-value">{risks.filter((r) => r.level !== 'low').length}</span><span className="metric-note">items needing attention</span></div>
        </div>
        <div style={{ height: 10 }} />
        <TileGrid tiles={[
          { key: 'calendar', icon: 'calendar', title: 'Calendar', hint: 'Month, week, day and agenda', page: 'calendar' },
          { key: 'today', icon: 'clock', title: 'Today', hint: 'Schedule and daily detail', page: 'date' },
          { key: 'planner', icon: 'project', title: 'Daily plan', hint: 'Time blocks and workload', page: 'planner' },
          { key: 'items', icon: 'task', title: 'Tasks', hint: 'List, filter and organise', page: 'items' },
        ]} go={go} />
      </Section>
      <Section title="Academic">
        <TileGrid tiles={[
          { key: 'courses', icon: 'course', title: 'Courses', hint: 'Semesters and grades', page: 'courses' },
          { key: 'projects', icon: 'project', title: 'Projects', hint: 'Milestones and dependencies', page: 'projects' },
          { key: 'deadlines', icon: 'deadline', title: 'Deadlines', hint: 'Warnings and thresholds', page: 'deadlines' },
          { key: 'files', icon: 'folder', title: 'Files', hint: 'Private documents', page: 'files' },
        ]} go={go} />
      </Section>
      <Section title="Reflect">
        <TileGrid tiles={[
          { key: 'review', icon: 'routine', title: 'Weekly review', hint: 'Look back and reset', page: 'review' },
          { key: 'insights', icon: 'insight', title: 'Insights', hint: 'Risk and suggestions', page: 'insights' },
        ]} go={go} />
      </Section>
    </div>
  );
}

export function FocusHome({ go }: { go: (page: AppPage) => void }) {
  const [active, setActive] = useState<FocusSession | null>(null);
  const [habitCount, setHabitCount] = useState<number | null>(null);
  useEffect(() => {
    void Promise.all([
      api.getActiveFocus().catch(() => null),
      api.listHabits().catch(() => []),
    ]).then(([session, habits]) => { setActive(session); setHabitCount(habits.length); });
  }, []);
  return (
    <div>
      <Intro eyebrow="Workspace" title="Focus" sub="Protect your attention and build consistent routines." icon="focus"
             action={<button className="btn btn-sm" onClick={() => go('focus')}>{active ? 'Resume session' : 'Start a session'} <Icon name="play" size={14} /></button>} />
      <Section title="Practice">
        <TileGrid tiles={[
          { key: 'focus', icon: 'focus', title: 'Sessions', hint: active ? 'Session in progress' : 'Timer and history', page: 'focus' },
          { key: 'habits', icon: 'habit', title: 'Habits', hint: habitCount === null ? 'Streaks and check-ins' : `${habitCount} tracked habit${habitCount === 1 ? '' : 's'}`, page: 'habits' },
          { key: 'insights', icon: 'chart', title: 'Statistics', hint: 'Focus time overview', page: 'insights' },
          { key: 'review', icon: 'routine', title: 'Review', hint: 'Weekly reflection', page: 'review' },
        ]} go={go} />
      </Section>
      <div className="banner"><Icon name="help" size={16} /><span>Focus sessions are private and user-controlled. ChronoMate never monitors external activity.</span></div>
    </div>
  );
}

export function LibraryHome({ go }: { go: (page: AppPage) => void }) {
  const [fileCount, setFileCount] = useState<number | null>(null);
  const [noteCount, setNoteCount] = useState<number | null>(null);
  useEffect(() => {
    void Promise.all([
      api.listAttachments().catch(() => []),
      api.listNotes().catch(() => []),
    ]).then(([files, notes]) => { setFileCount(files.length); setNoteCount(notes.length); });
  }, []);
  return (
    <div>
      <Intro eyebrow="Workspace" title="Library" sub="Keep your files, notes and documents organized." icon="library" />
      <Section title="Your knowledge">
        <TileGrid tiles={[
          { key: 'files', icon: 'folder', title: 'Files & folders', hint: fileCount === null ? 'Private attachments' : `${fileCount} file${fileCount === 1 ? '' : 's'} stored`, page: 'files' },
          { key: 'notes', icon: 'note', title: 'Notes', hint: noteCount === null ? 'Linked knowledge vault' : `${noteCount} note${noteCount === 1 ? '' : 's'}`, page: 'notes' },
          { key: 'search', icon: 'search', title: 'Search', hint: 'Find anything instantly', page: 'search' },
          { key: 'spaces', icon: 'cloud', title: 'Spaces', hint: 'Shared workspaces', page: 'spaces' },
        ]} go={go} />
      </Section>
      <div className="banner"><Icon name="help" size={16} /><span>Files stay private: opaque storage keys and short-lived signed links. No permanent public URLs.</span></div>
    </div>
  );
}

export function AchieveHome({ go }: { go: (page: AppPage) => void }) {
  const { user } = useApp();
  const [summary, setSummary] = useState<InsightsSummary | null>(null);
  useEffect(() => { void api.getInsightsSummary().then(setSummary).catch(() => setSummary(null)); }, []);
  return (
    <div>
      <Intro eyebrow="Workspace" title="Achieve" sub={`Track your progress, ${user?.first_name?.split(' ')[0] || 'and review'}.`} icon="achieve"
             action={<button className="btn btn-sm" onClick={() => go('review')}>Weekly review <Icon name="next" size={14} /></button>} />
      <div className="metric-grid">
        <div className="metric-card"><span className="metric-head"><Icon name="check" size={14} /> Completed</span><span className="metric-value">{summary?.completed_this_week ?? '—'}</span><span className="metric-note">this week</span></div>
        <div className="metric-card"><span className="metric-head"><Icon name="focus" size={14} /> Focus</span><span className="metric-value">{summary ? `${summary.focus_minutes_this_week}m` : '—'}</span><span className="metric-note">this week</span></div>
        <div className="metric-card"><span className="metric-head"><Icon name="habit" size={14} /> Habits</span><span className="metric-value">{summary?.habit_completions ?? '—'}</span><span className="metric-note">check-ins</span></div>
        <div className="metric-card"><span className="metric-head"><Icon name="deadline" size={14} /> Overdue</span><span className="metric-value">{summary?.overdue_count ?? '—'}</span><span className="metric-note">needs attention</span></div>
      </div>
      <Section title="Progress & planning">
        <TileGrid tiles={[
          { key: 'review', icon: 'routine', title: 'Weekly review', hint: 'Real data, saved history', page: 'review' },
          { key: 'insights', icon: 'insight', title: 'Insights', hint: 'Descriptive statistics', page: 'insights' },
          { key: 'courses', icon: 'course', title: 'Courses', hint: 'Grades and coursework', page: 'courses' },
          { key: 'projects', icon: 'project', title: 'Projects', hint: 'Milestones and tasks', page: 'projects' },
          { key: 'planner', icon: 'calendar', title: 'Daily plan', hint: 'Completed time blocks', page: 'planner' },
          { key: 'items', icon: 'task', title: 'Completed work', hint: 'Finished items', page: 'items' },
        ]} go={go} />
      </Section>
      {summary?.note && <div className="banner"><Icon name="sparkles" size={16} /><span>{summary.note}</span></div>}
    </div>
  );
}

export function MoreHome({ go }: { go: (page: AppPage) => void }) {
  const { user } = useApp();
  return (
    <div>
      <Intro eyebrow="Workspace" title="More" sub="Configuration, data and support." icon="settings" />
      <Section title="Preferences">
        <TileGrid tiles={[
          { key: 'settings', icon: 'settings', title: 'Settings', hint: 'Timezone and availability', page: 'settings' },
          { key: 'appearance', icon: 'sparkles', title: 'Personalization', hint: 'Themes and card styles', page: 'appearance' },
          { key: 'notifications', icon: 'bell', title: 'Notifications', hint: 'Reminder history', page: 'notifications' },
        ]} go={go} />
      </Section>
      <Section title="Data & integrations">
        <TileGrid tiles={[
          { key: 'backup', icon: 'backup', title: 'Backup & restore', hint: 'Export your data', page: 'backup' },
          { key: 'spaces', icon: 'cloud', title: 'Integrations', hint: user?.google_calendar_connected ? 'Google Calendar linked' : 'Spaces and calendar', page: 'spaces' },
          { key: 'search', icon: 'search', title: 'Search', hint: 'Find anything', page: 'search' },
          { key: 'achieve', icon: 'achieve', title: 'Achieve', hint: 'Progress and reviews', page: 'achieveHome' },
        ]} go={go} />
      </Section>
      <div className="banner"><Icon name="help" size={16} /><span>ChronoMate — a Telegram-native calendar and academic organizer. Built for focus, not noise.</span></div>
    </div>
  );
}
