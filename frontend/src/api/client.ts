/** Typed API client for the ChronoMate FastAPI backend. */

import type {
  AssignmentWorkspace,
  Attachment,
  BackupRecord,
  Course,
  CourseItemSummary,
  CourseWorkspace,
  ExamPlanResponse,
  ExamPrepDraft,
  GradeSummary,
  Habit,
  HabitStats,
  Milestone,
  Project,
  ProjectWorkspace,
  ReviewPreview,
  Workspace,
  WorkspaceDetail,
  ReviewResponse,
  Routine,
  RestorePreview,
  AttachmentPurpose,
  CalendarItem,
  DateDetail,
  Folder,
  StorageUsage,
  DeadlineAnalysis,
  DeadlineRisk,
  DeadlineSettings,
  FocusSession,
  FocusSettings,
  ItemCreate,
  ItemUpdate,
  NaturalLanguageResult,
  NotificationItem,
  PlanResponse,
  PlanSuggestion,
  Semester,
  SuggestionList,
  SyllabusPreview,
  InsightsSummary,
  Note,
  NotificationList,
  NotificationPrefs,
  OnboardingStatus,
  PersonalizationPreferences,
  RecurringItemCreate,
  SearchResponse,
  UserProfile,
} from '@/types';
import { getInitData } from '@/telegram';

// When hosted (tunnel/Netlify), call the API on the same origin — the unified
// proxy-server.js forwards /api/* to FastAPI. Locally, use the dev API port.
const configuredBase = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '');
const isLocal = typeof window !== 'undefined'
  && ['localhost', '127.0.0.1'].includes(window.location.hostname);
const BASE = configuredBase
  || (isLocal ? 'http://localhost:8000' : (typeof window !== 'undefined' ? window.location.origin : 'http://localhost:8000'));
const PREFIX = `${BASE}/api/v1`;

/** Turn an API-relative URL (e.g. an attachment download_url) into an absolute one. */
export function apiUrl(path: string): string {
  return path.startsWith('http') ? path : `${BASE}${path}`;
}

/** Return the link only if it is an absolute http(s) URL; blocks javascript:/data: links. */
export function safeExternalUrl(link: string | null | undefined): string | null {
  if (!link) return null;
  try {
    const url = new URL(link.trim());
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : null;
  } catch {
    return null;
  }
}
const TOKEN_KEY = 'chronomate_token';

let accessToken: string | null = localStorage.getItem(TOKEN_KEY);

