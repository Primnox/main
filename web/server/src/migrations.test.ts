import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

/* What the database lets a signed-in person do with the public anon key,
   read from the migrations themselves (there is no database in this test).
   0001 made every user-keyed table owner-writable; 0011 takes writing back
   to the server alone, except the two tables the desktop app writes. */

const dir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../supabase/migrations');
// Without `--` comments: they describe the old policies in words.
const read = (f: string) => readFileSync(path.join(dir, f), 'utf8').replace(/--.*$/gm, '');
/** The tables named in the `do $$` block whose SQL contains `marker`. */
const listIn = (sql: string, marker: string) => {
  const block = sql.split('do $$').find((b) => b.includes(marker)) ?? '';
  return [...(block.match(/array\[([\s\S]*?)\]/)?.[1] ?? '').matchAll(/'([a-z_]+)'/g)].map((m) => m[1]);
};

describe('who may write the user tables', () => {
  const init = read('0001_init.sql');
  const fix = read('0011_owner_tables_read_only.sql');
  const writable = listIn(init, '%I_owner on %I for all');
  const readOnly = listIn(fix, '_read_own');

  it('takes writing away from every owner table but the desktop’s devices', () => {
    expect(writable.length).toBeGreaterThan(10);
    expect(writable.filter((t) => !readOnly.includes(t))).toEqual(['devices']);
    expect(readOnly).toContain('github_connection');
  });

  it('leaves only reading, for the owner', () => {
    expect(fix).not.toMatch(/for (all|insert|update|delete)/i);
    expect(fix).toMatch(/drop policy if exists turn_assets_owner/);
    expect(fix).toMatch(/drop policy if exists workspace_versions_owner/);
  });

  it('is the last word: no later migration gives a write policy back', () => {
    const later = readdirSync(dir)
      .filter((f) => f.endsWith('.sql') && f > '0011')
      .map(read)
      .join('\n');
    expect(later).not.toMatch(/github_connection[\s\S]{0,200}for (all|insert|update)/i);
  });
});
