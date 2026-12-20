import { describe, expect, it } from 'vitest';
import { takeMissedNotes, withRestored } from '../src/app/missedNotes';

const note = (id: string, text: string, status = 'missed') => ({ id, text, status });

describe('messages a turn never read', () => {
  it('go out as the next message when the turn finished by itself', () => {
    const seen = new Set<string>(), handled = new Set<string>();
    takeMissedNotes([{ id: 't1', status: 'running', notes: [note('n1', 'use the src folder', 'pending')] }], seen, handled);
    const out = takeMissedNotes([{ id: 't1', status: 'completed', notes: [note('n1', 'use the src folder')] }], seen, handled);
    expect(out).toEqual({ send: ['use the src folder'], restore: [] });
  });

  it('go back in the box when the turn was stopped (2026-12-20, Code)', () => {
    const seen = new Set<string>(), handled = new Set<string>();
    takeMissedNotes([{ id: 't1', status: 'running' }], seen, handled);
    const out = takeMissedNotes([{ id: 't1', status: 'cancelled', notes: [note('n1', 'the project is PRIMNOX'), note('n2', 'C:\\Users\\me\\Primnox')] }], seen, handled);
    expect(out).toEqual({ send: [], restore: ['the project is PRIMNOX', 'C:\\Users\\me\\Primnox'] });
  });

  it('are handled once', () => {
    const seen = new Set<string>(['t1']), handled = new Set<string>();
    const turns = [{ id: 't1', status: 'completed', notes: [note('n1', 'again?')] }];
    expect(takeMissedNotes(turns, seen, handled).send).toEqual(['again?']);
    expect(takeMissedNotes(turns, seen, handled).send).toEqual([]);
  });

  it('are never sent again from a replayed old turn', () => {
    const out = takeMissedNotes([{ id: 'old', status: 'completed', notes: [note('n1', 'from last week')] }], new Set(), new Set());
    expect(out).toEqual({ send: [], restore: [] });
  });

  it('join what is already in the box', () => {
    expect(withRestored('', ['a', 'b'])).toBe('a\nb');
    expect(withRestored('half typed  ', ['a'])).toBe('half typed\na');
    expect(withRestored('kept', [])).toBe('kept');
  });
});
