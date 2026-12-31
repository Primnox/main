import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { FromPrimnox } from '../src/app/FromPrimnox';
import { askWith, forgetSaid, hear, rests } from '../src/app/fromPrimnox';
import { howItEnded, lasted, ServerTab } from '../src/web/ServerTab';
import { didWhat } from '../src/web/adminWords';

const until = new Date(Date.now() + 3_600_000).toISOString();
beforeEach(() => {
  localStorage.clear();
  forgetSaid();
});
afterEach(() => vi.restoreAllMocks());
const show = () => render(<PrimnoxFluentProvider><FromPrimnox /></PrimnoxFluentProvider>);

describe('a message from Primnox’s team', () => {
  it('shows as words, and put away once it stays away; the next one shows', async () => {
    askWith(async () => ({ notice: { id: 'a', text: 'We’re fixing it. <b>Hi</b>', kind: 'warning', until }, off: ['credits'] }));
    const { unmount } = show();
    expect(await screen.findByText(/We’re fixing it\. <b>Hi<\/b>/)).toBeInTheDocument();
    expect(rests('credits')).toBe(true);
    expect(rests('sync')).toBe(false);
    await userEvent.click(screen.getByRole('button', { name: 'Put this message away' }));
    expect(screen.queryByText(/fixing it/)).toBeNull();
    unmount();
    show();
    expect(screen.queryByText(/fixing it/)).toBeNull();
    askWith(async () => ({ notice: { id: 'b', text: 'All well again.', kind: 'info', until }, off: [] }));
    await waitFor(async () => (await hear(), expect(screen.getByText(/All well again/)).toBeInTheDocument()));
  });

  it.each([[null], [{}], ['<html>'], [{ notice: { id: 'a', text: 'Old', until: '2020-01-01T00:00:00Z' } }], [{ notice: { text: 'No id', until } }]])('is nothing when there is none: %j', async (answer) => {
    askWith(async () => answer);
    const { container } = show();
    await hear();
    expect(container.textContent).toBe('');
  });

  it('holds what was said last while the server is away', async () => {
    askWith(async () => ({ notice: null, off: ['sync'] }));
    await hear();
    askWith(async () => Promise.reject(new Error('away')));
    await hear();
    expect(rests('sync')).toBe(true);
  });
});

describe('Admin › Server', () => {
  const run = (how: 'running' | 'stopped' | 'broke_off', peak_mb = 200) => ({ started_at: '2026-12-31T08:00:00Z', last_seen_at: '2026-12-31T09:00:00Z', how, version: 'abc', peak_mb, requests: 1200, failed: 3 });
  const health = { up_s: 600, memory_mb: 180, peak_mb: 210, database_ms: 40, waits_ms: 12, last_minutes: { minutes: 10, requests: 90, failed: 0, slow: 1 }, errors: [{ at: '2026-12-31T08:30:00Z', route: 'GET /sync', status: 503, what: 'ECONNRESET: gone' }], runs: [run('running'), run('broke_off', 498)] };

  it('says how each start ended, and why that is likely', () => {
    expect([howItEnded(run('running')), howItEnded(run('stopped')), howItEnded(run('broke_off', 498)), howItEnded(run('broke_off'))]).toEqual([
      'Running now', 'Stopped for an update, or by hand', 'Broke off, most likely out of memory', 'Broke off without a word: a crash, or Render moved it']);
    expect([lasted(40), lasted(600), lasted(7200), lasted(864_000)]).toEqual(['40 s', '10 min', '2 h', '10 days']);
  });

  it('tells everybody something only after it was read back and said yes to', async () => {
    const call = vi.fn(async (method: string) => (method === 'GET' ? { health, controls: { notice: null, off: [] } } : {}));
    render(<PrimnoxFluentProvider><ServerTab role="admin" call={call as never} /></PrimnoxFluentProvider>);
    expect(await screen.findByText('503 ECONNRESET: gone')).toBeInTheDocument();
    expect(screen.getByText('Broke off, most likely out of memory')).toBeInTheDocument();
    const go = screen.getByRole('button', { name: 'Change it for everybody' });
    expect(go).toBeDisabled();
    await userEvent.type(screen.getByRole('textbox', { name: /Message/ }), 'Back soon.');
    await userEvent.click(screen.getByRole('switch', { name: 'Pause AI credits' }));
    await userEvent.click(go);
    expect(call).toHaveBeenCalledTimes(1);
    expect(await screen.findByText('Everybody sees: “Back soon.”')).toBeInTheDocument();
    expect(screen.getByText('Nobody gets replies on AI credits.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Yes, for everybody' }));
    expect(call).toHaveBeenCalledWith('PUT', '/controls', { notice: { text: 'Back soon.', kind: 'info', hours: 24 }, off: ['credits'] });
  });

  it('is there to read for a manager, and not to change', async () => {
    render(<PrimnoxFluentProvider><ServerTab role="manager" call={(async () => ({ health: null, controls: { notice: null, off: [] } })) as never} /></PrimnoxFluentProvider>);
    expect(await screen.findByText('Only admins can change this.')).toBeInTheDocument();
    expect(screen.getByRole('switch', { name: 'Pause AI credits' })).toBeDisabled();
    expect(screen.getByText(/older version/)).toBeInTheDocument();
  });

  it('has words in Activity', () => {
    expect(didWhat({ action: 'controls.changed', detail: { off: ['sync'], notice: 'Hi' } } as never)).toBe('showed everybody “Hi”, and paused sync');
    expect(didWhat({ action: 'controls.changed', detail: { off: [], notice: null } } as never)).toBe('showed no message, and paused nothing');
  });
});
