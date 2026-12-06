/* A chat reply finishing in the background says so (tracker 7.4). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderHook } from '@testing-library/react';
import { emptyTurn } from '../src/lib/crs';
import { chatNotifyLabel, chatTurnStates, useNotifyChat } from '../src/app/notifyChat';

const shown: { title: string; body?: string }[] = [];
let focused = false;
beforeEach(() => {
  shown.length = 0;
  focused = false;
  (globalThis as any).Notification = Object.assign(
    function (this: unknown, title: string, o?: { body?: string }) { shown.push({ title, body: o?.body }); },
    { permission: 'granted' },
  );
  vi.spyOn(document, 'hasFocus').mockImplementation(() => focused);
  document.title = 'Primnox';
});
afterEach(() => {
  vi.restoreAllMocks();
  delete (globalThis as any).Notification;
});

const turn = (id: string, status: string, extra: object = {}) => ({ ...emptyTurn(id, 'q', 1), status, ...extra }) as any;
const run = (turns: any[], title = 'Trip plan', incognito = false) =>
  renderHook(({ t, n, i }) => useNotifyChat(n, i, t), { initialProps: { t: turns, n: title, i: incognito } });

describe('chat notifications', () => {
  it('a reply finishing while away is said, with the title and nothing of the reply', () => {
    const h = run([turn('a', 'streaming', { assistantText: 'secret plans' })]);
    h.rerender({ t: [turn('a', 'completed', { assistantText: 'secret plans' })], n: 'Trip plan', i: false });
    expect(shown).toEqual([{ title: 'Finished · Trip plan', body: 'Primnox' }]);
    expect(JSON.stringify(shown)).not.toContain('secret');
    expect(document.title).toBe('● Primnox');
  });

  it('what a chat already held when it opened is not news', () => {
    run([turn('a', 'completed'), turn('b', 'failed')]);
    expect(shown).toEqual([]);
  });

  it('a new turn appearing already finished is not news either', () => {
    const h = run([turn('a', 'completed')]);
    h.rerender({ t: [turn('a', 'completed'), turn('b', 'completed')], n: 'Trip plan', i: false });
    expect(shown).toEqual([]);
  });

  it('nothing while Primnox is in front', () => {
    focused = true;
    const h = run([turn('a', 'streaming')]);
    h.rerender({ t: [turn('a', 'completed')], n: 'Trip plan', i: false });
    expect(shown).toEqual([]);
    expect(document.title).toBe('Primnox');
  });

  it('failing, and stopping to ask, are said too; an automatic grant is not asking', () => {
    const h = run([turn('a', 'thinking'), turn('b', 'thinking')]);
    h.rerender({ t: [turn('a', 'failed'), turn('b', 'thinking')], n: 'X', i: false });
    h.rerender({ t: [turn('a', 'failed'), turn('b', 'tool_running', { permissions: [{ resolved: null, auto: false }] })], n: 'X', i: false });
    expect(shown.map((s) => s.title)).toEqual(['Stopped with an error · X', 'Needs your approval · X']);
    expect(chatTurnStates([turn('c', 'tool_running', { permissions: [{ resolved: null, auto: true }] })])[0].state).toBe('tool_running');
    expect(chatTurnStates([turn('d', 'awaiting_input', { questions: [{ answered: null }] })])[0].state).toBe('waiting');
  });

  it('a cancelled reply is not news', () => {
    const h = run([turn('a', 'streaming')]);
    h.rerender({ t: [turn('a', 'cancelled')], n: 'X', i: false });
    expect(shown).toEqual([]);
  });

  it('an incognito chat is never named; an untitled one is "Chat"', () => {
    expect(chatNotifyLabel('Medical question', true)).toBe('Incognito chat');
    expect(chatNotifyLabel('   ', false)).toBe('Chat');
    const h = run([turn('a', 'streaming')], 'Medical question', true);
    h.rerender({ t: [turn('a', 'completed')], n: 'Medical question', i: true });
    expect(shown[0].title).toBe('Finished · Incognito chat');
  });

  it('permission not granted: only the title mark', () => {
    (globalThis as any).Notification.permission = 'denied';
    const h = run([turn('a', 'streaming')]);
    h.rerender({ t: [turn('a', 'completed')], n: 'X', i: false });
    expect(shown).toEqual([]);
    expect(document.title).toBe('● Primnox');
    window.dispatchEvent(new Event('focus'));
    expect(document.title).toBe('Primnox');
  });
});
