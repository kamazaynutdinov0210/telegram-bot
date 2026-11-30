import { useEffect, useState } from 'react';
import { api } from '@/api/client';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';
import type { Theme } from '@/types';

const TIMEZONES = [
  'UTC', 'Asia/Singapore', 'Asia/Kuala_Lumpur', 'Asia/Tokyo', 'Asia/Shanghai',
  'Asia/Kolkata', 'Asia/Dubai', 'Europe/London', 'Europe/Berlin', 'Europe/Paris',
  'America/New_York', 'America/Chicago', 'America/Denver', 'America/Los_Angeles',
  'Australia/Sydney',
];

export function SettingsView({ onUserChanged }: { onUserChanged: () => void }) {
  const { user, preferences, savePreferences, reloadUser, showToast } = useApp();
  const [tz, setTz] = useState(user?.timezone ?? 'UTC');
  const [availability, setAvailability] = useState({
    working_hours_start: '09:00', working_hours_end: '18:00', buffer_minutes: 15,
  });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getAvailability().then((a) => setAvailability({
      working_hours_start: a.working_hours_start,
      working_hours_end: a.working_hours_end,
      buffer_minutes: a.buffer_minutes,
    })).catch(() => undefined);
  }, []);

  async function saveTz() {
    setBusy(true);
    try {
      await api.updateMe(tz);
      await reloadUser();
      onUserChanged();
      showToast('Timezone updated');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  async function connectGoogle() {
    try {
      const { authorization_url } = await api.googleAuthorize();
      window.open(authorization_url, '_blank');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Google Calendar is not configured on the server');
    }
  }

  async function disconnectGoogle() {
    await api.googleDisconnect();
    await reloadUser();
    onUserChanged();
    showToast('Google Calendar disconnected');
  }

  async function syncGoogle() {
    setBusy(true);
    try {
      const result = await api.googleSync();
      showToast(`Synced ${result.pushed} items (${result.errors} errors)`);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Sync failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="page-title">Settings</div>
      <div className="page-sub">Personalize ChronoMate to fit your workflow.</div>

      <div className="section-title">Appearance</div>
      <div className="card">
        <div className="row-between">
          <div>
            <div className="small bold">Theme</div>
            <div className="tiny muted">Choose how ChronoMate looks</div>
          </div>
          <div className="segmented" style={{ margin: 0, width: 170 }}>
            {(['light', 'dark'] as Theme[]).map((t) => (
              <button key={t} className={preferences.theme === t ? 'active' : ''}
                      onClick={() => savePreferences({ theme: t }).catch(() => undefined)}>
                {t === 'light' ? '☀️ Light' : '🌙 Dark'}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="section-title">Preferences</div>
      <div className="card">
        <label className="label">Timezone</label>
        <div className="row">
          <select className="select grow" value={tz} onChange={(e) => setTz(e.target.value)}>
            {TIMEZONES.map((z) => <option key={z} value={z}>{z}</option>)}
          </select>
          <button className="btn btn-sm" onClick={saveTz} disabled={busy || tz === user?.timezone}>Save</button>
        </div>
        <p className="tiny muted" style={{ marginTop: 8 }}>Dates and reminders use this timezone.</p>
      </div>

      <div className="section-title">Availability</div>
      <div className="card">
        <div className="row-between">
          <span className="small">Working hours start</span>
          <input className="input" type="time" style={{ width: 120 }}
                 value={availability.working_hours_start}
                 onChange={(e) => setAvailability({ ...availability, working_hours_start: e.target.value })} />
        </div>
        <div className="row-between" style={{ marginTop: 10 }}>
          <span className="small">Working hours end</span>
          <input className="input" type="time" style={{ width: 120 }}
                 value={availability.working_hours_end}
                 onChange={(e) => setAvailability({ ...availability, working_hours_end: e.target.value })} />
        </div>
        <div className="row-between" style={{ marginTop: 10 }}>
          <span className="small">Buffer between events (min)</span>
          <input className="input" type="number" min={0} max={120} style={{ width: 90, textAlign: 'center' }}
                 value={availability.buffer_minutes}
                 onChange={(e) => setAvailability({ ...availability, buffer_minutes: Number(e.target.value) })} />
        </div>
        <button className="btn btn-block" style={{ marginTop: 12 }} onClick={async () => {
          try {
            await api.updateAvailability(availability);
            showToast('Availability saved');
          } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
        }}>Save availability</button>
        <p className="tiny muted" style={{ marginTop: 6 }}>Used by the daily planner to find free time.</p>
      </div>

      <div className="section-title">Integrations</div>
      <div className="card">
        <div className="row-between">
          <div className="row">
            <span style={{ fontSize: 24 }}>📅</span>
            <div>
              <div className="small bold">Google Calendar</div>
              <div className="tiny muted">{user?.google_calendar_connected ? 'Connected' : 'Not connected'}</div>
            </div>
          </div>
          <div className={`switch ${user?.google_calendar_connected ? 'on' : ''}`} />
        </div>
        <div className="event-actions">
          {user?.google_calendar_connected ? (
            <>
              <button className="btn btn-sm" onClick={syncGoogle} disabled={busy}>🔄 Sync now</button>
              <button className="btn btn-outline btn-sm" onClick={disconnectGoogle}>Disconnect</button>
            </>
          ) : (
            <button className="btn btn-sm" onClick={connectGoogle}>Connect Google Calendar</button>
          )}
        </div>
      </div>

      <div className="section-title">Account</div>
      <div className="card">
        <div className="row">
          <div className="brand-mark" style={{ width: 44, height: 44 }}>👤</div>
          <div>
            <div className="small bold">{user?.first_name || user?.username || 'ChronoMate user'}</div>
            <div className="tiny muted">Telegram ID: {user?.telegram_id}</div>
          </div>
        </div>
      </div>
    </div>
  );
}
