/* Rename opens with the old name selected, so typing replaces it. The dialog
 * is mounted closed and then opened, as the rail does: filling the name in
 * after the input had focused left the caret at the end, and typing
 * appended to the old title. */
import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { NameDialog } from '../src/app/NameDialog';

const at = (open: boolean, initial: string) => (
  <PrimnoxFluentProvider>
    <NameDialog open={open} title="Rename chat" label="Title" initial={initial} onSubmit={async () => {}} onClose={() => {}} />
  </PrimnoxFluentProvider>
);

describe('name dialog', () => {
  it('holds the name by the time its select-on-focus runs', async () => {
    // jsdom's focus trap ends on the dialog surface, so the selection itself
    // was checked in Chromium; here, what the select-on-focus saw.
    const seen: string[] = [];
    const select = vi.spyOn(HTMLInputElement.prototype, 'select').mockImplementation(function (this: HTMLInputElement) {
      seen.push(this.value);
    });
    const { rerender } = render(at(false, ''));
    rerender(at(true, 'Fix the login bug'));
    await screen.findByRole('textbox', { name: 'Title' });
    await waitFor(() => expect(seen.length).toBeGreaterThan(0));
    expect(seen[0]).toBe('Fix the login bug');
    select.mockRestore();
  });
});
