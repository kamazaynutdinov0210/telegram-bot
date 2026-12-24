// ChronoMate unified server: serves the built Mini App AND proxies /api/* to
// FastAPI, so one public HTTPS URL handles everything (no CORS, no second server).
//
// Run:  npm run serve:all
// Then: .\start_tunnel.ps1   (from the project root)

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const PORT = Number(process.env.PORT || 8080);
const BACKEND_PORT = 8000;
const DIST = path.join(path.dirname(fileURLToPath(import.meta.url)), 'dist');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
};

function serveStatic(req, res) {
  let urlPath;
  try {
    urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
  } catch {
    // Malformed %-encoding must not crash the whole server.
    res.writeHead(400); res.end('Bad request'); return;
  }
  let filePath = path.join(DIST, urlPath === '/' ? 'index.html' : urlPath);
  const resolved = path.resolve(filePath);
  const root = path.resolve(DIST);
  // Require a path separator after the root so a sibling like "dist-x" is rejected.
  if (resolved !== root && !resolved.startsWith(root + path.sep)) {
    res.writeHead(403); res.end('Forbidden'); return;
  }
  if (!fs.existsSync(resolved) || fs.statSync(resolved).isDirectory()) {
    filePath = path.join(DIST, 'index.html'); // SPA fallback
  }
  const ext = path.extname(filePath).toLowerCase();
  fs.readFile(filePath, (err, data) => {
    if (err) { res.writeHead(404); res.end('Not found'); return; }
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
    res.end(data);
  });
}

const server = http.createServer((req, res) => {
  if ((req.url || '').startsWith('/api/')) {
    const proxyReq = http.request(
      {
        hostname: '127.0.0.1',
        port: BACKEND_PORT,
        method: req.method,
        path: req.url,
        headers: { ...req.headers, host: `127.0.0.1:${BACKEND_PORT}` },
      },
      (proxyRes) => {
        res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
        proxyRes.pipe(res);
      },
    );
    proxyReq.on('error', (err) => {
      res.writeHead(502, { 'Content-Type': 'text/plain' });
      res.end(`Backend unavailable: ${err.message}`);
    });
    req.pipe(proxyReq);
    return;
  }
  serveStatic(req, res);
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`ChronoMate ready: http://127.0.0.1:${PORT}`);
  console.log(`  /api/* -> backend :${BACKEND_PORT}   everything else -> ${DIST}`);
});
