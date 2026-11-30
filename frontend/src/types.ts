export type ItemType = 'event' | 'assignment' | 'exam' | 'task';
export type ItemPriority = 'low' | 'medium' | 'high' | 'urgent';
export type ItemStatus = 'pending' | 'in_progress' | 'completed' | 'cancelled';
export type GoogleSyncStatus = 'not_linked' | 'synced' | 'pending_push' | 'error';

export interface Folder {
  id: string;
  name: string;
  parent_id: string | null;
  attachment_count: number;
  child_count: number;
  created_at: string;
  updated_at: string;
}

export interface StorageExtensionUsage {
  extension: string;
  file_count: number;
  used_bytes: number;
}

export interface StorageUsage {
  used_bytes: number;
  quota_bytes: number;
  free_bytes: number;
  file_count: number;
  by_extension: StorageExtensionUsage[];
}

export interface Attachment {
  id: string;
  item_id: string;
  folder_id: string | null;
  display_name: string;
  original_filename: string;
  mime_type: string;
  file_extension: string;
  size_bytes: number;
  sha256_checksum?: string;
  purpose?: AttachmentPurpose;
  created_at: string;
  preview_url: string;
  download_url: string;
  previewable?: boolean;
}

export interface CalendarItem {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  item_type: ItemType;
  priority: ItemPriority;
  status: ItemStatus;
  start_at: string | null;
  end_at: string | null;
  due_at: string | null;
  all_day: boolean;
  timezone: string;
  course_name: string | null;
  location: string | null;
  release_at: string | null;
  submission_link: string | null;
  notes: string | null;
  checklist: ChecklistItem[];
  course_id: string | null;
  grade: number | null;
  max_grade: number | null;
  grade_weight: number | null;
  series_id: string | null;
  recurrence_rule: string | null;
  is_occurrence: boolean;
  is_exception: boolean;
  google_event_id?: string | null;
  google_sync_status: GoogleSyncStatus;
  created_at: string;
  updated_at: string;
  attachments: Attachment[];
}

export interface AttachmentGroup {
  item_id: string;
  item_title: string;
  item_type: ItemType;
  attachments: Attachment[];
}

export interface DateSummary {
  total: number;
  events: number;
  assignments: number;
  exams: number;
  tasks: number;
  completed: number;
  pending: number;
  total_attachments: number;
}

export interface ReminderSummary {
  id: string;
  item_id: string;
  remind_at: string;
  status: ItemStatus;
  channel: string;
}

export interface DateDetail {
  date: string;
  timezone: string;
  items: CalendarItem[];
  attachments_by_item: AttachmentGroup[];
  reminders: ReminderSummary[];
  summary: DateSummary;
}

export interface UserProfile {
  id: string;
  telegram_id: number;
  username: string | null;
  first_name: string | null;
  last_name: string | null;
  timezone: string;
  google_calendar_connected: boolean;
}

export interface ItemCreate {
  title: string;
  description?: string | null;
  item_type?: ItemType;
  priority?: ItemPriority;
  start_at?: string | null;
  end_at?: string | null;
  due_at?: string | null;
  all_day?: boolean;
  timezone?: string | null;
  course_name?: string | null;
  location?: string | null;
  remind_at?: string | null;
  release_at?: string | null;
  submission_link?: string | null;
  notes?: string | null;
  checklist?: ChecklistItem[];
  course_id?: string | null;
}

export interface RecurringItemCreate extends ItemCreate {
  recurrence_rule: string;
}

export interface ItemUpdate extends Partial<ItemCreate> {
  status?: ItemStatus;
}

export interface NaturalLanguageResult {
  parsed: ItemCreate;
  confidence: number;
  created_item?: CalendarItem | null;
}

export type AttachmentPurpose = 'instructions' | 'reference' | 'draft' | 'final';

export interface ChecklistItem {
  id: string;
  text: string;
  done: boolean;
}

