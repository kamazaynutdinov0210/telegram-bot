/** Applies token-based personalization to the document. No arbitrary CSS is used. */

import type { ColorToken, PersonalizationPreferences, Theme } from '@/types';
import { detectTheme } from '@/telegram';

export const TOKENS: Record<ColorToken, string> = {
  indigo: '#4f6ef7',
  violet: '#8b5cf6',
  emerald: '#10b981',
  amber: '#f59e0b',
  rose: '#ef4444',
  sky: '#0ea5e9',
  slate: '#64748b',
};

export const DEFAULT_PREFS: PersonalizationPreferences = {
  theme: 'system',
  card_style: 'classic',
  category_colors: { event: 'indigo', assignment: 'violet', exam: 'rose', task: 'emerald' },
  calendar_density: 'comfortable',
  dashboard_layout: 'overview',
  show_attachment_indicators: true,
  reduce_motion: false,
  high_contrast: false,
  larger_text: false,
};

const HEX = /^#[0-9a-fA-F]{6}$/;

function setVar(name: string, value: string) {
  document.documentElement.style.setProperty(name, value);
}

/** Apply preferences; optional Telegram themeParams are used only for 'system'. */
export function applyPreferences(
  prefs: PersonalizationPreferences,
  themeParams: Record<string, string> = {},
) {
  const root = document.documentElement;
  const resolved: Theme = prefs.theme === 'system' ? detectTheme() : prefs.theme;

  root.dataset.theme = resolved;
  root.dataset.cardStyle = prefs.card_style;
  root.dataset.density = prefs.calendar_density;
  root.dataset.layout = prefs.dashboard_layout;
  root.dataset.reduceMotion = String(prefs.reduce_motion);
  root.dataset.showAttachments = String(prefs.show_attachment_indicators);
  root.dataset.highContrast = String(prefs.high_contrast);
  root.dataset.largeText = String(prefs.larger_text);
  root.style.colorScheme = resolved;

  for (const [category, token] of Object.entries(prefs.category_colors)) {
    const color = TOKENS[token as ColorToken];
    if (color) setVar(`--cat-${category}`, color);
  }

  if (prefs.theme === 'system') {
    // Telegram-provided colors are validated as hex before use to avoid injection.
    const mapping: Record<string, string> = {
      bg_color: '--tg-bg',
      text_color: '--tg-text',
      hint_color: '--tg-hint',
      button_color: '--tg-button',
      secondary_bg_color: '--tg-secondary-bg',
    };
    for (const [key, cssVar] of Object.entries(mapping)) {
      const value = themeParams[key];
      if (value && HEX.test(value)) setVar(cssVar, value);
    }
  } else {
    for (const cssVar of ['--tg-bg', '--tg-text', '--tg-hint', '--tg-button', '--tg-secondary-bg']) {
      root.style.removeProperty(cssVar);
    }
  }
}
