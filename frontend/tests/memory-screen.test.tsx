/* What it knows comes first, said to the person, with words on the buttons. It was three switches, a form, and then
   cards that said "The user drinks…" with a pencil and a bin. */
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { MemoryView } from '../src/app/views/MemoryView';
import { api } from '../src/lib/crs';

const row = (id: string, text: string) => ({ id, text, category: 'personal', provenance: 'explicit', created_at: 1, updated_at: 1 });
beforeEach(() => {
  vi.spyOn(api, 'memories').mockResolvedValue({ memories: [row('m1', 'The user drinks filter coffee'), row('m2', 'Closed on Sundays')], stats: { total: 2, forgotten: 0 }, categories: ['personal'] } as never);
  vi.spyOn(api, 'organisedMemory').mockResolvedValue({ actions: [] } as never);
  vi.spyOn(api, 'tunables').mockResolvedValue({ tunables: [] } as never);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
const show = async () => { render(<PrimnoxFluentProvider><MemoryView /></PrimnoxFluentProvider>); return screen.findByText('You drink filter coffee'); };

it('puts what it knows before how it works', async () => {
  const first = await show();
  const works = screen.getByRole('group', { name: 'How memory works' });
  expect(first.compareDocumentPosition(works) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

it('forgets with one press, and takes it back with one', async () => {
  const forget = vi.spyOn(api, 'forgetMemory').mockResolvedValue({} as never);
  const restore = vi.spyOn(api, 'restoreMemory').mockResolvedValue({} as never);
  await show();
  fireEvent.click(screen.getByRole('button', { name: 'Forget: You drink filter coffee' }));
  expect(forget).toHaveBeenCalledWith('m1');
  fireEvent.click(await screen.findByRole('button', { name: 'Undo' }));
  await waitFor(() => expect(restore).toHaveBeenCalledWith('m1'));
  expect(await screen.findByText('It is remembered again.')).toBeInTheDocument();
});

it('opens what is kept to change, in its own words', async () => {
  await show();
  fireEvent.click(screen.getByRole('button', { name: 'Change: You drink filter coffee' }));
  expect(screen.getByDisplayValue('The user drinks filter coffee')).toBeInTheDocument();
});

it('remembers something said in the box, and leaves the filing to Primnox', async () => {
  const add = vi.spyOn(api, 'createMemory').mockResolvedValue({ stored: true });
  await show();
  const box = screen.getByRole('textbox', { name: 'Something to remember' });
  fireEvent.change(box, { target: { value: 'Meera is my sister' } });
  fireEvent.keyDown(box, { key: 'Enter' });
  await waitFor(() => expect(add).toHaveBeenCalledWith('Meera is my sister'));
});

it('reads again when something arrives from Primnox Web', async () => {
  await show();
  vi.mocked(api.memories).mockResolvedValue({ memories: [row('m3', 'Lives in Pune')], stats: { total: 1, forgotten: 0 }, categories: ['personal'] } as never);
  window.dispatchEvent(new Event('pnx:memories'));
  expect(await screen.findByText('Lives in Pune')).toBeInTheDocument();
  expect(screen.queryByText('You drink filter coffee')).not.toBeInTheDocument();
});
