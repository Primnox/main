/* One name, one thing. The stylesheets of the Poured and Liquid screens (styles/style-*.css) are in the page all the time,
 * and so is everything else: `.pnx-thread` was the to-do list's and the chat's, `.pnx-notes` the wall's and the speaker
 * notes', and each time one of the two came out blank or with the other's line down its side. */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { expect, it } from 'vitest';

const ROOTS = ['../src', '../../packages/ui/src'].map((p) => path.resolve(__dirname, p));
const css = (dir: string): string[] => readdirSync(dir).flatMap((n) => { const f = path.join(dir, n); return statSync(f).isDirectory() ? css(f) : n.endsWith('.css') ? [f] : []; });
/** The classes a file has rules of its own for: those a selector begins with. */
const owns = (file: string) => {
  const text = readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
  return new Set([...text.matchAll(/(?:^|[{},;])\s*\.(pnx-[a-z0-9-]+)/g)].map((m) => m[1]));
};

it('has no class of one screen that is another one’s too', () => {
  const files = ROOTS.flatMap(css).map((f) => ({ f: path.basename(f), names: owns(f) }));
  expect(files.length).toBeGreaterThan(10);
  const twice = files.filter((a) => a.f.startsWith('style-')).flatMap((a) => files.filter((b) => b !== a).flatMap((b) => [...a.names].filter((n) => b.names.has(n)).map((n) => `.${n} is in ${a.f} and in ${b.f}`)));
  expect(twice).toEqual([]);
});
