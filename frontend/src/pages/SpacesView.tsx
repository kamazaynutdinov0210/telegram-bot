import { useCallback, useEffect, useState } from 'react';
import { api } from '@/api/client';
import type { CalendarItem, Workspace, WorkspaceDetail } from '@/types';
import { EmptyState, formatDate, Modal } from '@/components/ui';
import { useApp } from '@/context/AppContext';
import { notify } from '@/telegram';

export function SpacesView() {
  const { showToast } = useApp();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [detail, setDetail] = useState<WorkspaceDetail | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const [inviteId, setInviteId] = useState('');
  const [items, setItems] = useState<CalendarItem[]>([]);
  const [shareId, setShareId] = useState('');
  const [comment, setComment] = useState('');
  const [commentItem, setCommentItem] = useState('');

  const load = useCallback(async () => {
    try { setWorkspaces(await api.listWorkspaces()); }
    catch (e) { notify(e instanceof Error ? e.message : 'Could not load spaces'); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { api.listItems().then((d) => setItems(d.slice(0, 30))).catch(() => undefined); }, []);

  async function open(id: string) {
    try { setDetail(await api.getSharedWorkspace(id)); }
    catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function create() {
    if (!name.trim()) return;
    try {
      await api.createWorkspace({ name: name.trim() });
      setName(''); setCreating(false); await load(); showToast('Space created');
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function invite() {
    if (!inviteId.trim() || !detail) return;
    try {
      const result = await api.inviteToWorkspace(detail.workspace.id, inviteId.trim(), 'editor');
      setInviteId('');
      await navigator.clipboard?.writeText(result.token).catch(() => undefined);
      showToast('Invitation created — token copied');
      setDetail(await api.getSharedWorkspace(detail.workspace.id));
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function share() {
    if (!shareId || !detail) return;
    try {
      await api.shareItem(detail.workspace.id, shareId);
      setShareId('');
      showToast('Item shared');
      setDetail(await api.getSharedWorkspace(detail.workspace.id));
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  async function addComment() {
    if (!comment.trim() || !commentItem || !detail) return;
    try {
      await api.addWorkspaceComment(detail.workspace.id, commentItem, comment.trim());
      setComment('');
      setDetail(await api.getSharedWorkspace(detail.workspace.id));
    } catch (e) { notify(e instanceof Error ? e.message : 'Failed'); }
  }

  return (
    <div>
      <div className="page-title">Spaces</div>
      <div className="page-sub">Optional shared calendars with clear roles.</div>

      {workspaces.length === 0 ? (
        <EmptyState emoji="🤝" title="No spaces yet" hint="Create one to collaborate on plans." />
      ) : workspaces.map((ws) => (
        <button className="card card-hover" key={ws.id} style={{ width: '100%', textAlign: 'left' }} onClick={() => open(ws.id)}>
          <div className="row-between">
            <div><div className="small bold">{ws.name}</div>
              <div className="tiny muted">{ws.my_role} • {ws.member_count} members</div></div>
            <span className="chip">→</span>
          </div>
        </button>
      ))}

      {creating ? (
        <div className="card">
          <input className="input" placeholder="Space name" value={name} onChange={(e) => setName(e.target.value)} />
          <div className="row" style={{ gap: 8, marginTop: 8 }}>
            <button className="btn btn-sm" onClick={create}>Save</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setCreating(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <button className="btn btn-ghost btn-block" onClick={() => setCreating(true)}>+ New space</button>
      )}

      {detail && (
        <Modal title={detail.workspace.name} onClose={() => setDetail(null)}>
          <div className="card">
            <div className="small bold">Your role: {detail.workspace.my_role}</div>
            <div className="tiny muted">Members: {detail.members.map((m) => m.username ?? m.user_id.slice(0, 6)).join(', ')}</div>
          </div>

          <div className="section-title">Invite</div>
          <div className="card">
            <div className="row" style={{ gap: 8 }}>
              <input className="input grow" placeholder="Telegram username or ID" value={inviteId}
                     onChange={(e) => setInviteId(e.target.value)} />
              <button className="btn btn-sm" onClick={invite}>Invite</button>
            </div>
            {detail.invitations.map((i) => (
              <div className="tiny muted" style={{ marginTop: 6 }} key={i.id}>
                Pending: {i.identifier} ({i.role}) — token: {i.token.slice(0, 12)}…
              </div>
            ))}
          </div>

          <div className="section-title">Shared items</div>
          {detail.items.length === 0 && <div className="card small muted">No items shared yet.</div>}
          {detail.items.map((i) => (
            <div className="card" key={i.item_id}>
              <div className="row-between"><span className="small bold">{i.title}</span><span className="chip">{i.permission}</span></div>
              <select className="select" style={{ marginTop: 8 }} value={commentItem} onChange={(e) => setCommentItem(e.target.value)}>
                <option value="">Comment on…</option>
                {detail.items.map((x) => <option key={x.item_id} value={x.item_id}>{x.title}</option>)}
              </select>
            </div>
          ))}
          <div className="card">
            <select className="select" value={shareId} onChange={(e) => setShareId(e.target.value)}>
              <option value="">Share an item…</option>
              {items.map((i) => <option key={i.id} value={i.id}>{i.title}</option>)}
            </select>
            <button className="btn btn-block" style={{ marginTop: 8 }} onClick={share} disabled={!shareId}>Share</button>
          </div>

          {commentItem && (
            <div className="card">
              <div className="row" style={{ gap: 8 }}>
                <input className="input grow" placeholder="Add a comment" value={comment}
                       onChange={(e) => setComment(e.target.value)} />
                <button className="btn btn-sm" onClick={addComment}>Send</button>
              </div>
            </div>
          )}
          {detail.comments.map((c) => (
            <div className="card" key={c.id}>
              <div className="small">{c.body}</div>
              <div className="tiny muted">{formatDate(c.created_at)}</div>
            </div>
          ))}

          <div className="section-title">Activity</div>
          {detail.activity.slice(0, 8).map((a) => (
            <div className="tiny muted" key={a.id}>{a.action} {a.target ?? ''} — {formatDate(a.created_at)}</div>
          ))}
        </Modal>
      )}
    </div>
  );
}
