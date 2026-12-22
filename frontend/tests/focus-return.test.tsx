/* A closing dialog gives focus back to what opened it, for dialogs opened from a menu or by state. */
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { act, render, screen, waitFor } from '@testing-library/react';
import { keepFocus } from '../src/app/focusReturn';

let stop = () => {};
beforeEach(() => { stop = keepFocus(); });
afterEach(() => stop());

/** Rows with a question each, as the chat list has: the dialog is a sibling, opened by state. */
function List() {
  const [rows, setRows] = useState(['one', 'two', 'three']);
  const [asking, setAsking] = useState<string | null>(null);
  const [inner, setInner] = useState(false);
  return (
    <>
      <textarea aria-label="Message" />
      <nav>
        <ul>
          {rows.map((r) => (
            <li key={r}><span><button onClick={() => setAsking(r)}>{`Options for ${r}`}</button></span></li>
          ))}
        </ul>
      </nav>
      {asking && (
        <div role="dialog" aria-modal="true" aria-label="Ask">
          <button onClick={() => setInner(true)}>More</button>
          <button onClick={() => setAsking(null)}>Cancel</button>
          <button onClick={() => { const gone = asking; setAsking(null); setTimeout(() => setRows((l) => l.filter((x) => x !== gone)), 60); }}>Delete</button>
        </div>
      )}
      {inner && <div role="dialog" aria-modal="true" aria-label="Inner"><button onClick={() => setInner(false)}>Close inner</button></div>}
    </>
  );
}

/** Focus, then press: what a real press does and fireEvent does not. */
const press = (name: string) => act(() => { const b = screen.getByRole('button', { name }); b.focus(); b.click(); });
const focused = () => (document.activeElement as HTMLElement).textContent || document.activeElement?.getAttribute('aria-label') || document.activeElement?.tagName;

describe('focus after a dialog closes', () => {
  it('goes back to what opened it', async () => {
    render(<List />);
    press('Options for two');
    press('Cancel');
    expect(document.activeElement).toBe(document.body);
    await waitFor(() => expect(focused()).toBe('Options for two'));
  });

  it('goes to the neighbour when the row it came from is deleted a moment later', async () => {
    render(<List />);
    press('Options for two');
    press('Delete');
    await waitFor(() => expect(screen.queryByText('Options for two')).toBeNull());
    await waitFor(() => expect(focused()).toBe('Options for three'));
  });

  it('goes back one dialog at a time', async () => {
    render(<List />);
    press('Options for one');
    press('More');
    press('Close inner');
    await waitFor(() => expect(focused()).toBe('More'));
    press('Cancel');
    await waitFor(() => expect(focused()).toBe('Options for one'));
  });

  it('leaves focus alone when something else took it', async () => {
    render(<List />);
    press('Options for one');
    press('Cancel');
    act(() => screen.getByLabelText('Message').focus());
    await new Promise((r) => setTimeout(r, 80));
    expect(focused()).toBe('Message');
  });

  it('never brings a phone’s keyboard up', async () => {
    render(<List />);
    act(() => screen.getByLabelText('Message').focus());
    act(() => { document.body.dispatchEvent(Object.assign(new Event('pointerdown', { bubbles: true }), { pointerType: 'touch' })); });
    // Safari doesn't focus a button that is pressed, so the last place focus was is the message box.
    act(() => screen.getByRole('button', { name: 'Options for one' }).click());
    press('Cancel');
    await new Promise((r) => setTimeout(r, 80));
    expect(document.activeElement).toBe(document.body);
  });
});
