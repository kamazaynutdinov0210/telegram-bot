import { useEffect, useState, type CSSProperties } from 'react';
import { useApp } from '@/context/AppContext';
import { TOKENS } from '@/personalization';
import type {
  CardStyle,
  ColorToken,
  PersonalizationPreferences,
  ThemeMode,
} from '@/types';
import { notify } from '@/telegram';

const THEMES: { value: ThemeMode; label: string }[] = [
  { value: 'system', label: '🌐 System' },
  { value: 'light', label: '☀️ Light' },
  { value: 'dark', label: '🌙 Dark' },
];
const CARD_STYLES: { value: CardStyle; label: string }[] = [
  { value: 'classic', label: 'Classic' },
  { value: 'compact', label: 'Compact' },
  { value: 'vivid', label: 'Vivid' },
  { value: 'minimal', label: 'Minimal' },
];
const COLORS = Object.keys(TOKENS) as ColorToken[];
const CATEGORIES = ['event', 'assignment', 'exam', 'task'];

export function PersonalizationView() {
  const { preferences, savePreferences, showToast } = useApp();
  const [draft, setDraft] = useState<PersonalizationPreferences>(preferences);
  const [saving, setSaving] = useState(false);

  useEffect(() => { setDraft(preferences); }, [preferences]);

  const dirty = JSON.stringify(draft) !== JSON.stringify(preferences);

  function set<K extends keyof PersonalizationPreferences>(
    key: K,
    value: PersonalizationPreferences[K],
  ) {
    setDraft((d) => ({ ...d, [key]: value }));
  }

  async function apply() {
    setSaving(true);
    try {
      await savePreferences(draft);
      showToast('Preferences saved');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not save');
    } finally { setSaving(false); }
  }

  const previewStyle: CSSProperties = {};
  for (const [category, token] of Object.entries(draft.category_colors)) {
    (previewStyle as Record<string, string>)[`--cat-${category}`] = TOKENS[token] ?? TOKENS.indigo;
  }

  return (
    <div>
      <div className="page-title">Personalization</div>
      <div className="page-sub">Make ChronoMate yours. Only predefined styles are allowed.</div>

      <div className="section-title">Live preview</div>
      <div
        data-card-style={draft.card_style}
        data-density={draft.calendar_density}
        data-layout={draft.dashboard_layout}
        data-reduce-motion={String(draft.reduce_motion)}
        data-show-attachments={String(draft.show_attachment_indicators)}
        style={previewStyle}
      >
        <div className="card">
          <div className="row" style={{ gap: 8 }}>
            <span style={{ width: 4, height: 34, borderRadius: 4, background: 'var(--cat-assignment)' }} />
            <div className="grow">
              <div className="small bold">CS301 Lab Report</div>
              <div className="tiny muted">📚 Assignment • Due Friday 17:00</div>
            </div>
            <span className="chip chip-primary event-attachments-chip">📎 2</span>
          </div>
        </div>
      </div>

      <div className="section-title">Theme</div>
      <div className="row wrap">
        {THEMES.map((t) => (
          <button key={t.value} className={`chip ${draft.theme === t.value ? 'chip-primary' : ''}`}
                  onClick={() => set('theme', t.value)}>{t.label}</button>
        ))}
      </div>
      <p className="tiny muted" style={{ marginTop: 6 }}>
        System follows Telegram's light/dark mode and validated theme colors.
      </p>

      <div className="section-title">Event card style</div>
      <div className="row wrap">
        {CARD_STYLES.map((s) => (
          <button key={s.value} className={`chip ${draft.card_style === s.value ? 'chip-primary' : ''}`}
                  onClick={() => set('card_style', s.value)}>{s.label}</button>
        ))}
      </div>

      <div className="section-title">Category colors</div>
      <div className="card">
        {CATEGORIES.map((category) => (
          <div className="row-between" key={category} style={{ padding: '6px 0' }}>
            <span className="small">{category}</span>
            <select className="select" style={{ width: 130 }} value={draft.category_colors[category] ?? 'indigo'}
                    onChange={(e) => set('category_colors', {
                      ...draft.category_colors,
                      [category]: e.target.value as ColorToken,
                    })}>
              {COLORS.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
        ))}
      </div>

      <div className="section-title">Calendar &amp; dashboard</div>
      <div className="card">
        <div className="row-between">
          <span className="small">Calendar density</span>
          <select className="select" style={{ width: 150 }} value={draft.calendar_density}
                  onChange={(e) => set('calendar_density', e.target.value as 'comfortable' | 'compact')}>
            <option value="comfortable">Comfortable</option>
            <option value="compact">Compact</option>
          </select>
        </div>
        <div className="row-between" style={{ marginTop: 10 }}>
          <span className="small">Dashboard layout</span>
          <select className="select" style={{ width: 150 }} value={draft.dashboard_layout}
                  onChange={(e) => set('dashboard_layout', e.target.value as 'overview' | 'focus' | 'agenda')}>
            <option value="overview">Overview</option>
            <option value="focus">Focus</option>
            <option value="agenda">Agenda</option>
          </select>
        </div>
        <div className="row-between" style={{ marginTop: 10 }}>
          <span className="small">Attachment indicators</span>
          <button className={`switch ${draft.show_attachment_indicators ? 'on' : ''}`}
                  onClick={() => set('show_attachment_indicators', !draft.show_attachment_indicators)} />
        </div>
        <div className="row-between" style={{ marginTop: 10 }}>
          <span className="small">Reduce motion</span>
          <button className={`switch ${draft.reduce_motion ? 'on' : ''}`}
                  aria-label="Reduce motion"
                  onClick={() => set('reduce_motion', !draft.reduce_motion)} />
        </div>
        <div className="row-between" style={{ marginTop: 10 }}>
          <span className="small">High contrast</span>
          <button className={`switch ${draft.high_contrast ? 'on' : ''}`}
                  aria-label="High contrast"
                  onClick={() => set('high_contrast', !draft.high_contrast)} />
        </div>
        <div className="row-between" style={{ marginTop: 10 }}>
          <span className="small">Larger text</span>
          <button className={`switch ${draft.larger_text ? 'on' : ''}`}
                  aria-label="Larger text"
                  onClick={() => set('larger_text', !draft.larger_text)} />
        </div>
      </div>

      <button className="btn btn-block" onClick={apply} disabled={!dirty || saving}>
        {saving ? 'Saving…' : dirty ? 'Apply changes' : 'Saved'}
      </button>
    </div>
  );
}
