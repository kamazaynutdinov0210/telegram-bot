import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '@/api/client';
import { useApp } from '@/context/AppContext';
import type { AppPage, CalendarItem, ViewMode } from '@/types';
import { Dashboard } from '@/pages/Dashboard';
import { CalendarView } from '@/pages/CalendarView';
import { DateDetailView } from '@/pages/DateDetailView';
import { ItemsView } from '@/pages/ItemsView';
import { FilesView } from '@/pages/FilesView';
import { DeadlinesView } from '@/pages/DeadlinesView';
import { FocusView } from '@/pages/FocusView';
import { PersonalizationView } from '@/pages/PersonalizationView';
import { SearchView } from '@/pages/SearchView';
import { BackupView } from '@/pages/BackupView';
import { NotificationsView } from '@/pages/NotificationsView';
import { PlannerView } from '@/pages/PlannerView';
import { CoursesView } from '@/pages/CoursesView';
import { ExamPlanView } from '@/components/ExamPlanView';
import { HabitsView } from '@/pages/HabitsView';
import { ProjectsView } from '@/pages/ProjectsView';
import { ReviewView } from '@/pages/ReviewView';
import { NotesView } from '@/pages/NotesView';
import { InsightsView } from '@/pages/InsightsView';
import { SpacesView } from '@/pages/SpacesView';
import { PlanHome, FocusHome, LibraryHome, AchieveHome, MoreHome } from '@/pages/Workspaces';
import { SeriesManager } from '@/components/SeriesManager';
import { OnboardingWizard } from '@/components/OnboardingWizard';
import { CommandPalette, type PaletteCommand } from '@/components/CommandPalette';
import { SettingsView } from '@/pages/SettingsView';
import { EventEditor } from '@/components/EventEditor';
import { AssignmentWorkspaceView } from '@/components/AssignmentWorkspace';
import { QuickCreate } from '@/components/QuickCreate';
import { Modal } from '@/components/ui';
import { Icon, type IconName } from '@/components/Icon';
import { notify, haptic, webApp, setBackButton } from '@/telegram';

type CreateIntent = 'project' | 'note' | 'file' | 'habit' | null;

const NAV: { key: AppPage; icon: IconName; label: string }[] = [
  { key: 'dashboard', icon: 'home', label: 'Home' },
  { key: 'planHome', icon: 'calendar', label: 'Plan' },
  { key: 'focusHome', icon: 'focus', label: 'Focus' },
  { key: 'libraryHome', icon: 'library', label: 'Library' },
  { key: 'achieveHome', icon: 'achieve', label: 'Achieve' },
  { key: 'moreHome', icon: 'more', label: 'More' },
];

const PLAN_PAGES: AppPage[] = ['calendar', 'date', 'items', 'planner', 'courses', 'projects', 'deadlines'];
const FOCUS_PAGES: AppPage[] = ['focus', 'habits'];
const LIBRARY_PAGES: AppPage[] = ['files', 'notes', 'search', 'spaces'];
const ACHIEVE_PAGES: AppPage[] = ['review', 'insights'];
const MORE_PAGES: AppPage[] = ['settings', 'appearance', 'notifications', 'backup'];

function tabFor(page: AppPage): AppPage {
  if (page === 'dashboard') return 'dashboard';
  if (page === 'planHome' || PLAN_PAGES.includes(page)) return 'planHome';
  if (page === 'focusHome' || FOCUS_PAGES.includes(page)) return 'focusHome';
  if (page === 'libraryHome' || LIBRARY_PAGES.includes(page)) return 'libraryHome';
  if (page === 'achieveHome' || ACHIEVE_PAGES.includes(page)) return 'achieveHome';
  return 'moreHome';
}

function parentFor(page: AppPage): AppPage {
  if (PLAN_PAGES.includes(page)) return 'planHome';
  if (FOCUS_PAGES.includes(page)) return 'focusHome';
  if (LIBRARY_PAGES.includes(page)) return 'libraryHome';
  if (ACHIEVE_PAGES.includes(page)) return 'achieveHome';
  if (MORE_PAGES.includes(page)) return 'moreHome';
  return 'dashboard';
}

const HOME_PAGES: AppPage[] = ['dashboard', 'planHome', 'focusHome', 'libraryHome', 'moreHome', 'achieveHome'];

