import { useState } from 'react';
import { api } from '@/api/client';
import { useApp } from '@/context/AppContext';
import type { NotificationPrefs, PlanningMode } from '@/types';
import { notify } from '@/telegram';

const TIMEZONES = [
  'UTC', 'Asia/Singapore', 'Asia/Kuala_Lumpur', 'Asia/Tokyo', 'Asia/Kolkata',
  'Europe/London', 'Europe/Berlin', 'America/New_York', 'America/Chicago',
  'America/Los_Angeles', 'Australia/Sydney',
];
const MODES: { value: PlanningMode; icon: string; label: string; hint: string }[] = [
  { value: 'student', icon: '🎓', label: 'Student', hint: 'Courses, assignments, exams' },
  { value: 'professional', icon: '💼', label: 'Professional', hint: 'Meetings, deadlines, projects' },
  { value: 'personal', icon: '🏠', label: 'Personal', hint: 'Tasks, habits, routines' },
  { value: 'creator', icon: '🎨', label: 'Creator', hint: 'Projects, content, focus' },
];

export function OnboardingWizard() {
  const { user, onboarding, finishOnboarding } = useApp();
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [timezone, setTimezone] = useState(onboarding?.timezone || user?.timezone || 'UTC');
  const [mode, setMode] = useState<PlanningMode>(onboarding?.planning_mode ?? 'personal');
  const [start, setStart] = useState(onboarding?.working_hours_start ?? '09:00');
  const [end, setEnd] = useState(onboarding?.working_hours_end ?? '18:00');
  const [buffer, setBuffer] = useState(onboarding?.buffer_minutes ?? 15);
  const [prefs, setPrefs] = useState<NotificationPrefs>(onboarding?.notification_prefs ?? {
    reminders_enabled: true,
    daily_digest: false,
    weekly_review: false,
    quiet_hours_start: null,
    quiet_hours_end: null,
  });
  const [samples, setSamples] = useState(false);

  async function complete(skip = false) {
    setBusy(true);
    try {
      await api.completeOnboarding({
        timezone,
        language: 'en',
        planning_mode: skip ? 'personal' : mode,
        working_hours_start: skip ? '09:00' : start,
        working_hours_end: skip ? '18:00' : end,
        buffer_minutes: skip ? 15 : buffer,
        notification_prefs: skip ? {
          reminders_enabled: true,
          daily_digest: false,
          weekly_review: false,
          quiet_hours_start: null,
          quiet_hours_end: null,
        } : prefs,
        create_sample_data: !skip && samples,
      });
      await finishOnboarding();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not finish setup');
    } finally { setBusy(false); }
  }

  const total = 5;

  return (
    <div className="app-shell">
      <main className="page" style={{ paddingTop: 40 }}>
        <div className="brand" style={{ marginBottom: 28 }}>
          <div className="brand-mark">⏱</div>
          <div>
            <div className="brand-title">ChronoMate</div>
            <div className="brand-sub">Plan · Focus · Achieve</div>
          </div>
        </div>

        <div className="row" style={{ gap: 4, marginBottom: 24 }}>
          {Array.from({ length: total + 1 }, (_, i) => (
            <div key={i} style={{
              height: 5, flex: 1, borderRadius: 99,
              background: i <= step ? 'var(--primary)' : 'var(--surface-3)',
            }} />
          ))}
        </div>

        {step === 0 && (
          <>
            <div className="page-title">Welcome 👋</div>
            <div className="page-sub">Your calendar, assignments, and focus — all in Telegram.</div>
            <div className="card">
              <div className="small">ChronoMate helps you capture anything from Telegram, plan your days,
                track assignments, stay ahead of deadlines, and focus on what matters.</div>
              <div className="small muted" style={{ marginTop: 10 }}>Setup takes about a minute. You can skip anytime.</div>
            </div>
          </>
        )}

        {step === 1 && (
          <>
            <div className="page-title">Your timezone</div>
            <div className="page-sub">Dates and reminders use this timezone.</div>
            <select className="select" value={timezone} onChange={(e) => setTimezone(e.target.value)}>
              {TIMEZONES.map((z) => <option key={z} value={z}>{z}</option>)}
            </select>
          </>
        )}

        {step === 2 && (
          <>
            <div className="page-title">How will you use it?</div>
            <div className="page-sub">This tailors your starting experience. You can change it later.</div>
            {MODES.map((m) => (
              <button className={`card card-hover ${mode === m.value ? '' : ''}`}
                key={m.value} style={{ width: '100%', textAlign: 'left',
                  borderColor: mode === m.value ? 'var(--primary)' : undefined }}
                onClick={() => setMode(m.value)}>
                <div className="row" style={{ gap: 10 }}>
                  <span style={{ fontSize: 22 }}>{m.icon}</span>
                  <div><div className="small bold">{m.label}</div>
                    <div className="tiny muted">{m.hint}</div></div>
                </div>
              </button>
            ))}
          </>
        )}

        {step === 3 && (
          <>
            <div className="page-title">Working hours</div>
            <div className="page-sub">Used by the planner to find available time.</div>
            <div className="card">
              <div className="row-between"><span className="small">Start</span>
                <input className="input" type="time" value={start} onChange={(e) => setStart(e.target.value)} style={{ width: 130 }} /></div>
              <div className="row-between" style={{ marginTop: 10 }}><span className="small">End</span>
                <input className="input" type="time" value={end} onChange={(e) => setEnd(e.target.value)} style={{ width: 130 }} /></div>
              <div className="row-between" style={{ marginTop: 10 }}><span className="small">Buffer between events</span>
                <input className="input" type="number" min={0} max={120} value={buffer}
                  onChange={(e) => setBuffer(Number(e.target.value))} style={{ width: 90, textAlign: 'center' }} /></div>
            </div>
          </>
        )}

        {step === 4 && (
          <>
            <div className="page-title">Notifications</div>
            <div className="page-sub">Choose how ChronoMate reaches you.</div>
            <div className="card">
              {([
                ['reminders_enabled', 'Reminders'],
                ['daily_digest', 'Daily digest'],
                ['weekly_review', 'Weekly review'],
              ] as const).map(([key, label]) => (
                <div className="row-between" key={key} style={{ padding: '6px 0' }}>
                  <span className="small">{label}</span>
                  <button className={`switch ${prefs[key] ? 'on' : ''}`}
                          onClick={() => setPrefs({ ...prefs, [key]: !prefs[key] })} />
                </div>
              ))}
            </div>
            <div className="card" style={{ marginTop: 12 }}>
              <label className="row" style={{ gap: 8 }}>
                <input type="checkbox" checked={samples} onChange={(e) => setSamples(e.target.checked)} />
                <span className="small">Add 3 clearly-labelled sample items</span>
              </label>
              <div className="tiny muted" style={{ marginTop: 6 }}>Optional — you can delete them anytime.</div>
            </div>
          </>
        )}

        <div className="row" style={{ gap: 10, marginTop: 28 }}>
          {step > 0 && <button className="btn btn-ghost" onClick={() => setStep(step - 1)}>← Back</button>}
          {step < total ? (
            <button className="btn grow" onClick={() => setStep(step + 1)}>Continue</button>
          ) : (
            <button className="btn grow" onClick={() => complete(false)} disabled={busy}>
              {busy ? 'Finishing…' : 'Finish setup'}
            </button>
          )}
        </div>
        <button className="center small muted" style={{ width: '100%', marginTop: 14 }}
                onClick={() => complete(true)} disabled={busy}>Skip for now</button>
      </main>
    </div>
  );
}
