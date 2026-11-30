/** Thin wrapper around the Telegram Mini App WebApp SDK. */

declare global {
  interface Window {
    Telegram?: {
      WebApp: TelegramWebApp;
    };
  }
}

interface TelegramWebApp {
  initData: string;
  initDataUnsafe: {
    user?: { id: number; first_name: string; last_name?: string; username?: string };
    start_param?: string;
  };
  version: string;
  colorScheme: 'light' | 'dark';
  themeParams: Record<string, string>;
  isExpanded: boolean;
  expand(): void;
  close(): void;
  ready(): void;
  sendData(data: string): void;
  showAlert(message: string): void;
  showConfirm(message: string, cb: (ok: boolean) => void): void;
  setHeaderColor(color: string): void;
  setBackgroundColor(color: string): void;
  enableClosingConfirmation(): void;
  disableClosingConfirmation(): void;
  HapticFeedback?: {
    impactOccurred(style: string): void;
    notificationOccurred(style: string): void;
  };
  BackButton?: {
    isVisible: boolean;
    onClick(cb: () => void): void;
    offClick(cb: () => void): void;
    show(): void;
    hide(): void;
  };
  MainButton?: {
    text: string;
    isVisible: boolean;
    isActive: boolean;
    onClick(cb: () => void): void;
    offClick(cb: () => void): void;
    show(): void;
    hide(): void;
    setText(text: string): void;
  };
}

export const webApp = (): TelegramWebApp | null => window.Telegram?.WebApp ?? null;

export function initTelegram(): void {
  const tg = webApp();
  if (!tg) return;
  tg.ready();
  tg.expand();
}

export function getInitData(): string {
  return webApp()?.initData ?? '';
}

export function getTelegramUser() {
  return webApp()?.initDataUnsafe?.user ?? null;
}

export function detectTheme(): 'light' | 'dark' {
  return webApp()?.colorScheme ?? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
}

export function notify(message: string): void {
  const tg = webApp();
  if (tg) tg.showAlert(message);
  else window.alert(message);
}

export function haptic(style: 'light' | 'medium' | 'heavy' | 'success' | 'warning' | 'error' = 'light'): void {
  const fb = webApp()?.HapticFeedback;
  if (!fb) return;
  if (style === 'success' || style === 'warning' || style === 'error') {
    fb.notificationOccurred(style);
  } else {
    fb.impactOccurred(style);
  }
}

let backHandler: (() => void) | null = null;
let mainHandler: (() => void) | null = null;

/** Show or hide Telegram's native Back Button with a single managed handler. */
export function setBackButton(visible: boolean, onClick?: () => void): void {
  const button = webApp()?.BackButton;
  if (!button) return;
  if (backHandler) button.offClick(backHandler);
  backHandler = onClick ?? null;
  if (visible && backHandler) {
    button.onClick(backHandler);
    button.show();
  } else {
    button.hide();
  }
}

/** Show or hide Telegram's native Main Button with a single managed handler. */
export function setMainButton(config: { text: string; onClick: () => void } | null): void {
  const button = webApp()?.MainButton;
  if (!button) return;
  if (mainHandler) button.offClick(mainHandler);
  mainHandler = config?.onClick ?? null;
  if (!config || !mainHandler) {
    button.hide();
    return;
  }
  button.setText(config.text);
  button.onClick(mainHandler);
  button.show();
}
