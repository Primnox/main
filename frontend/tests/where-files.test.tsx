import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { WhereFilesDialog, WhereFilesSection } from '../src/web/WhereFiles';
import { askWhere, type Where } from '../src/web/python/where';

/* Where files are made: said before anything goes, and changed afterwards. */
afterEach(() => vi.unstubAllGlobals());

describe('the question', () => {
  it.each([['Primnox’s computer', 'primnox'], ['This browser', 'browser']])('"%s"', async (button, where) => {
    render(<PrimnoxFluentProvider><WhereFilesDialog /></PrimnoxFluentProvider>);
    expect(screen.queryByRole('dialog')).toBeNull();
    let said!: Promise<Where | null>;
    act(() => void (said = askWhere()));
    const dialog = await screen.findByRole('alertdialog');
    expect(dialog).toHaveTextContent(/at Amazon in India.*goes there.*nothing leaves your device/);
    await userEvent.click(screen.getByRole('button', { name: button }));
    expect(await said).toBe(where);
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
  });
  it('goes away when the reply is stopped', async () => {
    render(<PrimnoxFluentProvider><WhereFilesDialog /></PrimnoxFluentProvider>);
    const a = new AbortController();
    let said!: Promise<Where | null>;
    act(() => void (said = askWhere(a.signal)));
    await screen.findByRole('alertdialog');
    act(() => a.abort());
    expect(await said).toBeNull();
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
  });
});

describe('the switch', () => {
  const answers = (on: boolean, put = true) => {
    const puts: unknown[] = [];
    vi.stubGlobal('fetch', async (_u: string, i?: RequestInit) => (i?.method === 'PUT' ? (puts.push(JSON.parse(String(i.body))), new Response('{}', { status: put ? 200 : 500 })) : Response.json({ on, where: 'primnox' })));
    return puts;
  };
  it('changes it, and goes back when it couldn’t be saved', async () => {
    const puts = answers(true, false);
    render(<PrimnoxFluentProvider><WhereFilesSection /></PrimnoxFluentProvider>);
    const s = await screen.findByRole('switch', { name: 'Make files on Primnox’s computer' });
    expect(s).toBeChecked();
    await userEvent.click(s);
    expect(puts).toEqual([{ where: 'browser' }]);
    expect(await screen.findByRole('alert')).toHaveTextContent('couldn’t be saved');
    expect(s).toBeChecked();
  });
  it('isn’t there while there is no such computer', async () => {
    answers(false);
    render(<PrimnoxFluentProvider><WhereFilesSection /></PrimnoxFluentProvider>);
    expect(await screen.findByText(/Your browser makes the files/)).toBeVisible();
    expect(screen.queryByRole('switch')).toBeNull();
  });
});
