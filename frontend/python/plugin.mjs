/* The files Primnox Web runs Python with (lock.json), in the web build and on the dev server at /py/. Fetched once, checked against what they
 * must be, and kept in node_modules/.cache. Not in the desktop's build, which has a Python of its own. */
import { createHash } from 'node:crypto';
import { copyFile, mkdir, readFile, rename, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const kept = path.join(here, '..', 'node_modules', '.cache', 'primnox-python');
const lock = JSON.parse(await readFile(path.join(here, 'lock.json'), 'utf8'));
/** Its own name for each content, so that a browser may keep it for good. */
export const served = (f) => `${f.sha256.slice(0, 16)}-${f.name.replace(/[^\w.-]/g, '_')}`;
const right = (f, data) => createHash('sha256').update(data).digest('hex') === f.sha256;

async function one(f) {
  const at = path.join(kept, served(f));
  const had = await readFile(at).catch(() => null);
  if (had && right(f, had)) return at;
  let why = '';
  for (const wait of [0, 2, 6, 15, 30]) {
    await new Promise((r) => setTimeout(r, wait * 1000));
    try {
      const r = await fetch(f.url);
      if (!r.ok) throw new Error(`answered ${r.status}`);
      const data = Buffer.from(await r.arrayBuffer());
      if (!right(f, data)) throw new Error('is not the file it was when lock.json was written');
      await mkdir(kept, { recursive: true });
      await writeFile(`${at}.part`, data);
      await rename(`${at}.part`, at);
      return at;
    } catch (e) {
      why = e.message;
    }
  }
  throw new Error(`${f.url} ${why}`);
}

export async function all() {
  const left = [...lock.files];
  await Promise.all(Array.from({ length: 4 }, async () => {
    for (let f = left.shift(); f; f = left.shift()) await one(f);
  }));
  return lock.files.map((f) => [served(f), path.join(kept, served(f))]);
}

/** For vite.config.ts, in the web's modes. */
export function pythonForTheWeb() {
  let out = '';
  return {
    name: 'primnox-python',
    configResolved(c) {
      out = path.resolve(c.root, c.build.outDir, 'py');
    },
    configureServer(server) {
      server.middlewares.use('/py', async (req, res, next) => {
        const f = lock.files.find((x) => `/${served(x)}` === (req.url ?? '').split('?')[0]);
        if (!f) return next();
        try {
          res.setHeader('content-type', 'application/octet-stream');
          res.end(await readFile(await one(f)));
        } catch (e) {
          res.statusCode = 502;
          res.end(String(e.message));
        }
      });
    },
    async closeBundle() {
      await mkdir(out, { recursive: true });
      for (const [name, at] of await all()) await copyFile(at, path.join(out, name));
    },
  };
}
