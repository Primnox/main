import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderHook } from '@testing-library/react';
import { useNotifyFromList } from '../src/app/code/SessionExtras';

const shown: string[] = [];
beforeEach(() => {
  shown.length = 0;
  (globalThis as any).Notification = Object.assign(
    function (this: unknown, title: string) { shown.push(title); },
    { permission: 'granted' },
  );
  vi.spyOn(document, 'hasFocus').mockReturnValue(false);
  document.title = 'Primnox';
});
afterEach(() => {
  vi.restoreAllMocks();
  delete (globalThis as any).Notification;
});

type Row = { id: string; title: string; activity?: string | null };
const run = (rows: Row[], openId: string | null = null) =>
  renderHook(({ r, o }) => useNotifyFromList(r, o), { initialProps: { r: rows, o: openId } });

describe('notifications for sessions that are not open', () => {
  it('say when one stops to ask, and when one finishes', () => {
    const h = run([{ id: 'a', title: 'Fix login', activity: 'working' }]);
    expect(shown).toEqual([]);                       // what was already so is not news
    h.rerender({ r: [{ id: 'a', title: 'Fix login', activity: 'waiting' }], o: null });
    h.rerender({ r: [{ id: 'a', title: 'Fix login', activity: 'working' }], o: null });
    h.rerender({ r: [{ id: 'a', title: 'Fix login', activity: null }], o: null });
    expect(shown).toEqual(['Needs your approval · Fix login', 'Finished · Fix login']);
    expect(document.title).toBe('● Primnox');
  });

  it('leave the open session to its own notifier', () => {
    const h = run([{ id: 'a', title: 'Fix login', activity: 'working' }], 'a');
    h.rerender({ r: [{ id: 'a', title: 'Fix login', activity: 'waiting' }], o: 'a' });
    expect(shown).toEqual([]);
  });

  it('stay quiet while Primnox is in front', () => {
    vi.spyOn(document, 'hasFocus').mockReturnValue(true);
    const h = run([{ id: 'a', title: 'x', activity: 'working' }]);
    h.rerender({ r: [{ id: 'a', title: 'x', activity: 'failed' }], o: null });
    expect(shown).toEqual([]);
  });
});