export function setToken(token: string | null): void {
  accessToken = token;
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export function getToken(): string | null {
  return accessToken;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...(options.headers as Record<string, string>) };
  if (accessToken) headers['Authorization'] = `Bearer ${accessToken}`;
  if (options.body && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }

  let response: Response;
  try {
    response = await fetch(`${PREFIX}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(0, 'Cannot reach ChronoMate server. Check your connection.');
  }

  if (response.status === 401) {
    setToken(null);
    throw new ApiError(401, 'Session expired. Please reopen the Mini App.');
  }
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  async authenticate(): Promise<{ access_token: string; user: UserProfile }> {
    const initData = getInitData();
    if (!initData) throw new ApiError(0, 'Telegram initData is unavailable. Open this app inside Telegram.');
    const result = await request<{ access_token: string; user: UserProfile }>('/auth/telegram', {
      method: 'POST',
      body: JSON.stringify({ init_data: initData }),
    });
    setToken(result.access_token);
    return result;
  },

  me: () => request<UserProfile>('/auth/me'),
  updateMe: (timezone: string) =>
    request<UserProfile>('/auth/me', { method: 'PATCH', body: JSON.stringify({ timezone }) }),

  listItems: (params?: Record<string, string>) =>
    request<CalendarItem[]>(`/items${params ? `?${new URLSearchParams(params)}` : ''}`),
  createItem: (body: ItemCreate) =>
    request<CalendarItem>('/items', { method: 'POST', body: JSON.stringify(body) }),
  createRecurring: (body: RecurringItemCreate) =>
    request<CalendarItem[]>('/items/recurring', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  getSeries: (seriesId: string) => request<CalendarItem[]>(`/items/series/${seriesId}`),
  updateSeries: (seriesId: string, body: ItemUpdate) =>
    request<CalendarItem[]>(`/items/series/${seriesId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  deleteSeries: (seriesId: string) =>
    request<void>(`/items/series/${seriesId}`, { method: 'DELETE' }),
  updateOccurrence: (itemId: string, body: ItemUpdate) =>
    request<CalendarItem>(`/items/${itemId}/occurrence`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  cancelOccurrence: (itemId: string) =>
    request<CalendarItem>(`/items/${itemId}/cancel-occurrence`, { method: 'POST' }),
  parseItem: (text: string, create = false, timezone?: string) =>
    request<NaturalLanguageResult>('/items/parse', {
      method: 'POST',
      body: JSON.stringify({ text, create, timezone }),
    }),
  getItem: (id: string) => request<CalendarItem>(`/items/${id}`),
  updateItem: (id: string, body: ItemUpdate) =>
    request<CalendarItem>(`/items/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  completeItem: (id: string) => request<CalendarItem>(`/items/${id}/complete`, { method: 'POST' }),
  deleteItem: (id: string) => request<void>(`/items/${id}`, { method: 'DELETE' }),

  getWorkspace: (id: string) => request<AssignmentWorkspace>(`/items/${id}/workspace`),
  addChecklistItem: (id: string, text: string) =>
    request<CalendarItem>(`/items/${id}/checklist`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  toggleChecklistItem: (id: string, stepId: string) =>
    request<CalendarItem>(`/items/${id}/checklist/${stepId}`, { method: 'PATCH' }),
  removeChecklistItem: (id: string, stepId: string) =>
    request<CalendarItem>(`/items/${id}/checklist/${stepId}`, { method: 'DELETE' }),

  getDateDetail: (date: string, tz?: string) =>
    request<DateDetail>(`/dates/${date}${tz ? `?tz=${encodeURIComponent(tz)}` : ''}`),

  listAttachments: (search?: string) =>
    request<Attachment[]>(`/attachments${search ? `?search=${encodeURIComponent(search)}` : ''}`),
  listItemAttachments: (itemId: string) => request<Attachment[]>(`/items/${itemId}/attachments`),
  uploadAttachment: async (
    itemId: string,
    file: File,
    displayName?: string,
    purpose?: AttachmentPurpose,
  ) => {
    const form = new FormData();
    form.append('file', file);
    if (displayName) form.append('display_name', displayName);
    if (purpose) form.append('purpose', purpose);
    return request<Attachment>(`/items/${itemId}/attachments`, { method: 'POST', body: form });
  },
  renameAttachment: (id: string, displayName: string) =>
    request<Attachment>(`/attachments/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ display_name: displayName }),
    }),
  setAttachmentPurpose: (id: string, purpose: AttachmentPurpose) =>
    request<Attachment>(`/attachments/${id}/purpose`, {
      method: 'PATCH',
      body: JSON.stringify({ purpose }),
    }),
  deleteAttachment: (id: string) => request<void>(`/attachments/${id}`, { method: 'DELETE' }),

  listFolders: () => request<Folder[]>('/folders'),
  createFolder: (body: { name: string; parent_id?: string | null }) =>
    request<Folder>('/folders', { method: 'POST', body: JSON.stringify(body) }),
  renameFolder: (id: string, body: { name?: string; parent_id?: string | null }) =>
    request<Folder>(`/folders/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteFolder: (id: string) => request<void>(`/folders/${id}`, { method: 'DELETE' }),
  moveAttachmentToFolder: (id: string, folder_id: string | null) =>
    request<Attachment>(`/attachments/${id}/folder`, {
      method: 'PATCH', body: JSON.stringify({ folder_id }),
    }),
  getStorageUsage: () => request<StorageUsage>('/storage/usage'),

  listWorkspaces: () => request<Workspace[]>('/workspaces'),
  createWorkspace: (body: { name: string; description?: string }) =>
    request<Workspace>('/workspaces', { method: 'POST', body: JSON.stringify(body) }),
  getSharedWorkspace: (id: string) => request<WorkspaceDetail>(`/workspaces/${id}`),
  inviteToWorkspace: (id: string, identifier: string, role: string) =>
    request<{ token: string }>(`/workspaces/${id}/invitations`, {
      method: 'POST', body: JSON.stringify({ identifier, role }),
    }),
  shareItem: (workspaceId: string, itemId: string, permission = 'view') =>
    request<{ item_id: string }>(`/workspaces/${workspaceId}/items`, {
      method: 'POST', body: JSON.stringify({ item_id: itemId, permission }),
    }),
  addWorkspaceComment: (workspaceId: string, itemId: string, body: string) =>
    request<{ id: string }>(`/workspaces/${workspaceId}/items/${itemId}/comments`, {
      method: 'POST', body: JSON.stringify({ body }),
    }),

  listNotes: () => request<Note[]>('/notes'),
  createNote: (body: Partial<Note>) => request<Note>('/notes', { method: 'POST', body: JSON.stringify(body) }),
  updateNote: (id: string, body: Partial<Note>) =>
    request<Note>(`/notes/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteNote: (id: string) => request<void>(`/notes/${id}`, { method: 'DELETE' }),
  searchNotes: (q: string) => request<{ total: number; results: Note[] }>(`/notes/search?q=${encodeURIComponent(q)}`),
  exportNote: (id: string) => request<string>(`/notes/${id}/export`),
  addNoteLink: (id: string, target_type: string, target_id: string) =>
    request<Note>(`/notes/${id}/links`, {
      method: 'POST', body: JSON.stringify({ target_type, target_id }),
    }),

  getDeadlineRisks: () => request<DeadlineRisk[]>('/insights/deadline-risk'),
  getSuggestions: () => request<SuggestionList>('/insights/suggestions'),
  dismissSuggestion: (key: string) =>
    request<void>(`/insights/suggestions/${encodeURIComponent(key)}/dismiss`, { method: 'POST' }),
  getInsightsSummary: () => request<InsightsSummary>('/insights/summary'),

  getReviewPreview: () => request<ReviewPreview>('/reviews/preview'),
  saveReview: (body: { week_start: string; notes?: string; priorities?: string[] }) =>
    request<ReviewResponse>('/reviews', { method: 'POST', body: JSON.stringify(body) }),
  listReviews: () => request<ReviewResponse[]>('/reviews'),

  listProjects: () => request<Project[]>('/projects'),
  createProject: (body: Partial<Project>) => request<Project>('/projects', { method: 'POST', body: JSON.stringify(body) }),
  getProject: (id: string) => request<ProjectWorkspace>(`/projects/${id}`),
  deleteProject: (id: string) => request<void>(`/projects/${id}`, { method: 'DELETE' }),
  addMilestone: (projectId: string, body: { title: string; due_date?: string }) =>
    request<Milestone>(`/projects/${projectId}/milestones`, { method: 'POST', body: JSON.stringify(body) }),
  addDependency: (taskId: string, dependsOnId: string) =>
    request<{ status: string }>('/projects/dependencies', {
      method: 'POST', body: JSON.stringify({ task_id: taskId, depends_on_id: dependsOnId }),
    }),
  removeDependency: (taskId: string) => request<void>(`/projects/dependencies/${taskId}`, { method: 'DELETE' }),

  listHabits: () => request<Habit[]>('/habits'),
  createHabit: (body: Partial<Habit>) => request<Habit>('/habits', { method: 'POST', body: JSON.stringify(body) }),
  deleteHabit: (id: string) => request<void>(`/habits/${id}`, { method: 'DELETE' }),
  logHabit: (id: string, body: { log_date: string; count: number; skipped?: boolean }) =>
    request<Habit>(`/habits/${id}/log`, { method: 'POST', body: JSON.stringify(body) }),
  getHabitStats: (id: string) => request<HabitStats>(`/habits/${id}/stats`),
  listRoutines: () => request<Routine[]>('/routines'),
  createRoutine: (body: Partial<Routine>) => request<Routine>('/routines', { method: 'POST', body: JSON.stringify(body) }),
  deleteRoutine: (id: string) => request<void>(`/routines/${id}`, { method: 'DELETE' }),

  suggestExamPlan: (examItemId: string, sessions = 4) =>
    request<ExamPrepDraft>('/exam-prep/suggest', {
      method: 'POST',
      body: JSON.stringify({
        exam_item_id: examItemId,
        sessions,
        minutes_per_session: 45,
        days_before: 7,
      }),
    }),
  approveExamPlan: (body: {
    exam_item_id: string; title: string; notes?: string; tasks: ExamPrepDraft['tasks'];
  }) => request<ExamPlanResponse>('/exam-prep/approve', {
    method: 'POST', body: JSON.stringify(body),
  }),
  getExamPlan: (examItemId: string) => request<ExamPlanResponse>(`/exam-prep/${examItemId}`),
  parseSyllabus: async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<SyllabusPreview>('/syllabus/parse', { method: 'POST', body: form });
  },
  importSyllabus: (candidates: Record<string, unknown>[]) =>
    request<CalendarItem[]>('/syllabus/import', {
      method: 'POST',
      body: JSON.stringify({ candidates }),
    }),

  listSemesters: () => request<Semester[]>('/semesters'),
  createSemester: (body: { name: string; start_date: string; end_date: string; notes?: string }) =>
    request<Semester>('/semesters', { method: 'POST', body: JSON.stringify(body) }),
  deleteSemester: (id: string) => request<void>(`/semesters/${id}`, { method: 'DELETE' }),
  listCourses: (semesterId?: string) =>
    request<Course[]>(`/courses${semesterId ? `?semester_id=${semesterId}` : ''}`),
  createCourse: (body: Partial<Course>) =>
    request<Course>('/courses', { method: 'POST', body: JSON.stringify(body) }),
  getCourse: (id: string) => request<CourseWorkspace>(`/courses/${id}`),
  updateCourse: (id: string, body: Partial<Course>) =>
    request<Course>(`/courses/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteCourse: (id: string) => request<void>(`/courses/${id}`, { method: 'DELETE' }),
  getGrades: (id: string) => request<GradeSummary>(`/courses/${id}/grades`),
  updateGrade: (itemId: string, body: {
    grade?: number; max_grade?: number; grade_weight?: number; submitted_at?: string;
  }) => request<CourseItemSummary>(`/items/${itemId}/grade`, {
    method: 'PATCH', body: JSON.stringify(body),
  }),

  suggestPlan: (planDate: string, taskIds: string[], durations: Record<string, number>) =>
    request<PlanSuggestion>('/planner/suggest', {
      method: 'POST',
      body: JSON.stringify({ plan_date: planDate, task_ids: taskIds, durations }),
    }),
  applyPlan: (planDate: string, taskIds: string[], durations: Record<string, number>) =>
    request<PlanResponse>('/planner/apply', {
      method: 'POST',
      body: JSON.stringify({ plan_date: planDate, task_ids: taskIds, durations }),
    }),
  getPlan: (planDate: string) => request<PlanResponse>(`/planner/plans/${planDate}`),
  deleteBlock: (planDate: string, blockId: string) =>
    request<PlanResponse>(`/planner/plans/${planDate}/blocks/${blockId}`, { method: 'DELETE' }),

  listNotifications: (status?: string) =>
    request<NotificationList>(`/notifications${status ? `?status=${status}` : ''}`),
  snoozeNotification: (id: string, minutes = 10) =>
    request<NotificationItem>(`/notifications/${id}/snooze?minutes=${minutes}`, { method: 'POST' }),
  cancelNotification: (id: string) =>
    request<NotificationItem>(`/notifications/${id}/cancel`, { method: 'POST' }),

  listBackups: () => request<{ backups: BackupRecord[] }>('/backup/list'),
  exportBackup: () => request<BackupRecord>('/backup/export', { method: 'POST' }),
  deleteBackup: (id: string) => request<void>(`/backup/${id}`, { method: 'DELETE' }),
  previewRestore: async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return request<RestorePreview>('/backup/restore/preview', { method: 'POST', body: form });
  },
  applyRestore: async (file: File, strategy: string, confirm: boolean) => {
    const form = new FormData();
    form.append('file', file);
    form.append('strategy', strategy);
    form.append('confirm', String(confirm));
    return request<Record<string, number>>('/backup/restore/apply', { method: 'POST', body: form });
  },

  search: (q: string, filters: Record<string, string> = {}) =>
    request<SearchResponse>(
      `/search?${new URLSearchParams({ q, ...filters }).toString()}`,
    ),

  getOnboardingStatus: () => request<OnboardingStatus>('/onboarding/status'),
  completeOnboarding: (body: {
    timezone: string;
    language?: string;
    planning_mode?: string;
    working_hours_start?: string;
    working_hours_end?: string;
    buffer_minutes?: number;
    notification_prefs?: NotificationPrefs;
    dashboard_config?: Record<string, string | boolean>;
    create_sample_data?: boolean;
  }) => request<OnboardingStatus>('/onboarding/complete', {
    method: 'POST',
    body: JSON.stringify(body),
  }),
  getAvailability: () => request<OnboardingStatus>('/availability'),
  updateAvailability: (body: Partial<OnboardingStatus>) =>
    request<OnboardingStatus>('/availability', {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  getPreferences: () => request<PersonalizationPreferences>('/preferences'),
  updatePreferences: (body: Partial<PersonalizationPreferences>) =>
    request<PersonalizationPreferences>('/preferences', {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  getActiveFocus: () => request<FocusSession | null>('/focus/active'),
  startFocus: (itemId?: string | null, sessionMinutes?: number) =>
    request<FocusSession>('/focus/start', {
      method: 'POST',
      body: JSON.stringify({ item_id: itemId ?? null, session_minutes: sessionMinutes ?? null }),
    }),
  focusAction: (id: string, action: 'pause' | 'resume' | 'finish' | 'cancel') =>
    request<FocusSession>(`/focus/${id}/${action}`, { method: 'POST' }),
  getFocusHistory: () => request<FocusSession[]>('/focus/history'),
  getFocusSettings: () => request<FocusSettings>('/focus/settings'),
  updateFocusSettings: (body: Partial<FocusSettings>) =>
    request<FocusSettings>('/focus/settings', {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  getDeadlineAnalysis: () => request<DeadlineAnalysis>('/deadlines/analysis'),
  getDeadlineSettings: () => request<DeadlineSettings>('/deadlines/settings'),
  updateDeadlineSettings: (body: Partial<DeadlineSettings>) =>
    request<DeadlineSettings>('/deadlines/settings', {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  dismissDeadlineWarning: (warningId: string) =>
    request<void>('/deadlines/dismiss', {
      method: 'POST',
      body: JSON.stringify({ warning_id: warningId }),
    }),

  googleAuthorize: () => request<{ authorization_url: string }>('/integrations/google/authorize'),
  googleDisconnect: () => request<void>('/integrations/google/disconnect', { method: 'POST' }),
  googleSync: () =>
    request<{ pushed: number; errors: number; google_events_seen: number }>('/integrations/google/sync', {
      method: 'POST',
    }),
};

export function attachmentDownloadUrl(att: Attachment): string {
  return `${PREFIX}${att.download_url.startsWith('/') ? att.download_url : `/${att.download_url}`}`;
}

export function attachmentPreviewUrl(att: Attachment): string {
  return `${PREFIX}${att.preview_url.startsWith('/') ? att.preview_url : `/${att.preview_url}`}`;
}
