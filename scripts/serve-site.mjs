/* Looks at the public site before it is published: node scripts/build-site.mjs, then
 * node scripts/serve-site.mjs:
 * http://127.0.0.1:5295/ is the site and http://127.0.0.1:5295/project-p/ is Project P.
 * Project P sends a solver to the live address; here it sends them to this copy instead.
 * Not python's http.server: that can't serve part of a file, and the films then can't rewind. */
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.png': 'image/png', '.mp4': 'video/mp4', '.woff2': 'font/woff2' };

http.createServer((req, res) => {
  let at = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (at.endsWith('/')) at += 'index.html';
  const dir = path.join(root, at.startsWith('/project-p/') ? '' : 'website-dist');
  const file = path.join(dir, at);
  if (!file.startsWith(dir) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.writeHead(404); res.end('Not found'); return; }
  let body = fs.readFileSync(file);
  if (at.startsWith('/project-p/')) body = Buffer.from(body.toString('utf8').replace('https://www.${word}.tech/', '/'));
  const head = { 'content-type': TYPES[path.extname(file)] ?? 'text/plain', 'accept-ranges': 'bytes', 'cache-control': 'no-store' };
  const part = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range ?? '');
  if (part) {
    const from = Number(part[1]), to = Math.min(part[2] ? Number(part[2]) : Infinity, body.length - 1);
    res.writeHead(206, { ...head, 'content-range': `bytes ${from}-${to}/${body.length}`, 'content-length': to - from + 1 });
    res.end(body.subarray(from, to + 1));
    return;
  }
  res.writeHead(200, { ...head, 'content-length': body.length });
  res.end(body);
}).listen(5295, '127.0.0.1', () => console.log('http://127.0.0.1:5295/  and  http://127.0.0.1:5295/project-p/'));
