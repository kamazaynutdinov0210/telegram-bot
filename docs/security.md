# ChronoMate Security Model

## Authentication & authorization
- Telegram Mini App `initData` verified server-side with HMAC-SHA256 and freshness window.
- JWT bearer tokens for API sessions; expired/invalid tokens rejected.
- Every item, attachment, reminder, focus session, backup and callback is ownership-scoped.

## Data protection
- OAuth tokens encrypted at rest with Fernet (`OAUTH_ENCRYPTION_KEY`).
- Private file storage with opaque UUID keys; no path traversal; no public URLs.
- Short-lived HMAC-signed download tokens scoped to user + attachment/backup.
- Uploads validated by allow-listed extension, size cap, and magic bytes.
- File responses set `Content-Disposition`, `nosniff`, `private, no-store`.

## Personalization safety
- Only enumerated tokens are accepted; `extra='forbid'` rejects arbitrary CSS/JS.
- Telegram theme colors are hex-validated before being used as CSS variables.

## Backup security
- Archives are generated on demand, stored privately, and downloaded via signed tokens.
- Restore requires an explicit confirmation and a conflict strategy; never silently overwrites.
- Restored files are re-validated (extension, size, magic bytes) and given new storage keys.

## Operational guidance
- Never commit `.env`; generate strong secrets.
- Use HTTPS for the Mini App and API in production.
- Keep `APP_ENV=production` to disable API docs.
- Review rate limiting and retention jobs before public launch.
