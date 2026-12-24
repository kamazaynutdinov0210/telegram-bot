# Deploying the ChronoMate Mini App on Vercel

> Looking for the combined end-to-end walkthrough? See [`setup-vercel-and-render.md`](setup-vercel-and-render.md).

The frontend is a static React 18 + TypeScript + Vite 5 application located in [`frontend/`](../../frontend) and configured via [`frontend/vercel.json`](../../frontend/vercel.json).

## Setup Steps

1. In Vercel, click **Add New -> Project** and import `kamazaynutdinov0210/telegram-bot`.
2. Configure the project settings:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Install Command:** `npm ci`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
   - **Node.js Version:** `20.x`
3. Add the environment variable:
   - `VITE_API_URL` = `https://chronomate-api.onrender.com` (public URL of `chronomate-api`, **no** trailing slash, **no** `/api/v1`).
4. Click **Deploy** and record the production `https://...` URL (e.g. `https://chronomate.vercel.app`).
5. Set that Vercel URL as both `TELEGRAM_MINI_APP_URL` and `CORS_ORIGINS` on Render.

## Notes

- **Iframe embedding**: `frontend/vercel.json` intentionally omits `X-Frame-Options` so Telegram Web can display the Mini App inside an iframe.
- **SPA routing**: all non-asset routes rewrite to `/index.html` while `/assets/*` uses immutable long-lived caching.
- **Build-time variable**: `VITE_API_URL` is baked into the static bundle during `vite build`. If your Render API URL or custom domain changes, update `VITE_API_URL` in Vercel and trigger a redeploy.
- **No serverless backend**: do not add Vercel Functions for the ChronoMate API or bot; they run on Render.
