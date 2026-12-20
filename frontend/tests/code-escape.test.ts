import { afterEach, describe, expect, it } from 'vitest';
import { escapeStopsReply } from '../src/app/code/escape';

/* Esc did nothing in Code once the focus left the message box (reported
 * 2026-12-20). It now stops the reply from anywhere, but not where Esc
 * already means something else. */

const esc = (target: EventTarget | null, extra: Partial<KeyboardEvent> = {}) =>
  ({ key: 'Escape', defaultPrevented: false, isComposing: false, target, ...extra }) as KeyboardEvent;

const add = (html: string) => {
  const host = document.createElement('div');
  host.innerHTML = html;
  document.body.appendChild(host);
  return host;
};

afterEach(() => {
  document.body.innerHTML = '';
});

describe('escapeStopsReply', () => {
  it('stops from the page, a step or a button', () => {
    const host = add('<div class="step"><button>Open</button></div>');
    expect(escapeStopsReply(esc(document.body))).toBe(true);
    expect(escapeStopsReply(esc(host.querySelector('.step')))).toBe(true);
    expect(escapeStopsReply(esc(host.querySelector('button')))).toBe(true);
  });

  it('leaves Esc to text fields: a comment, the terminal input, the message box', () => {
    const host = add('<input /><textarea class="xterm-helper-textarea"></textarea><div contenteditable="true"><p>x</p></div>');
    expect(escapeStopsReply(esc(host.querySelector('input')))).toBe(false);
    expect(escapeStopsReply(esc(host.querySelector('textarea')))).toBe(false);
    expect(escapeStopsReply(esc(host.querySelector('p')))).toBe(false);
  });

  it('leaves Esc to a dialog or menu that is open, wherever the focus is', () => {
    add('<div role="dialog"><button>Later</button></div>');
    expect(escapeStopsReply(esc(document.body))).toBe(false);
    document.body.innerHTML = '';
    add('<div role="menu"><div role="menuitem">Opus</div></div>');
    expect(escapeStopsReply(esc(document.body))).toBe(false);
  });

  it('ignores other keys, a key already handled, and Esc while composing text', () => {
    expect(escapeStopsReply(esc(document.body, { key: 'Enter' }))).toBe(false);
    expect(escapeStopsReply(esc(document.body, { defaultPrevented: true }))).toBe(false);
    expect(escapeStopsReply(esc(document.body, { isComposing: true }))).toBe(false);
  });
});
