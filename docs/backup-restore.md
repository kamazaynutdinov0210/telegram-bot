# Backup & Restore

## Create
`POST /api/v1/backup/export` (or `/backup` in Telegram) builds a ZIP containing:

- `manifest.json` — profile settings, items (incl. workspace/recurrence fields), reminders,
  focus sessions, and attachment metadata.
- `attachments/<id>.bin` — the private attachment bytes.

The archive is stored privately; the response contains a short-lived signed download URL.

## Download
`GET /api/v1/backup/{id}/download?token=...` — token is scoped to user + backup.
Telegram users receive the archive directly with `/backup`.

## Restore preview
Upload the ZIP to `POST /api/v1/backup/restore/preview`. The response reports record counts
and conflicts (items that already exist).

## Restore apply
`POST /api/v1/backup/restore/apply` with the ZIP, `strategy=skip|overwrite`, and
`confirm=true`. Without explicit confirmation the API returns 400.

- Imported records are assigned to the authenticated user.
- ID collisions produce new IDs with a remap for reminders/focus sessions.
- Attachment files are re-validated and stored under new opaque keys.

## Mini App
Open the **Backup** tab to export, download, delete, preview and restore archives.
