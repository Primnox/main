import { readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it } from 'vitest';

/* "FromPrimnox.tsx" beside "fromPrimnox.ts" is two files on Linux and, to an import, one on Windows: the tests were green and the installer
   could not be built (2026-12-31). */
it('no two files are the same one on Windows', () => {
  const root = resolve(__dirname, '..');
  const seen = new Map<string, string>();
  const same: string[] = [];
  for (const top of ['src', 'tests', '../packages/ui/src', '../web/client/src', '../web/server/src'])
    for (const f of readdirSync(resolve(root, top), { recursive: true, withFileTypes: true })) {
      if (!f.isFile() || !/\.(tsx?|mjs|css)$/.test(f.name) || f.parentPath.includes('node_modules')) continue;
      const path = `${f.parentPath}/${f.name.replace(/\.(tsx?|mjs)$/, '')}`;
      const was = seen.get(path.toLowerCase());
      if (was && was !== path) same.push(`${was} and ${path}`);
      seen.set(path.toLowerCase(), path);
    }
  expect(same).toEqual([]);
  expect(seen.size).toBeGreaterThan(300);
});
