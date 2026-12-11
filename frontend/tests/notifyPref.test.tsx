import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/react';
import { readNotifyWhenReady, setNotifyWhenReady } from '../src/app/notifyPref';
import { useNotifyOnChange } from '../src/app/code/SessionExtras';

function Probe({ state }: { state: string }) {
  useNotifyOnChange('My chat', [{ id: 't1', state }], 'Primnox');
  return null;
}

describe('notify when a reply is ready', () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.title = 'Primnox';
    vi.spyOn(document, 'hasFocus').mockReturnValue(false);
  });
  afterEach(() => vi.restoreAllMocks());

  it('is on by default and can be turned off and on', () => {
    expect(readNotifyWhenReady()).toBe(true);
    setNotifyWhenReady(false);
    expect(readNotifyWhenReady()).toBe(false);
    setNotifyWhenReady(true);
    expect(readNotifyWhenReady()).toBe(true);
  });

  it('marks the title when a reply finishes in the background', () => {
    const { rerender } = render(<Probe state="streaming" />);
    rerender(<Probe state="completed" />);
    expect(document.title.startsWith('● ')).toBe(true);
  });

  it('says nothing when it is turned off', () => {
    setNotifyWhenReady(false);
    const { rerender } = render(<Probe state="streaming" />);
    rerender(<Probe state="completed" />);
    expect(document.title.startsWith('● ')).toBe(false);
  });
});
