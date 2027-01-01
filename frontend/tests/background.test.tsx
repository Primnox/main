/* Closing the window without ending Primnox (lib/background.ts, CloseChoice.tsx, settings/BackgroundSection.tsx). What the
   shell does with it is tested there (src-tauri/src/background.rs). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CloseChoice } from '../src/app/CloseChoice';
import { BackgroundSection } from '../src/app/settings/BackgroundSection';

const invoke = vi.fn();
vi.mock('@tauri-apps/api/core', () => ({ invoke: (...a: unknown[]) => invoke(...a) }));
const show = (x: React.ReactNode) => render(<PrimnoxFluentProvider>{x}</PrimnoxFluentProvider>);
const shell = (on: boolean) => (on ? Object.assign(window, { __TAURI_INTERNALS__: {} }) : Reflect.deleteProperty(window, '__TAURI_INTERNALS__'));
beforeEach(() => {
  invoke.mockReset();
  shell(true);
});
afterEach(() => shell(false));

describe('the first time the window is closed', () => {
  const closed = () => act(() => void window.dispatchEvent(new Event('primnox:close-asked')));
  it('asks nothing until then, and tells the shell what was said', async () => {
    invoke.mockResolvedValue(undefined);
    show(<CloseChoice />);
    expect(screen.queryByText('Keep Primnox running?')).toBeNull();
    for (const [button, keep] of [['Keep running', true], ['Quit', false]] as const) {
      closed();
      fireEvent.click(await screen.findByRole('button', { name: button }));
      await waitFor(() => expect(invoke).toHaveBeenLastCalledWith('background_answer', { keep }));
    }
  });
  it('put away with Escape it is no answer, and the window stays', async () => {
    invoke.mockResolvedValue(undefined);
    show(<CloseChoice />);
    closed();
    fireEvent.keyDown(await screen.findByRole('dialog'), { key: 'Escape' });
    await waitFor(() => expect(invoke).toHaveBeenCalledWith('background_answer', { keep: null }));
  });
});

describe('Settings', () => {
  const keep = () => screen.findByRole('switch', { name: 'Keep Primnox running when its window is closed' });
  it('shows both switches as the shell has them, and passes on a change', async () => {
    invoke.mockImplementation(async (name: string, a?: { keep?: boolean }) => ({ can: true, keep: name === 'background_set' ? !!a?.keep : false, withWindows: true }));
    show(<BackgroundSection />);
    expect(await keep()).not.toBeChecked();
    expect(screen.getByRole('switch', { name: 'Open Primnox when Windows starts' })).toBeChecked();
    fireEvent.click(await keep());
    await waitFor(() => expect(invoke).toHaveBeenLastCalledWith('background_set', { keep: true }));
    expect(screen.getByText(/without its window/)).toBeTruthy();
  });
  it('goes back to what it was when the shell says no', async () => {
    invoke.mockImplementation(async (name: string) => {
      if (name === 'background_set') throw 'Windows didn’t let Primnox change that.';
      return { can: true, keep: true, withWindows: false };
    });
    show(<BackgroundSection />);
    fireEvent.click(await screen.findByRole('switch', { name: 'Open Primnox when Windows starts' }));
    await waitFor(() => expect(screen.getByRole('switch', { name: 'Open Primnox when Windows starts' })).not.toBeChecked());
  });
  it('has nothing in a browser, on another system, or in an app from before', async () => {
    shell(false);
    const { container, unmount } = show(<BackgroundSection />);
    expect(invoke).not.toHaveBeenCalled();
    unmount();
    shell(true);
    for (const answer of [() => Promise.resolve({ can: false, keep: false, withWindows: false }), () => Promise.reject(new Error('no such command'))]) {
      invoke.mockImplementation(answer);
      const r = show(<BackgroundSection />);
      await act(async () => undefined);
      expect(r.container.querySelector('[role="switch"]')).toBeNull();
      r.unmount();
    }
    expect(container).toBeTruthy();
  });
});
