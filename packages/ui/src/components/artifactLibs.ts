import { useEffect, useState } from 'react';

/* The offline library pack for HTML artifacts.
 *
 * An artifact page cannot reach the network (see ARTIFACT_CSP), yet models
 * reach for Tailwind, Chart.js, D3 and React all the time and write the usual
 * CDN <script src> tags. Rather than teach every page to avoid them, Primnox
 * recognises those tags, removes them, and writes the bundled copy of the
 * library straight into the page as an inline script. The page stays fully
 * offline, the CSP stays exactly as strict, and the model's habit just works.
 *
 * The opt-in is the tag itself: a page that never asks for a library never
 * gets one, so a plain page pays nothing. Unknown external tags are left as
 * they are; the CSP refuses them.
 *
 * This package cannot import the library files (they live in the app's
 * node_modules), so the app registers a source with setArtifactLibrarySource.
 * It loads each file lazily, which keeps ~3 MB of Babel out of the main bundle. */

export type ArtifactLib = 'tailwind' | 'chart' | 'd3' | 'react' | 'react-dom' | 'babel' | 'motion';

/** Order matters: React before ReactDOM before Babel. */
const ORDER: ArtifactLib[] = ['tailwind', 'chart', 'd3', 'react', 'react-dom', 'babel', 'motion'];

/** Which library a script URL is, if it is a CDN URL for one we bundle. */
function classify(url: string): ArtifactLib | null {
  if (!/^(https?:)?\/\//i.test(url.trim())) return null;
  const u = url.toLowerCase();
  // Primnox's own motion kit (frontend/src/app/kits/motion.js): fast-cut video on one canvas.
  if (/primnox\.tech\/kit\/motion(\.min)?\.js/.test(u)) return 'motion';
  if (/cdn\.tailwindcss\.com|@tailwindcss\/browser/.test(u)) return 'tailwind';
  if (/chart\.?js|chartjs/.test(u)) return 'chart';
  if (/(^|[/@.])d3(@|\/|\.js|\.min|\.v\d)|d3js\.org/.test(u)) return 'd3';
  if (/react-dom/.test(u)) return 'react-dom';
  if (/[/@]react(@|\/|\.|$|\?)/.test(u)) return 'react';
  if (/babel/.test(u)) return 'babel';
  return null;
}

const SCRIPT_SRC = /<script\b[^>]*?\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)')[^>]*>\s*<\/script\s*>/gi;
const TEXT_BABEL = /<script\b[^>]*\btype\s*=\s*["']?text\/(?:babel|jsx)\b/i;

/** The libraries a page asks for, in injection order. */
export function neededArtifactLibs(html: string): ArtifactLib[] {
  const found = new Set<ArtifactLib>();
  for (const m of html.matchAll(SCRIPT_SRC)) {
    const lib = classify(m[1] ?? m[2] ?? '');
    if (lib) found.add(lib);
  }
  // JSX needs the whole stack even when the page forgot a tag.
  if (TEXT_BABEL.test(html)) ['react', 'react-dom', 'babel'].forEach((l) => found.add(l as ArtifactLib));
  if (found.has('react-dom')) found.add('react');
  if (found.has('react')) found.add('react-dom');
  return ORDER.filter((l) => found.has(l));
}

/** The page without the CDN tags for bundled libraries (they are replaced by
 *  inline copies; leaving them would only produce blocked-request errors). */
export function stripArtifactLibTags(html: string): string {
  return html.replace(SCRIPT_SRC, (tag, a?: string, b?: string) => (classify(a ?? b ?? '') ? '' : tag));
}

type Source = (lib: ArtifactLib) => Promise<string>;
let source: Source | null = null;
const cache = new Map<ArtifactLib, Promise<string>>();

/** The app says how to fetch each library's script text. */
export function setArtifactLibrarySource(fn: Source): void {
  source = fn;
  cache.clear();
}

function load(lib: ArtifactLib): Promise<string> {
  let p = cache.get(lib);
  if (!p) {
    p = source ? source(lib) : Promise.resolve('');
    cache.set(lib, p);
    p.catch(() => cache.delete(lib));
  }
  return p;
}

/** The inline <script> tags for these libraries. A library that fails to load
 *  is skipped: the page then errors in its own console rather than hanging. */
export async function artifactLibScripts(libs: ArtifactLib[]): Promise<string> {
  const parts = await Promise.all(libs.map((l) => load(l).catch(() => '')));
  // "</script" inside the text would end the tag early.
  return parts
    .filter(Boolean)
    .map((t) => `<script>${t.replace(/<\/script/gi, '<\\/script').replace(/\n\/\/# sourceMappingURL=.*$/m, '')}</script>`)
    .join('');
}

/** The scripts a page needs, or null while they load. '' when it needs none,
 *  which is answered at once so ordinary pages never wait. */
export function useArtifactLibScripts(html: string): string | null {
  const key = neededArtifactLibs(html).join(',');
  const [state, setState] = useState<{ key: string; scripts: string } | null>(key ? null : { key: '', scripts: '' });
  useEffect(() => {
    if (!key) return;
    let live = true;
    artifactLibScripts(key.split(',') as ArtifactLib[]).then((scripts) => live && setState({ key, scripts }));
    return () => {
      live = false;
    };
  }, [key]);
  if (!key) return '';
  return state && state.key === key ? state.scripts : null;
}
