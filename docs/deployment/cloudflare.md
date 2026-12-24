# Optional Cloudflare Custom Domain Setup

Cloudflare is **optional** and used only for custom domains and TLS in front of Render and Vercel.

## 1. DNS Records

| Hostname | Type | Target | Proxy Status |
|----------|------|--------|--------------|
| `api.<yourdomain>` | `CNAME` | Render service hostname (e.g. `chronomate-api.onrender.com`) | Proxied (or DNS-only) |
| `app.<yourdomain>` | `CNAME` | Vercel target (e.g. `cname.vercel-dns.com`) | Per Vercel custom domain instructions |

Add the custom domains in both the Render Dashboard (`chronomate-api`) and Vercel Project Settings first so origin certificates are issued.

## 2. TLS & Proxy Settings

- **SSL/TLS encryption mode:** set to **Full (strict)** so traffic between Cloudflare and Render/Vercel is verified over HTTPS.
- **Trusted proxy hops:** if `api.<yourdomain>` is **Proxied** (orange cloud) by Cloudflare in front of Render, two proxies append to `X-Forwarded-For` (Cloudflare + Render). Set `TRUSTED_PROXY_HOPS=2` on `chronomate-api`. If DNS-only (grey cloud), keep `TRUSTED_PROXY_HOPS=1`.

## 3. Caching & WAF Rules

- **Bypass API caching:** create a Cache Rule matching `http.host eq "api.<yourdomain>"` with **Cache eligibility: Bypass cache**. API responses, auth tokens, and signed file downloads must never be cached at the CDN.
- **Do not block Telegram webhooks:** ensure Cloudflare Bot Fight Mode, Super Bot Fight Mode, or custom WAF rules do **not** challenge or block `POST https://api.<yourdomain>/api/v1/bot/webhook` from Telegram's servers (automated POST requests with `X-Telegram-Bot-Api-Secret-Token`).

## 4. What Is Not Used Today

- **Cloudflare R2:** not required for the initial deployment (attachments live on Render's `/var/lib/chronomate/uploads` disk). R2/S3 becomes relevant only if scaling `chronomate-api` beyond one instance.
- **Cloudflare Workers:** not applicable; the API and webhook receiver run on Render Docker.
