/* Ctrl+K "searches everything": not the calendar nor the to-do list, until 2026-12-23. */
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { GlobalSearch } from '../src/app/GlobalSearch';
import { api, type CalendarEvent, type Todo } from '../src/lib/crs';

afterEach(() => { cleanup(); vi.restoreAllMocks(); });
it('finds an event and a thing to do, and goes to each', async () => {
  vi.spyOn(api, 'assets').mockResolvedValue({ assets: [] } as never);
  vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [] } as never);
  vi.spyOn(api, 'memories').mockResolvedValue({ memories: [{ id: 'm', text: 'The user banks with HDFC', category: 'personal' }] } as never);
  vi.spyOn(api, 'search').mockResolvedValue({
    conversations: [], documents: [], files: [],
    events: [{ id: 'e', title: 'Bank appointment', start: '2026-12-30', all_day: true, location: 'MG Road' } as CalendarEvent],
    todos: [{ id: 1, text: 'Call the bank', state: 'done' } as Todo],
  });
  const day = vi.fn(), go = vi.fn();
  const show = () => render(<PrimnoxFluentProvider><GlobalSearch open onClose={() => undefined} conversations={[]} folders={[]} onOpenConversation={vi.fn()} onOpenDocument={vi.fn()} onNavigate={go} onOpenDay={day} /></PrimnoxFluentProvider>);
  show();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'bank' } });
  const event = await screen.findByRole('option', { name: /Bank appointment/ });
  expect(event.textContent).toMatch(/MG Road.*Wed.*30/);
  expect(screen.getByRole('option', { name: /You bank with HDFC/ })).toBeInTheDocument();
  expect(screen.getByRole('option', { name: /Call the bank.*Done/ })).toBeInTheDocument();
  fireEvent.click(event);
  expect(day).toHaveBeenCalledWith('2026-12-30');
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'bank' } });
  fireEvent.click(await screen.findByRole('option', { name: /Call the bank/ }));
  expect(go).toHaveBeenCalledWith('todo');
});
