# Attachment folders and storage quotas

Folders are user-owned trees for attachment metadata. An attachment belongs to
one calendar item and may optionally be placed in one folder. All folder and
attachment queries are scoped by `user_id`; another user's folder or file always
looks like `404 Not Found`.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/folders` | List the current user's folders with `attachment_count` and `child_count`. |
| POST | `/api/v1/folders` | Create a folder: `{"name": "Lectures", "parent_id": null}`. |
| PATCH | `/api/v1/folders/{folder_id}` | Rename and/or move: `{"name": "Notes", "parent_id": "..."}`; `parent_id: null` moves it to the root. |
| DELETE | `/api/v1/folders/{folder_id}` | Delete an **empty** folder. Returns `409` if it has files or child folders. |
| PATCH | `/api/v1/attachments/{attachment_id}/folder` | `{"folder_id": "..."}`; `null` moves the attachment back to the root. |
| GET | `/api/v1/storage/usage` | Real usage: active bytes, quota, free bytes, active file count and per-extension breakdown. |

Folder names are trimmed and must be 1–120 characters without `/` or `\`.
Sibling names are unique per user, case-insensitively (including root-level
folders). A folder cannot be its own parent or be moved into one of its own
descendants. Invalid input returns `400`/`422`, duplicate siblings return
`409`, and ownership violations return `404`.

Deleting an attachment still frees its quota bytes immediately: usage counts
only rows with `is_deleted = false`. Folder deletion is blocked for non-empty
folders so files are never silently orphaned; the database FK uses
`ON DELETE SET NULL` only as a last-reset safety net.

## Quota configuration

- `STORAGE_QUOTA_MB` (default `1024`) — global per-user quota in MiB.
- Optional per-user override: `users.storage_quota_bytes`. `NULL` means use the
  global setting. A non-null override wins.
- `AttachmentService.upload_for_item` takes a `SELECT ... FOR UPDATE` row lock on
  the user before checking `SUM(size_bytes)` for the user's active attachments
  plus the incoming byte count, then returns HTTP `413` when the quota would be
  exceeded. The lock serializes concurrent uploads by the same user and is
  released on commit/rollback; the check happens **before** writing bytes to
  disk. On SQLite (tests) the lock clause is a no-op. Per-file
  (`MAX_FILE_SIZE_MB`) and per-item (`MAX_FILES_PER_ITEM`) limits are unchanged.
- `GET /api/v1/storage/usage` reports `free_bytes = max(quota - used, 0)`.

## Migration

`0019_folders_and_storage_quota` revises `0018_collaboration`. It creates
`folders` (ownership and `(user_id, parent_id)` indexes, self-FK with
`ON DELETE RESTRICT`), adds `attachments.folder_id` with an index and
`ON DELETE SET NULL`, and adds nullable `users.storage_quota_bytes`. The
downgrade drops those objects in reverse order. Apply with
`python -m alembic upgrade head`; roll back with `python -m alembic downgrade -1`.
