import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { NotificationList } from '@/types';
import { EmptyState, formatDate } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

const FILTERS = ['', 'pending', 'processing', 'sent', 'failed', 'cancelled'];
const ICONS: Record<string, string> = {
  pending: '⏳', processing: '🔄', sent: '✅', failed: '❌', cancelled: '🚫',
};

export function NotificationsView() {
  const { showToast } = useApp();
  const [status, setStatus] = useState('');
  const [data, setData] = useState<NotificationList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.listNotifications(status || undefined));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load notifications');
    } finally { setLoading(false); }
  }, [status]);

  useEffect(() => { void load(); }, [load]);

  async function act(id: string, action: 'snooze' | 'cancel') {
    try {
      if (action === 'snooze') await api.snoozeNotification(id);
      else await api.cancelNotification(id);
      showToast(action === 'snooze' ? 'Snoozed 10 minutes' : 'Reminder cancelled');
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Failed');
    }
  }

  return (
    <div>
      <div className="page-title">Notifications</div>
      <div className="page-sub">All your reminders, sent and scheduled.</div>

      <div className="row wrap">
        {FILTERS.map((f) => (
          <button key={f} className={`chip ${status === f ? 'chip-primary' : ''}`}
                  onClick={() => setStatus(f)}>{f || 'All'}</button>
        ))}
      </div>

      {loading && <div className="loading" role="status" aria-label="Loading"><div className="spinner" /></div>}
      {error && (
        <div className="empty">
          <div className="emoji">⚠️</div><h3>Couldn't load notifications</h3>
          <p className="small muted">{error}</p>
          <button className="btn" style={{ marginTop: 12 }} onClick={() => void load()}>🔄 Try again</button>
        </div>
      )}
      {!loading && !error && data && (
        <>
          <div className="section-title">Total: {data.total}</div>
          {data.items.length === 0 ? (
            <EmptyState emoji="🔔" title="Nothing here" hint="Reminders you create will appear here." />
          ) : data.items.map((n) => (
            <div className="card" key={n.id}>
              <div className="row" style={{ gap: 8 }}>
                <span>{ICONS[n.status] ?? '🔔'}</span>
                <div className="grow" style={{ minWidth: 0 }}>
                  <div className="small bold truncate">{n.item_title}</div>
                  <div className="tiny muted">
                    {formatDate(n.remind_at)} • {n.status}
                    {n.retry_count ? ` • ${n.retry_count} retries` : ''}
                  </div>
                  {n.last_error && <div className="tiny" style={{ color: 'var(--danger)' }}>{n.last_error}</div>}
                </div>
              </div>
              {(n.status === 'pending' || n.status === 'failed') && (
                <div className="event-actions">
                  <button className="btn btn-ghost btn-sm" onClick={() => act(n.id, 'snooze')}>😴 Snooze</button>
                  <button className="btn btn-outline btn-sm" onClick={() => act(n.id, 'cancel')}>🚫 Cancel</button>
                </div>
              )}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