export interface WorkspaceFileGroup {
  purpose: AttachmentPurpose;
  attachments: Attachment[];
}

export interface WorkspaceProgress {
  total: number;
  done: number;
  percent: number;
}

export interface AssignmentWorkspace {
  item_id: string;
  title: string;
  item_type: ItemType;
  course_name: string | null;
  description: string | null;
  release_at: string | null;
  due_at: string | null;
  priority: ItemPriority;
  status: ItemStatus;
  notes: string | null;
  submission_link: string | null;
  checklist: ChecklistItem[];
  progress: WorkspaceProgress;
  files_by_purpose: WorkspaceFileGroup[];
}

export interface FocusAttachment {
  id: string;
  display_name: string;
  file_extension: string;
  download_url: string;
}

export interface FocusSession {
  id: string;
  user_id: string;
  item_id: string | null;
  item_title: string | null;
  item_notes: string | null;
  files: FocusAttachment[];
  status: 'active' | 'paused' | 'completed' | 'cancelled';
  planned_minutes: number;
  break_minutes: number;
  started_at: string;
  paused_at: string | null;
  resumed_at: string | null;
  ended_at: string | null;
  elapsed_seconds: number;
  remaining_seconds: number;
}

export interface FocusSettings {
  session_minutes: number;
  break_minutes: number;
  record_completed: boolean;
}

export type PlanningMode = 'student' | 'professional' | 'personal' | 'creator';

export interface Workspace {
  id: string;
  owner_id: string;
  name: string;
  description: string | null;
  my_role: 'owner' | 'admin' | 'editor' | 'viewer';
  member_count: number;
}

export interface WorkspaceDetail {
  workspace: Workspace;
  members: { user_id: string; role: string; telegram_id: number | null; username: string | null }[];
  invitations: { id: string; identifier: string; role: string; token: string; status: string }[];
  items: { item_id: string; title: string; item_type: string; due_at: string | null; permission: string }[];
  comments: { id: string; item_id: string; user_id: string; body: string; created_at: string }[];
  activity: { id: string; actor_id: string; action: string; target: string | null; created_at: string }[];
}

export interface Note {
  id: string;
  user_id: string;
  title: string;
  content: string;
  tags: string[];
  folder: string | null;
  favorite: boolean;
  created_at: string;
  updated_at: string;
  links: { target_type: string; target_id: string }[];
}

export interface DeadlineRisk {
  item_id: string;
  title: string;
  due_at: string;
  hours_remaining: number;
  estimated_hours: number;
  available_hours: number;
  risk_score: number;
  level: 'low' | 'medium' | 'high' | 'critical';
  explanation: string;
}

export interface Suggestion {
  key: string;
  kind: string;
  title: string;
  message: string;
  action: string | null;
  item_id: string | null;
}

export interface SuggestionList {
  suggestions: Suggestion[];
}

export interface InsightsSummary {
  completed_this_week: number;
  focus_minutes_this_week: number;
  planned_blocks: number;
  habit_completions: number;
  overdue_count: number;
  note: string;
}

export interface ReviewItem {
  id: string;
  title: string;
  date: string | null;
}

export interface ReviewPreview {
  week_start: string;
  week_end: string;
  completed_count: number;
  overdue: ReviewItem[];
  upcoming: ReviewItem[];
  unfinished_priorities: ReviewItem[];
  focus_minutes: number;
  habit_completions: number;
  workload_by_day: Record<string, number>;
  note: string;
}

export interface ReviewResponse {
  id: string;
  week_start: string;
  notes: string | null;
  priorities: string[];
  created_at: string;
}

export interface Project {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  status: 'active' | 'paused' | 'completed' | 'archived';
  priority: string;
  start_date: string | null;
  target_date: string | null;
  color: string;
  notes: string | null;
  task_count: number;
  completed_tasks: number;
  milestone_count: number;
  progress: number;
}

export interface Milestone {
  id: string;
  project_id: string;
  title: string;
  due_date: string | null;
  completed_at: string | null;
}

