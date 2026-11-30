/** Lightweight, dependency-free icon set. Every glyph inherits currentColor. */

import type { ReactNode } from 'react';

export type IconName =
  | 'home' | 'calendar' | 'focus' | 'library' | 'achieve' | 'more'
  | 'plus' | 'bell' | 'settings' | 'search' | 'back' | 'next' | 'check'
  | 'close' | 'clock' | 'file' | 'note' | 'folder' | 'habit' | 'project'
  | 'sparkles' | 'play' | 'pause' | 'stop' | 'flag' | 'user' | 'cloud'
  | 'backup' | 'help' | 'upload' | 'download' | 'trash' | 'edit' | 'chart'
  | 'course' | 'exam' | 'task' | 'deadline' | 'insight' | 'routine' | 'menu';

const PATHS: Record<IconName, ReactNode> = {
  home: <><path d="M3.5 10.5 12 3.5l8.5 7" /><path d="M5.5 9.5V20h13V9.5" /><path d="M9.5 20v-6h5v6" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="3" /><path d="M7 3v4M17 3v4M3 10h18" /><path d="M8 14h3M8 17.5h6" /></>,
  focus: <><circle cx="12" cy="12" r="8.5" /><circle cx="12" cy="12" r="3.5" /><path d="M12 3.5v3M12 17.5v3M3.5 12h3M17.5 12h3" /></>,
  library: <><path d="M5 4.5h11a3 3 0 0 1 3 3V20H8a3 3 0 0 1-3-3z" /><path d="M5 17a3 3 0 0 1 3-3h11" /><path d="M9 8.5h6" /></>,
  achieve: <><path d="M4 19V5M4 19h16" /><path d="m7 15 4-5 3 3 5-7" /><circle cx="19" cy="6" r="1.4" /></>,
  more: <><circle cx="5.5" cy="12" r="1.4" /><circle cx="12" cy="12" r="1.4" /><circle cx="18.5" cy="12" r="1.4" /></>,
  plus: <><path d="M12 5v14M5 12h14" /></>,
  bell: <><path d="M18 9a6 6 0 0 0-12 0c0 6-2 7-2 7h16s-2-1-2-7" /><path d="M10 20h4" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M19.5 12a7.5 7.5 0 0 0-.1-1.2l2-1.5-2-3.4-2.4 1a7.7 7.7 0 0 0-2.1-1.2L14.6 3H9.4l-.3 2.7a7.7 7.7 0 0 0-2.1 1.2l-2.4-1-2 3.4 2 1.5a7.5 7.5 0 0 0 0 2.4l-2 1.5 2 3.4 2.4-1a7.7 7.7 0 0 0 2.1 1.2l.3 2.7h5.2l.3-2.7a7.7 7.7 0 0 0 2.1-1.2l2.4 1 2-3.4-2-1.5c.06-.4.1-.8.1-1.2Z" /></>,
  search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m15.5 15.5 4.5 4.5" /></>,
  back: <><path d="M14.5 5 8 12l6.5 7" /></>,
  next: <><path d="M9.5 5 16 12l-6.5 7" /></>,
  check: <><path d="m5 12.5 4.5 4.5L19 7.5" /></>,
  close: <><path d="M6 6 18 18M18 6 6 18" /></>,
  clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></>,
  file: <><path d="M6 3.5h7.5L19 9v11.5H6z" /><path d="M13.5 3.5V9H19" /></>,
  note: <><rect x="4" y="4" width="16" height="16" rx="2.5" /><path d="M8 9h8M8 12.5h8M8 16h5" /></>,
  folder: <><path d="M3.5 7a2 2 0 0 1 2-2h4l2 2.5h7a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z" /></>,
  habit: <><path d="M12 21s-7.5-4.6-7.5-9.7A4.3 4.3 0 0 1 12 8.5a4.3 4.3 0 0 1 7.5 2.8C19.5 16.4 12 21 12 21Z" /><path d="m8.5 13 2.2 2.2 4.8-4.8" /></>,
  project: <><rect x="3.5" y="4.5" width="7" height="7" rx="1.8" /><rect x="13.5" y="4.5" width="7" height="7" rx="1.8" /><rect x="3.5" y="14.5" width="7" height="5" rx="1.8" /><rect x="13.5" y="14.5" width="7" height="5" rx="1.8" /></>,
  sparkles: <><path d="m12 3 1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6z" /><path d="m18.5 15 .7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z" /></>,
  play: <><path d="M8 5.5 18 12 8 18.5z" /></>,
  pause: <><path d="M9 5.5v13M15 5.5v13" /></>,
  stop: <><rect x="6" y="6" width="12" height="12" rx="2" /></>,
  flag: <><path d="M5.5 21V4M5.5 5h11l-2 3.5 2 3.5h-11" /></>,
  user: <><circle cx="12" cy="8" r="3.5" /><path d="M5 20c.7-3.5 3.3-5.5 7-5.5s6.3 2 7 5.5" /></>,
  cloud: <><path d="M7.5 18h9.5a4 4 0 0 0 .4-8A6 6 0 0 0 6 9.5 4.3 4.3 0 0 0 7.5 18Z" /><path d="M12 12v5M9.5 14.5 12 12l2.5 2.5" /></>,
  backup: <><path d="M4 12a8 8 0 1 1 2.3 5.7" /><path d="M4 18v-5h5" /><path d="M12 8v4l3 2" /></>,
  help: <><circle cx="12" cy="12" r="8.5" /><path d="M9.6 9.4a2.5 2.5 0 1 1 3.8 2.1c-.9.6-1.4 1-1.4 2" /><path d="M12 17h.01" /></>,
  upload: <><path d="M12 16V4M7.5 8.5 12 4l4.5 4.5" /><path d="M4 16v3.5h16V16" /></>,
  download: <><path d="M12 4v12M7.5 11.5 12 16l4.5-4.5" /><path d="M4 17v3h16v-3" /></>,
  trash: <><path d="M4.5 7h15M9 7V4.5h6V7M6.5 7l1 13h9l1-13" /><path d="M10 11v5M14 11v5" /></>,
  edit: <><path d="M4 20h4l11-11-4-4L4 16z" /><path d="m14 6 4 4" /></>,
  chart: <><path d="M4 20V4M4 20h16" /><rect x="7" y="12" width="3" height="5" rx="1" /><rect x="12" y="8" width="3" height="9" rx="1" /><rect x="17" y="5" width="3" height="12" rx="1" /></>,
  course: <><path d="M3.5 8 12 4l8.5 4L12 12z" /><path d="M7 10v5c0 1.5 2.2 2.7 5 2.7s5-1.2 5-2.7v-5" /></>,
  exam: <><rect x="5" y="3.5" width="14" height="17" rx="2.5" /><path d="M9 3.5v4h6v-4M8.5 11h7M8.5 14.5h5" /></>,
  task: <><rect x="4" y="4" width="16" height="16" rx="3" /><path d="m8 12 2.5 2.5L16 9" /></>,
  deadline: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5.5l3.5 2" /><circle cx="12" cy="12" r="1" fill="currentColor" stroke="none" /></>,
  insight: <><path d="M9 18h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.5 10.9c.7.5 1 1.2 1 2.1h5c0-.9.3-1.6 1-2.1A6 6 0 0 0 12 3Z" /></>,
  routine: <><path d="M4 12a8 8 0 0 1 13.7-5.6M20 12a8 8 0 0 1-13.7 5.6" /><path d="M17.5 3v4.5H13M6.5 21v-4.5H11" /></>,
  menu: <><path d="M4 7h16M4 12h16M4 17h16" /></>,
};

export function Icon({
  name,
  size = 20,
  className = '',
}: {
  name: IconName;
  size?: number;
  className?: string;
}) {
  return (
    <svg
      className={`cm-icon ${className}`}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[name]}
    </svg>
  );
}