function initialPage(): AppPage {
  const param = (webApp()?.initDataUnsafe?.start_param ?? '').toLowerCase();
  const map: Record<string, AppPage> = {
    plan: 'planHome', focus: 'focusHome', library: 'libraryHome',
    achieve: 'achieveHome', settings: 'settings',
  };
  return map[param] ?? 'dashboard';
}

function todayISO(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export default function App() {
  const { loading, error, onboarding, preferences, savePreferences, reloadUser, toast, showToast } = useApp();
  const [page, setPage] = useState<AppPage>(initialPage);
  const [selectedDate, setSelectedDate] = useState(todayISO());
  const [viewMode, setViewMode] = useState<ViewMode>('month');
  const [refreshKey, setRefreshKey] = useState(0);
  const [editing, setEditing] = useState<{
    item?: CalendarItem;
    date?: string;
    defaultType?: 'event' | 'assignment' | 'exam' | 'task';
  } | null>(null);
  const [attaching, setAttaching] = useState<CalendarItem | null>(null);
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);
  const [seriesId, setSeriesId] = useState<string | null>(null);
  const [examPlan, setExamPlan] = useState<{ id: string; title: string } | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [quickOpen, setQuickOpen] = useState(false);
  const [createIntent, setCreateIntent] = useState<CreateIntent>(null);
  const [attachFile, setAttachFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);

  const go = useCallback((next: AppPage) => setPage(next), []);
  const refresh = useCallback(() => setRefreshKey((k) => k + 1), []);
  const openDate = useCallback((date: string) => { setSelectedDate(date); setPage('date'); }, []);
  const isHome = HOME_PAGES.includes(page);

  useEffect(() => {
    if (isHome) { setBackButton(false); return; }
    setBackButton(true, () => go(parentFor(page)));
    return () => setBackButton(false);
  }, [isHome, page, go]);

  const commands = useMemo<PaletteCommand[]>(() => [
    { id: 'task', label: 'Create task', hint: 'Add a to-do', icon: '✓', run: () => setEditing({ date: selectedDate, defaultType: 'task' }) },
    { id: 'event', label: 'Create event', hint: 'Add a scheduled event', icon: '◷', run: () => setEditing({ date: selectedDate, defaultType: 'event' }) },
    { id: 'assignment', label: 'Create assignment', hint: 'Track coursework', icon: '◈', run: () => setEditing({ date: selectedDate, defaultType: 'assignment' }) },
    { id: 'exam', label: 'Create exam', hint: 'Add an exam', icon: '◇', run: () => setEditing({ date: selectedDate, defaultType: 'exam' }) },
    { id: 'project', label: 'Create project', hint: 'Group related work', icon: '◇', run: () => { setCreateIntent('project'); setPage('projects'); } },
    { id: 'note', label: 'Create note', hint: 'Capture an idea', icon: '▧', run: () => { setCreateIntent('note'); setPage('notes'); } },
    { id: 'upload', label: 'Upload file', hint: 'Private storage', icon: '▣', run: () => { setCreateIntent('file'); setPage('files'); } },
    { id: 'habit', label: 'Create habit', hint: 'Track a routine', icon: '◐', run: () => { setCreateIntent('habit'); setPage('habits'); } },
    { id: 'home', label: 'Go home', hint: 'Daily overview', icon: '⌂', run: () => setPage('dashboard') },
    { id: 'plan', label: 'Open plan', hint: 'Planning workspace', icon: '▦', run: () => setPage('planHome') },
    { id: 'calendar', label: 'Open calendar', hint: 'Month, week, day', icon: '▩', run: () => setPage('calendar') },
    { id: 'today', label: "Open today's plan", hint: 'Date detail', icon: '◷', run: () => openDate(selectedDate) },
    { id: 'planner', label: 'Open daily planner', hint: 'Time blocks', icon: '▤', run: () => setPage('planner') },
    { id: 'courses', label: 'Open courses', hint: 'Semesters and grades', icon: '◈', run: () => setPage('courses') },
    { id: 'projects', label: 'Open projects', hint: 'Milestones', icon: '◇', run: () => setPage('projects') },
    { id: 'review', label: 'Open weekly review', hint: 'Look back', icon: '↻', run: () => setPage('review') },
    { id: 'notes', label: 'Open knowledge vault', hint: 'Notes and links', icon: '▧', run: () => setPage('notes') },
    { id: 'insights', label: 'Open insights', hint: 'Risk and suggestions', icon: '✦', run: () => setPage('insights') },
    { id: 'focus', label: 'Start focus session', hint: 'Focus workspace', icon: '◑', run: () => setPage('focus') },
    { id: 'habits', label: 'Open habits', hint: 'Routines and streaks', icon: '◐', run: () => setPage('habits') },
    { id: 'search', label: 'Search everything', hint: 'Find items and files', icon: '⌕', run: () => setPage('search') },
    { id: 'files', label: 'Open files', hint: 'Private attachments', icon: '▣', run: () => setPage('files') },
    { id: 'deadlines', label: 'Open deadlines', hint: 'Warnings', icon: '◉', run: () => setPage('deadlines') },
    { id: 'settings', label: 'Open settings', hint: 'Preferences', icon: '⚙', run: () => setPage('settings') },
    { id: 'theme', label: 'Change theme', hint: 'Toggle light / dark', icon: '◒', run: () => { void savePreferences({ theme: preferences.theme === 'dark' ? 'light' : 'dark' }); } },
    { id: 'backup', label: 'Open backup', hint: 'Export and restore', icon: '▧', run: () => setPage('backup') },
  ], [openDate, preferences.theme, savePreferences, selectedDate]);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen(true);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  if (loading) return <div className="app-shell"><div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div></div>;

  if (error) {
    return (
      <div className="app-shell">
        <div className="empty" style={{ paddingTop: '30vh' }}>
          <div className="emoji">⚠</div>
          <h3>Couldn't sign you in</h3>
          <p className="small muted">{error}</p>
          <p className="small muted" style={{ marginTop: 10 }}>Open ChronoMate from the bot inside Telegram.</p>
        </div>
      </div>
    );
  }

  if (onboarding && !onboarding.completed) return <OnboardingWizard />;

  async function upload() {
    if (!attaching || !attachFile) return;
    setUploading(true);
    try {
      await api.uploadAttachment(attaching.id, attachFile);
      showToast('File attached');
      setAttaching(null); setAttachFile(null); refresh(); haptic('success');
    } catch (e) { notify(e instanceof Error ? e.message : 'Upload failed'); }
    finally { setUploading(false); }
  }

  const shared = {
    onEdit: (item: CalendarItem) => setEditing({ item }),
    onAttach: (item: CalendarItem) => setAttaching(item),
    onWorkspace: (item: CalendarItem) => setWorkspaceId(item.id),
    onSeries: (item: CalendarItem) => { if (item.series_id) setSeriesId(item.series_id); },
    onExamPrep: (item: CalendarItem) => setExamPlan({ id: item.id, title: item.title }),
    go,
    refreshKey,
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark"><Icon name="sparkles" size={19} /></div>
          <div>
            <div className="brand-title">ChronoMate</div>
            <div className="brand-sub">Plan · Focus · Achieve</div>
          </div>
        </div>
        <div className="row" style={{ gap: 6 }}>
          <button className="icon-btn" onClick={() => setPaletteOpen(true)} aria-label="Command palette"><Icon name="search" size={18} /></button>
          <button className="icon-btn primary-icon" onClick={() => go('notifications')} aria-label="Notifications"><Icon name="bell" size={18} /></button>
          <button className="icon-btn" onClick={() => go('settings')} aria-label="Settings"><Icon name="settings" size={18} /></button>
        </div>
      </header>

      {!isHome && (
        <div className="page" style={{ paddingBottom: 0 }}>
          <div className="subheader">
            <button className="back-btn" onClick={() => go(parentFor(page))}>← Back</button>
          </div>
        </div>
      )}

      <main className="page" style={{ paddingTop: isHome ? undefined : 4 }}>
        {page === 'dashboard' && <Dashboard {...shared} onOpenDate={openDate} onQuickCreate={() => setQuickOpen(true)} />}
        {page === 'planHome' && <PlanHome go={go} />}
        {page === 'focusHome' && <FocusHome go={go} />}
        {page === 'libraryHome' && <LibraryHome go={go} />}
        {page === 'achieveHome' && <AchieveHome go={go} />}
        {page === 'moreHome' && <MoreHome go={go} />}
        {page === 'calendar' && <CalendarView {...shared} mode={viewMode} onModeChange={setViewMode} selected={selectedDate} onSelectDate={setSelectedDate} />}
        {page === 'date' && <DateDetailView date={selectedDate} onEdit={shared.onEdit} onAttach={shared.onAttach} onWorkspace={shared.onWorkspace} onSeries={shared.onSeries} onExamPrep={shared.onExamPrep} refreshKey={refreshKey} />}
        {page === 'items' && <ItemsView {...shared} />}
        {page === 'files' && <FilesView refreshKey={refreshKey} autoOpen={createIntent === 'file'} onIntentHandled={() => setCreateIntent(null)} />}
        {page === 'search' && <SearchView onOpenItem={setWorkspaceId} />}
        {page === 'planner' && <PlannerView />}
        {page === 'courses' && <CoursesView />}
        {page === 'habits' && <HabitsView autoOpen={createIntent === 'habit'} onIntentHandled={() => setCreateIntent(null)} />}
        {page === 'projects' && <ProjectsView autoOpen={createIntent === 'project'} onIntentHandled={() => setCreateIntent(null)} />}
        {page === 'review' && <ReviewView />}
        {page === 'notes' && <NotesView autoOpen={createIntent === 'note'} onIntentHandled={() => setCreateIntent(null)} />}
        {page === 'insights' && <InsightsView />}
        {page === 'spaces' && <SpacesView />}
        {page === 'deadlines' && <DeadlinesView />}
        {page === 'focus' && <FocusView />}
        {page === 'notifications' && <NotificationsView />}
        {page === 'backup' && <BackupView />}
        {page === 'appearance' && <PersonalizationView />}
        {page === 'settings' && <SettingsView onUserChanged={() => void reloadUser()} />}
      </main>

      <nav className="bottom-nav" aria-label="Primary">
        {NAV.slice(0, 3).map((n) => (
          <button key={n.key} className={`nav-item ${tabFor(page) === n.key ? 'active' : ''}`}
                  aria-current={tabFor(page) === n.key ? 'page' : undefined}
                  onClick={() => { go(n.key); haptic(); }}>
            <span className="nav-icon"><Icon name={n.icon} size={19} /></span>
            <span>{n.label}</span>
          </button>
        ))}
        <button className="nav-item nav-create" onClick={() => { setQuickOpen(true); haptic(); }} aria-label="Quick create">
          <span className="nav-icon"><Icon name="plus" size={21} /></span>
          <span>Create</span>
        </button>
        {NAV.slice(3).map((n) => (
          <button key={n.key} className={`nav-item ${tabFor(page) === n.key ? 'active' : ''}`}
                  aria-current={tabFor(page) === n.key ? 'page' : undefined}
                  onClick={() => { go(n.key); haptic(); }}>
            <span className="nav-icon"><Icon name={n.icon} size={19} /></span>
            <span>{n.label}</span>
          </button>
        ))}
      </nav>

      {quickOpen && (
        <QuickCreate
          onClose={() => setQuickOpen(false)}
          onCreate={(type) => {
            if (type === 'project' || type === 'note' || type === 'file' || type === 'habit') {
              setCreateIntent(type);
              go(type === 'project' ? 'projects' : type === 'note' ? 'notes' : type === 'file' ? 'files' : 'habits');
            } else {
              setEditing({ date: selectedDate, defaultType: type });
            }
          }}
        />
      )}

      {paletteOpen && <CommandPalette commands={commands} onClose={() => setPaletteOpen(false)} />}

      {editing && (
        <EventEditor item={editing.item} defaultDate={editing.date} defaultType={editing.defaultType}
                     onClose={() => setEditing(null)} onSaved={refresh} />
      )}
      {examPlan && <ExamPlanView examId={examPlan.id} examTitle={examPlan.title} onClose={() => setExamPlan(null)} onChanged={refresh} />}
      {seriesId && <SeriesManager seriesId={seriesId} onClose={() => setSeriesId(null)} onChanged={refresh} />}
      {workspaceId && <AssignmentWorkspaceView itemId={workspaceId} onClose={() => setWorkspaceId(null)} onChanged={refresh} />}

      {attaching && (
        <Modal title="Attach file" onClose={() => setAttaching(null)}>
          <p className="small muted" style={{ marginBottom: 12 }}>Choose a document to attach to this item.</p>
          <input className="input" type="file" onChange={(e) => setAttachFile(e.target.files?.[0] ?? null)} />
          <button className="btn btn-block" style={{ marginTop: 16 }} onClick={upload} disabled={!attachFile || uploading}>
            {uploading ? 'Uploading…' : 'Attach file'}
          </button>
        </Modal>
      )}

      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  );
}
