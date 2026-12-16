# Security Policy

## Reporting a Vulnerability

Please **do not** open public GitHub issues for security vulnerabilities.

Instead, report vulnerabilities privately through **GitHub Security -> Report a vulnerability** on the `kamazaynutdinov0210/telegram-bot` repository. Include steps to reproduce, affected files/endpoints, and potential impact.

## Compromised Secrets or Bot Tokens

- If a Telegram bot token is ever leaked or committed, **immediately** revoke it via `@BotFather` using `/revoke`, generate a new token, and update your deployment environment variables.
- If `OAUTH_ENCRYPTION_KEY`, `JWT_SECRET_KEY`, `FILE_TOKEN_SECRET`, or `TELEGRAM_WEBHOOK_SECRET` is exposed, rotate the secret immediately in Render and revoke active sessions where applicable.

## Security Architecture

See [`docs/security.md`](docs/security.md) for ChronoMate's authentication, encryption, file-storage, and backup security controls.
