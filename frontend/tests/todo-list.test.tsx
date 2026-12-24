/* A checklist in a chat could not be ticked, and was gone once it scrolled away. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { Listed } from '../src/app/Listed';
import { TodoView } from '../src/app/views/TodoView';
import { arrange, type ChatRow } from '../src/app/desk/things';
import { api, type Todo, type Todos } from '../src/lib/crs';

const one = (id: number, text: string, more: Partial<Todo> = {}): Todo => ({ id, text, state: 'open', why: null, conversation_id: null, created_at: 1, changed_at: Date.now(), ...more });
let list: Todos;
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('the list', () => {
  beforeEach(() => {
    list = { open: [one(1, 'Call the bank', { conversation_id: 'c1' }), one(2, 'Buy boxes')], settled: [one(3, 'Book the hall', { state: 'dropped', why: 'the party is off' })] };
    vi.spyOn(api, 'todos').mockImplementation(async () => list);
    vi.spyOn(api, 'changeTodo').mockImplementation(async (id, { state }) => {
      const t = [...list.open, ...list.settled].find((x) => x.id === id)!;
      const rest = { open: list.open.filter((x) => x.id !== id), settled: list.settled.filter((x) => x.id !== id) };
      list = state === 'open' ? { ...rest, open: [...rest.open, { ...t, state }] } : { ...rest, settled: [{ ...t, state: state! }, ...rest.settled] };
      return list;
    });
  });
  const show = async (open = vi.fn()) => {
    render(<PrimnoxFluentProvider><TodoView onOpenChat={open} /></PrimnoxFluentProvider>);
    await screen.findByText('Call the bank');
    return open;
  };

  it('ticks one, which stays to be seen and put back', async () => {
    await show();
    expect(screen.getByText('2 left')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Done: Call the bank' }));
    const done = within(await screen.findByRole('list', { name: 'Done or dropped' }));
    fireEvent.click(await done.findByRole('button', { name: 'Put back: Call the bank' }));
    await waitFor(() => expect(within(screen.getByRole('list', { name: 'To do' })).getByText('Call the bank')).toBeInTheDocument());
  });

  it('says why one was dropped', async () => {
    await show();
    expect(screen.getByText(/Not needed: the party is off, just now/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Not needed: Buy boxes' }));
    await waitFor(() => expect(api.changeTodo).toHaveBeenCalledWith(2, { state: 'dropped' }));
  });

  it('adds what is typed or pasted, and gives it back when that fails', async () => {
    const add = vi.spyOn(api, 'addTodos').mockRejectedValueOnce(new Error('No.')).mockResolvedValueOnce({ ...list, added: 2 });
    await show();
    const box = screen.getByRole('textbox', { name: 'Something to do' }) as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: 'Wash the car\nFeed the cat' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(box.value).toBe('Wash the car\nFeed the cat'));
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await waitFor(() => expect(add).toHaveBeenLastCalledWith([{ text: 'Wash the car' }, { text: 'Feed the cat' }]));
    expect(box.value).toBe('');
  });

  it('opens the chat one came from', async () => {
    const open = await show();
    fireEvent.click(screen.getByRole('button', { name: /Open the chat it came from: Call the bank/ }));
    expect(open).toHaveBeenCalledWith('c1');
    expect(screen.queryByRole('button', { name: /came from: Buy boxes/ })).toBeNull();
  });
});

describe('under a reply', () => {
  const call = (todos: object[]) => ({ name: 'todo', status: 'success', todos }) as never;
  it('says what it put on the list and took off, once each, and undoes either', async () => {
    const change = vi.spyOn(api, 'changeTodo').mockResolvedValue({ open: [], settled: [] });
    const { container } = render(<PrimnoxFluentProvider><Listed calls={[call([{ id: 1, text: 'Call the bank', state: 'open' }, { id: 2, text: 'Buy boxes', state: 'open' }]), call([{ id: 2, text: 'Buy boxes', state: 'dropped', why: 'you have some' }])]} /></PrimnoxFluentProvider>);
    const said = () => [...container.querySelectorAll('.pnx-kept-one')].map((x) => x.textContent!.replace(/(Take off|Put back)$/, ''));
    expect(said()).toEqual(['On your list: Call the bank', 'Off your list: Buy boxes (you have some)']);
    fireEvent.click(screen.getByRole('button', { name: 'Put back: Buy boxes' }));
    await waitFor(() => expect(said()[1]).toBe('Back on your list: Buy boxes'));
    fireEvent.click(screen.getByRole('button', { name: 'Take off: Call the bank' }));
    await waitFor(() => expect(change.mock.calls).toEqual([[2, { state: 'open' }], [1, { state: 'dropped' }]]));
  });
  it('makes several a list to tick where it was made, as they stand now', async () => {
    const now = (open: Todo[], settled: Todo[]) => ({ open, settled });
    const look = vi.spyOn(api, 'todos').mockResolvedValue(now([one(1, 'Book the van'), one(3, 'Return the keys')], [one(2, 'Buy boxes', { state: 'dropped' })]));
    const change = vi.spyOn(api, 'changeTodo').mockResolvedValue(now([one(3, 'Return the keys')], [one(1, 'Book the van', { state: 'done' }), one(2, 'Buy boxes', { state: 'dropped' })]));
    render(<PrimnoxFluentProvider><Listed calls={[call([1, 2, 3].map((id) => ({ id, text: ['Book the van', 'Buy boxes', 'Return the keys'][id - 1], state: 'open' })))]} /></PrimnoxFluentProvider>);
    const list = within(screen.getByRole('region', { name: 'On your list' }));
    expect(await list.findByRole('button', { name: 'Put back: Buy boxes' })).toBeInTheDocument();
    fireEvent.click(list.getByRole('button', { name: 'Done: Book the van' }));
    expect(await list.findByRole('button', { name: 'Put back: Book the van' })).toBeInTheDocument();
    expect(change).toHaveBeenCalledWith(1, { state: 'done' });
    // A later reply ticks one: this one hears of it.
    look.mockResolvedValue(now([], [1, 2, 3].map((id) => one(id, 'x', { state: 'done' }))));
    render(<PrimnoxFluentProvider><Listed calls={[call([{ id: 3, text: 'Return the keys', state: 'done' }])]} /></PrimnoxFluentProvider>);
    expect(await list.findByRole('button', { name: 'Put back: Return the keys' })).toBeInTheDocument();
  });
  it('is nothing where nothing was listed', () => {
    const { container } = render(<PrimnoxFluentProvider><Listed calls={[{ name: 'web_search', status: 'done' } as never]} /></PrimnoxFluentProvider>);
    expect(container.querySelector('.pnx-listed')).toBeNull();
  });
});

describe('on Home', () => {
  const chats: ChatRow[] = Array.from({ length: 9 }, (_, i) => ({ id: `c${i}`, title: `Chat ${i}`, updated_at: 1000 - i, turn_count: 1 }));
  const desk = (todos?: Todo[]) => arrange({ chats, files: [], code: [], notes: [], events: [], todos }, () => 'now');
  it('is there while anything is open, however old, and not after', () => {
    expect(desk([one(1, 'Call the bank'), one(2, 'Buy boxes')]).find((t) => t.kind === 'todo')).toMatchObject({ title: '2 things to do', line: 'Call the bank, Buy boxes' });
    expect(desk([one(1, 'Call the bank')]).find((t) => t.kind === 'todo')).toMatchObject({ title: 'Call the bank', line: 'To do' });
    expect(desk([]).some((t) => t.kind === 'todo')).toBe(false);
    expect(desk([one(1, 'x')])).toHaveLength(5);
    expect(desk()).toHaveLength(5);
  });
});
