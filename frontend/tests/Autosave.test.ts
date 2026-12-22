/* Autosave for the lesson canvas: debounce, latest-wins, retry, and a status
 * that says what is happening. Time is faked, so the waits are exact. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createAutosaver, type SaveStatus } from '../src/app/data/autosave';

type Note = { id: string; text: string };

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

describe('autosave', () => {
  it('waits for the learner to stop changing a note, then sends the latest version once', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const a = createAutosaver<Note>({ save, delayMs: 600 });
    a.queue({ id: 'n1', text: 'h' });
    vi.advanceTimersByTime(300);
    a.queue({ id: 'n1', text: 'he' });
    vi.advanceTimersByTime(300);
    a.queue({ id: 'n1', text: 'hello' });
    expect(save).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(600);
    expect(save).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledWith([{ id: 'n1', text: 'hello' }]);
  });

  it('sends notes changed together in one batch', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const a = createAutosaver<Note>({ save, delayMs: 100 });
    a.queue({ id: 'n1', text: 'a' });
    a.queue({ id: 'n2', text: 'b' });
    await vi.advanceTimersByTimeAsync(100);
    expect(save).toHaveBeenCalledTimes(1);
    expect(save.mock.calls[0][0]).toHaveLength(2);
  });

  it('keeps a failed change, retries it, and says it is retrying', async () => {
    const statuses: SaveStatus[] = [];
    const save = vi.fn()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce(undefined);
    const a = createAutosaver<Note>({ save, delayMs: 100, retryMs: [500], onStatus: (s) => statuses.push(s) });
    a.queue({ id: 'n1', text: 'kept' });
    await vi.advanceTimersByTimeAsync(100);
    expect(statuses).toEqual(['saving', 'retrying']);
    expect(a.pending()).toBe(1);
    await vi.advanceTimersByTimeAsync(500);
    expect(save).toHaveBeenLastCalledWith([{ id: 'n1', text: 'kept' }]);
    expect(statuses.at(-1)).toBe('saved');
    expect(a.pending()).toBe(0);
  });

  it('says it has failed only after its retries are used up, and keeps the change', async () => {
    const statuses: SaveStatus[] = [];
    const save = vi.fn().mockRejectedValue(new Error('down'));
    const a = createAutosaver<Note>({ save, delayMs: 100, retryMs: [200, 400], onStatus: (s) => statuses.push(s) });
    a.queue({ id: 'n1', text: 'still here' });
    await vi.advanceTimersByTimeAsync(100 + 200 + 400 + 50);
    expect(statuses.at(-1)).toBe('failed');
    expect(save).toHaveBeenCalledTimes(3);
    expect(a.pending()).toBe(1);
  });

  it('a newer change to a note that failed is not overwritten by the older one', async () => {
    const sent: Note[][] = [];
    let fail = true;
    const save = vi.fn(async (items: Note[]) => {
      sent.push(items.map((i) => ({ ...i })));
      if (fail) throw new Error('down');
    });
    const a = createAutosaver<Note>({ save, delayMs: 100, retryMs: [1000] });
    a.queue({ id: 'n1', text: 'first' });
    await vi.advanceTimersByTimeAsync(100);
    a.queue({ id: 'n1', text: 'second' });
    fail = false;
    await vi.advanceTimersByTimeAsync(2000);
    const last = sent.at(-1)!;
    expect(last).toEqual([{ id: 'n1', text: 'second' }]);
  });

  it('a new change after a failure starts a fresh round of attempts', async () => {
    const save = vi.fn().mockRejectedValue(new Error('down'));
    const a = createAutosaver<Note>({ save, delayMs: 100, retryMs: [] });
    a.queue({ id: 'n1', text: 'x' });
    await vi.advanceTimersByTimeAsync(100);
    expect(save).toHaveBeenCalledTimes(1);
    save.mockResolvedValueOnce(undefined);
    a.queue({ id: 'n1', text: 'y' });
    await vi.advanceTimersByTimeAsync(100);
    expect(save).toHaveBeenCalledTimes(2);
    expect(a.pending()).toBe(0);
  });

  it('flush sends now, without waiting for the debounce', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const a = createAutosaver<Note>({ save, delayMs: 10_000 });
    a.queue({ id: 'n1', text: 'now' });
    await a.flush();
    expect(save).toHaveBeenCalledTimes(1);
  });

  it('cancel drops what is waiting, so a closed lesson is not written', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const a = createAutosaver<Note>({ save, delayMs: 100 });
    a.queue({ id: 'n1', text: 'gone' });
    a.cancel();
    await vi.advanceTimersByTimeAsync(1000);
    expect(save).not.toHaveBeenCalled();
    expect(a.pending()).toBe(0);
  });

  it('a deleted note is dropped, even from a save on its way that fails and would be retried', async () => {
    let fail: (e: Error) => void = () => undefined;
    const save = vi.fn().mockImplementationOnce(() => new Promise<void>((_, reject) => { fail = reject; })).mockResolvedValue(undefined);
    const seen: SaveStatus[] = [];
    const a = createAutosaver<Note>({ save, delayMs: 100, retryMs: [100], onStatus: (x) => seen.push(x) });
    a.queue({ id: 'n1', text: 'hi' });
    await vi.advanceTimersByTimeAsync(100);
    let gone = false;
    const dropped = a.drop('n1').then(() => { gone = true; });
    await vi.advanceTimersByTimeAsync(0);
    expect(gone).toBe(false); // the save carrying it has not come back yet
    fail(new Error('down'));
    await dropped;
    await vi.advanceTimersByTimeAsync(1000);
    expect(save).toHaveBeenCalledTimes(1);
    expect(seen[seen.length - 1]).toBe('saved');
  });
});