export interface ProjectWorkspace {
  project: Project;
  milestones: Milestone[];
  tasks: { id: string; title: string; status: string; due_at: string | null; priority: string }[];
  blocked: { task_id: string; title: string; waiting_on: string[] }[];
}

export interface Habit {
  id: string;
  user_id: string;
  name: string;
  category: string | null;
  frequency_type: 'daily' | 'weekly' | 'custom';
  interval_days: number;
  target_count: number;
  reminder_times: string[];
  color: string;
  status: 'active' | 'paused' | 'archived';
  vacation_mode: boolean;
  notes: string | null;
  today_count: number;
  streak: number;
}

export interface HabitStats {
  habit_id: string;
  completion_rate_30d: number;
  weekly_progress: number;
  monthly_progress: number;
  current_streak: number;
  longest_streak: number;
  missed_days: number;
  skipped_days: number;
  heatmap: { date: string; count: number; skipped: boolean }[];
}

export interface Routine {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  steps: { title: string; minutes: number; note?: string }[];
}

export interface Semester {
  id: string;
  user_id: string;
  name: string;
  start_date: string;
  end_date: string;
  notes: string | null;
  course_count: number;
}

export interface Course {
  id: string;
  user_id: string;
  semester_id: string | null;
  name: string;
  code: string | null;
  instructor: string | null;
  description: string | null;
  color: string;
  notes: string | null;
  grade_config: Record<string, number>;
  item_count: number;
}

export interface GradeCategory {
  category: string;
  weight: number;
  earned: number;
  possible: number;
  percent: number | null;
}

export interface GradeSummary {
  course_id: string;
  course_name: string;
  assessed_weight: number;
  remaining_weight: number;
  current_percent: number | null;
  estimated_final_percent: number | null;
  categories: GradeCategory[];
  note: string | null;
}

export interface CourseItemSummary {
  id: string;
  title: string;
  item_type: ItemType;
  due_at: string | null;
  status: string;
  grade: number | null;
  max_grade: number | null;
  grade_weight: number | null;
  attachments: number;
}

export interface CourseWorkspace {
  course: Course;
  items: CourseItemSummary[];
  grades: GradeSummary | null;
}

export interface StudyTaskDraft {
  title: string;
  due_at: string;
  minutes: number;
  description: string | null;
}

export interface ExamPrepDraft {
  exam_item_id: string;
  exam_title: string;
  exam_at: string | null;
  course_name: string | null;
  tasks: StudyTaskDraft[];
  note: string;
}

export interface ExamPlanTask {
  id: string;
  title: string;
  due_at: string | null;
  status: string;
  description: string | null;
}

export interface ExamPlanResponse {
  id: string;
  exam_item_id: string;
  title: string;
  notes: string | null;
  tasks: ExamPlanTask[];
  total: number;
  completed: number;
  percent: number;
}

export interface SyllabusCandidate {
  index: number;
  title: string;
  item_type: ItemType;
  due_at: string | null;
  course_name: string | null;
  priority: ItemPriority;
  description: string | null;
  confidence: number;
  warnings: string[];
}

export interface SyllabusPreview {
  filename: string;
  candidates: SyllabusCandidate[];
  skipped: number;
  warnings: string[];
}

export interface WorkloadSummary {
  available_hours: number;
  scheduled_hours: number;
  remaining_hours: number;
  pressure: 'low' | 'medium' | 'high';
  warnings: string[];
}

export interface SuggestedBlock {
  item_id: string | null;
  title: string;
  start_at: string;
  end_at: string;
  duration_minutes: number;
  reason: string;
}

export interface UnscheduledItem {
  item_id: string;
  title: string;
  reason: string;
}

export interface PlanSuggestion {
  plan_date: string;
  timezone: string;
  blocks: SuggestedBlock[];
  unscheduled: UnscheduledItem[];
  workload: WorkloadSummary;
}

