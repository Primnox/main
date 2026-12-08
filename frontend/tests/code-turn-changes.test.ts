import { describe, expect, it } from 'vitest';
import { turnChanges } from '../src/app/code/turnChanges';
import type { Item } from '../src/app/code/codeFold';

const step = (name: string, path: string, summary: string, status: 'success' | 'error' = 'success'): Item =>
  ({ k: 'tool', name, args: { path }, status, summary, output: [] }) as Item;

describe('what a request changed', () => {
  it('sums each file once, across edits', () => {
    const r = turnChanges([
      step('code_read', 'calc.py', 'lines 1-4'),
      step('code_write', 'calc.py', '+3 −1'),
      step('code_edit', 'calc.py', '+1 -1'),
      step('code_edit', 'src\\util.py', '+2 −0'),
    ]);
    expect(r.files).toEqual([
      { path: 'calc.py', added: 4, removed: 2 },
      { path: 'src/util.py', added: 2, removed: 0 },
    ]);
    expect([r.added, r.removed]).toEqual([6, 2]);
  });

  it('leaves out edits that were denied, failed or changed nothing', () => {
    expect(turnChanges([step('code_edit', 'a.py', '+1 −1', 'error'), step('code_edit', 'b.py', 'no changes')]).files).toEqual([]);
  });
});
