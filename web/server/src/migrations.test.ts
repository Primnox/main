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

/* Three tables have no user_id, so 0001's list of user tables missed them and row-level security
   stayed off. Supabase grants the anon key everything on a new table in public and leaves the
   keeping-out to RLS: anybody could set the global event counter to its largest value, and no
   event was saved after that, for anyone. Every table in every migration, so the next one is caught. */
describe('row-level security', () => {
  const all = readdirSync(dir).filter((f) => f.endsWith('.sql')).sort().map(read).join('\n');
  const tables = [...all.matchAll(/create table (?:if not exists )?(?:public\.)?"?([a-z_]+)"?/gi)].map((m) => m[1]!);
  const init = read('0001_init.sql');
  const listed = listIn(init, 'enable row level security');
  const named = [...all.matchAll(/alter table (?:public\.)?"?([a-z_]+)"?\s+enable row level security/gi)].map((m) => m[1]!);

  it('is on for every table', () => {
    expect(tables).toContain('event_seq');
    expect(tables.length).toBeGreaterThan(20);
    expect(tables.filter((t) => !listed.includes(t) && !named.includes(t))).toEqual([]);
  });

  it('leaves the server’s own tables to the server, grants and all', () => {
    const fix = read('0012_sequence_tables_server_only.sql');
    expect(fix).toMatch(/revoke all on event_seq, min_retained_seq, schema_migrations from anon, authenticated/);
    expect(all).not.toMatch(/create policy \S+ on (event_seq|min_retained_seq|schema_migrations)\b/i);
  });
});

/* What a person writes straight to Supabase never passes the server's own limit (room.ts). */
describe('what can be written without the server', () => {
  const fix = read('0013_room_for_direct_writes.sql');

  it('has a limit on every table and bucket still open to it', () => {
    for (const t of ['devices', 'beta_key_escrow']) {
      expect(fix).toMatch(new RegExp(`create trigger \\S+ before insert on ${t}\\b`));
      expect(fix).toMatch(new RegExp(`alter table ${t} add constraint`));
    }
    const adds = fix.split(/create policy/).filter((p) => /on storage\.objects\s+for (insert|update)/.test(p));
    expect(adds).toHaveLength(2);
    for (const p of adds) expect(p).toContain('private.room_for_files()');
  });

  it('leaves the passphrase copies to the server', () => {
    expect(fix).toMatch(/drop policy if exists beta_passphrase_escrow_owner/);
    expect(fix).toMatch(/create policy beta_passphrase_escrow_read_own on beta_passphrase_escrow\s+for select/);
  });
});

describe('what 0015 adds', () => {
  const fix = read('0015_watchdog_index_and_truncate.sql');

  it('gives the watchdog’s question an index, which took 3.4 s every 15 s without one', () => {
    expect(readFileSync(new URL('./watchdog.ts', import.meta.url), 'utf8')).toMatch(/max\(e\.ts\)[\s\S]*WHERE e\.turn_id = t\.id/i);
    expect(fix).toMatch(/create index if not exists \S+ on events \(turn_id, ts\)/);
  });

  it('takes TRUNCATE, which row-level security doesn’t cover, from tables that are here and that come later', () => {
    expect(fix).toMatch(/revoke truncate on all tables in schema public from anon, authenticated/);
    expect(fix).toMatch(/alter default privileges in schema public revoke truncate on tables from anon, authenticated/);
  });
});

/* The copy in somebody's own GitHub, taken out on 2026-12-30: what is kept on the web is on Primnox's server only. */
describe('the copy on GitHub', () => {
  it('has no way back into the server', () => {
    const src = fileURLToPath(new URL('.', import.meta.url));
    const code = readdirSync(src).filter((f) => f.endsWith('.ts') && !f.endsWith('.test.ts')).map((f) => readFileSync(path.join(src, f), 'utf8')).join('\n');
    expect(code).not.toMatch(/octokit|api\.github\.com|['"`]\/github\//i);
  });

  it('loses its tables only when they are empty', () => {
    const drop = read('0017_no_github_backup.sql');
    expect(drop.indexOf('raise exception')).toBeGreaterThan(0);
    expect(drop.indexOf('raise exception')).toBeLessThan(drop.indexOf('drop table'));
  });
});
