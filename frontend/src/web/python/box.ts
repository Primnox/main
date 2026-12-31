/* A box for a stranger's Python in the person's own browser (index.ts puts things into it).
 *
 * What a model wrote runs here, and what a model wrote may have been steered by a page or a file it read. So it runs in a frame that is no
 * part of this site: sandboxed without `allow-same-origin`, it has an origin of its own that is nothing, and can't reach the chats, the
 * keys, the sign-in or anything else this browser keeps for Primnox. Its own policy lets it ask for nothing, so it has no internet either:
 * what it needs is handed to it, and what it makes is handed back. In it a worker does the work, so that nothing on the page waits, and the
 * whole of it is thrown away after each script. */

const POLICY = "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' blob:; worker-src blob:; child-src blob:";

/* Plain JavaScript, as text: it is run in there and never here. */
const WORKER = String.raw`
let mem = {};
const say = (m, t) => postMessage(m, t || []);
// The engine asks for its parts by address. They are here already, and there is nowhere else to ask.
self.fetch = async (u) => {
  const name = String(u && u.url ? u.url : u).split('/').pop();
  if (!mem[name]) throw new TypeError('There is no internet here.');
  return new Response(mem[name], { headers: { 'content-type': name.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream' } });
};
const module = (name) => import(URL.createObjectURL(new Blob([mem[name]], { type: 'text/javascript' })));
onmessage = async ({ data: job }) => {
  onmessage = null;
  let left = 60000;
  const words = (t) => { if (left > 0) { say({ out: (t + '\n').slice(0, left) }); left -= t.length + 1; } };
  try {
    mem = job.engine;
    const { default: createPyodideModule } = await module('pyodide.asm.mjs');
    const { loadPyodide } = await module('pyodide.mjs');
    const py = await loadPyodide({ indexURL: 'https://box.invalid/', createPyodideModule, lockFileContents: { info: job.info, packages: {} }, stdout: words, stderr: words, env: { HOME: '/work', MPLBACKEND: 'AGG', PYTHONDONTWRITEBYTECODE: '1' } });
    for (const w of job.wheels) py.unpackArchive(w, 'wheel');
    const FS = py.FS;
    const put = (dir, name, bytes) => { FS.mkdirTree(dir); FS.writeFile(dir + '/' + name, bytes); };
    const lib = py.runPython('import site; site.getsitepackages()[0]');
    for (const [at, text] of Object.entries(job.modules)) put((lib + '/' + at).replace(/\/[^/]*$/, ''), at.split('/').pop(), new TextEncoder().encode(text));
    for (const f of job.fonts) put('/usr/share/fonts/truetype/noto', f.name, new Uint8Array(f.data));
    FS.mkdirTree('/work');
    FS.chdir('/work');
    for (const f of job.files) put('/work', f.name, new Uint8Array(f.data));
    const seen = new Map();
    const walk = (dir, each) => {
      for (const n of FS.readdir(dir)) {
        if (n === '.' || n === '..' || n === '__pycache__' || n.startsWith('.')) continue;
        const at = dir + '/' + n;
        const s = FS.lstat(at);
        if (FS.isDir(s.mode)) walk(at, each);
        else if (FS.isFile(s.mode)) each(at, s);
      }
    };
    const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
    walk('/work', (at) => seen.set(at, FS.readFile(at)));
    say({ ready: true });
    let why = '';
    try {
      py.runPython(job.code, { filename: 'script.py' });
    } catch (e) {
      const said = String(e && e.message ? e.message : e);
      // sys.exit() and sys.exit(0) are how a script ends, not how it fails.
      if (!/SystemExit(: 0)?\s*$/.test(said.trim())) {
        const at = said.lastIndexOf('File "script.py"');
        words(at < 0 ? said : 'Traceback:\n  ' + said.slice(said.indexOf('File "script.py"')));
        why = 'The script ended with an error.';
      }
    }
    try { py.runPython('import sys; sys.stdout.flush(); sys.stderr.flush()'); } catch {}
    const made = [];
    walk('/work', (at, s) => {
      const bytes = FS.readFile(at);
      const was = seen.get(at);
      if (!was || !same(was, bytes)) made.push({ name: at.split('/').pop(), at: +s.mtime, data: bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) });
    });
    made.sort((a, b) => a.at - b.at);
    say({ done: { why, files: made.map(({ name, data }) => ({ name, data })) } }, made.map((m) => m.data));
  } catch (e) {
    say({ done: { why: 'Python couldn’t start here.', broken: String(e && e.message ? e.message : e).slice(0, 500), files: [] } });
  }
};
`;

/** The page of the frame. It passes what it is given to the worker, and what the worker says to whoever made it. */
export const boxPage = (): string => `<!doctype html><meta http-equiv="Content-Security-Policy" content="${POLICY}"><script>
const source = ${JSON.stringify(WORKER).replace(/</g, '\\u003c')};
addEventListener('message', (e) => {
  if (e.source !== parent) return;
  let w;
  try { w = new Worker(URL.createObjectURL(new Blob([source], { type: 'text/javascript' }))); }
  catch (x) { parent.postMessage({ done: { why: 'Python couldn’t start here.', broken: String(x), files: [] } }, '*'); return; }
  w.onmessage = (m) => parent.postMessage(m.data, '*', m.data.done ? m.data.done.files.map((f) => f.data) : []);
  w.onerror = (x) => parent.postMessage({ done: { why: 'Python stopped here.', broken: String(x.message || 'worker'), files: [] } }, '*');
  w.postMessage(e.data, [...Object.values(e.data.engine), ...e.data.wheels, ...e.data.fonts.map((f) => f.data), ...e.data.files.map((f) => f.data)]);
}, { once: true });
parent.postMessage({ open: true }, '*');
</script>`;
