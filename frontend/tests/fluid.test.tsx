/* The fluid pass (2026-12-16): the words of a live reply, the greeting's name, and the web's shorter Settings. */
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { firstName } from '../src/app/ChatHome';
import { WEB_SETTINGS } from '../src/app/settings/settingsIndex';

const show = (text: string, streaming: boolean) =>
  render(
    <PrimnoxFluentProvider>
      <MarkdownMessage text={text} turnId="t" streaming={streaming} />
    </PrimnoxFluentProvider>,
  ).container;

describe('the words of a live reply', () => {
  it('are separate only in the block being written', () => {
    const c = show('First block here.\n\nSecond **block** now', true);
    expect([...c.querySelectorAll('.pnx-word')].map((w) => w.textContent)).toEqual(['Second', 'block', 'now']);
    expect(c.textContent).toContain('First block here.');
    expect(c.textContent).toContain('Second block now');
  });
  it('are plain text when the reply is done, and code is never split', () => {
    expect(show('All done now', false).querySelector('.pnx-word')).toBeNull();
    expect(show('```py\nx = 1\n```', true).querySelector('.pnx-word')).toBeNull();
  });
});

describe('the greeting', () => {
  it('uses a first name, and only the word in an email', () => {
    expect(firstName('Ada Lovelace')).toBe('Ada');
    expect(firstName('ada.l92')).toBe('Ada');
    expect(firstName('t0.mxp26')).toBeNull();
    expect(firstName('')).toBeNull();
  });
});

describe('Settings on the web', () => {
  it('finds nothing that only the desktop app has', () => {
    const tabs = new Set(WEB_SETTINGS.map((e) => e.tab));
    for (const t of ['Tools', 'Advanced', 'Help', 'Integrations', 'Tuning', 'Benchmark'] as const) expect(tabs.has(t)).toBe(false);
    expect(WEB_SETTINGS.some((e) => e.label === 'Database')).toBe(false);
    expect(WEB_SETTINGS.some((e) => e.label === 'Colour')).toBe(true);
  });
});