export interface TimeBlockResponse {
  id: string;
  plan_id: string | null;
  item_id: string | null;
  title: string;
  start_at: string;
  end_at: string;
  source: 'manual' | 'suggested';
}

export interface PlanResponse {
  plan_date: string;
  notes: string | null;
  blocks: TimeBlockResponse[];
  workload: WorkloadSummary;
}

export interface NotificationItem {
  id: string;
  item_id: string;
  item_title: string;
  remind_at: string;
  status: 'pending' | 'processing' | 'sent' | 'failed' | 'cancelled';
  retry_count: number;
  next_retry_at: string | null;
  last_error: string | null;
  sent_at: string | null;
}

export interface NotificationList {
  total: number;
  items: NotificationItem[];
}

export interface BackupRecord {
  id: string;
  created_at: string;
  size_bytes: number;
  sha256_checksum: string;
  details: Record<string, number>;
  download_url: string;
}

export interface RestorePreview {
  format: string;
  version: number;
  exported_at: string | null;
  items: number;
  attachments: number;
  reminders: number;
  focus_sessions: number;
  conflicts: number;
  warnings: string[];
}

export interface SearchResult {
  entity: 'item' | 'attachment';
  id: string;
  title: string;
  snippet: string | null;
  date: string | null;
  item_id: string | null;
  item_title: string | null;
  type: string | null;
  status: string | null;
}

export interface SearchResponse {
  query: string;
  total: number;
  results: SearchResult[];
  history: string[];
}

export interface NotificationPrefs {
  reminders_enabled: boolean;
  daily_digest: boolean;
  weekly_review: boolean;
  quiet_hours_start: string | null;
  quiet_hours_end: string | null;
}

export interface OnboardingStatus {
  completed: boolean;
  timezone: string;
  language: string;
  planning_mode: PlanningMode | null;
  working_hours_start: string;
  working_hours_end: string;
  buffer_minutes: number;
  notification_prefs: NotificationPrefs;
  dashboard_config: Record<string, string | boolean>;
}

export interface DeadlineSettings {
  enabled: boolean;
  upcoming_hours: Partial<Record<ItemType, number>>;
  cluster_window_hours: number;
  cluster_min_items: number;
}

export interface DeadlineWarning {
  id: string;
  kind: 'upcoming' | 'overdue' | 'cluster';
  item_id: string | null;
  title: string;
  due_at: string | null;
  hours_until_due: number | null;
  severity: 'info' | 'warning' | 'critical';
  message: string;
  suggestions: string[];
}

export interface DeadlineAnalysis {
  generated_at: string;
  timezone: string;
  warnings: DeadlineWarning[];
  overdue: number;
  upcoming: number;
  clusters: number;
}

export type AppPage =
  | 'dashboard' | 'planHome' | 'focusHome' | 'libraryHome' | 'achieveHome' | 'moreHome'
  | 'calendar' | 'date' | 'items' | 'files' | 'search' | 'planner' | 'courses'
  | 'projects' | 'habits' | 'review' | 'notes' | 'insights' | 'spaces'
  | 'deadlines' | 'focus' | 'notifications' | 'backup' | 'appearance' | 'settings';

export type Theme = 'light' | 'dark';
export type ThemeMode = 'system' | 'light' | 'dark';
export type CardStyle = 'classic' | 'compact' | 'vivid' | 'minimal';
export type ColorToken = 'indigo' | 'violet' | 'emerald' | 'amber' | 'rose' | 'sky' | 'slate';

export interface PersonalizationPreferences {
  theme: ThemeMode;
  card_style: CardStyle;
  category_colors: Record<string, ColorToken>;
  calendar_density: 'comfortable' | 'compact';
  dashboard_layout: 'overview' | 'focus' | 'agenda';
  show_attachment_indicators: boolean;
  reduce_motion: boolean;
  high_contrast: boolean;
  larger_text: boolean;
}
export type ViewMode = 'month' | 'week' | 'day' | 'agenda';
