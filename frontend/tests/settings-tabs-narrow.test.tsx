/* In a narrow window Settings' tabs run in one row that scrolls sideways,
 * with its scrollbar hidden. The chosen tab is scrolled into view: one opened
 * from elsewhere (Models from the composer) sat off the edge, and the
 * page under it changed with no visible tab saying which. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { SettingsView } from '../src/app/views/SettingsView';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('Settings tabs in a narrow window', () => {
  it('scrolls the chosen tab into view', async () => {
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 420 } as DOMRect);
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(420);
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(60);
    vi.spyOn(HTMLElement.prototype, 'offsetLeft', 'get').mockImplementation(function (this: HTMLElement) {
      return this.dataset.tab === 'About' ? 880 : 0; // Help sits under About
    });
    const scrollTo = vi.fn();
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', { value: scrollTo, configurable: true, writable: true });

    render(<PrimnoxFluentProvider><SettingsView initialTab="Help" /></PrimnoxFluentProvider>);
    await screen.findByRole('tab', { name: 'Help' });
    expect(scrollTo).toHaveBeenCalledWith(expect.objectContaining({ left: 880 - (420 - 60) / 2 }));
  });
});
