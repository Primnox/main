import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, type UsageSummary } from '../src/lib/crs';
import { UsageButton, UsageView, compact, money, shortModel, sinceFor } from '../src/app/UsagePanel';

const counts = (over: Partial<UsageSummary['totals']> = {}) => ({
  input: 0, output: 0, cache_read: 0, cache_write: 0, replies: 0, model_calls: 0, tool_calls: 0,
  cost_usd: 0, cost_known: true, ...over,
});

const SUMMARY: UsageSummary = {
  since: 0,
  session_started_at: 1,
  totals: counts({ input: 3500, output: 944_400, cache_read: 925_400_000, cache_write: 10_900_000, replies: 12,
                   model_calls: 30, tool_calls: 18, cost_usd: 3.01, cost_known: false }),
  cache_hit: 0.99,
  models: [
    { ...counts({ input: 3400, output: 900_000, replies: 10, cost_usd: 0 }), model: 'qwen3.5:9b', local: true, share: 0.92 },
    { ...counts({ input: 100, output: 44_400, replies: 1, cost_usd: 3.01 }), model: 'cloud-a', local: false, share: 0.07 },
    { ...counts({ replies: 1, cost_usd: null, cost_known: false }), model: 'cloud-b', local: false, share: 0.01 },
  ],
  conversations: [{ id: 'conv_1', title: 'Paint tools', tokens: 900, share: 0.18 }],
};

const wrap = (ui: React.ReactNode) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

describe('usage numbers', () => {
  it('shorten to the width of a column', () => {
    expect(compact(12)).toBe('12');
    expect(compact(1000)).toBe('1k');
    expect(compact(3500)).toBe('3.5k');
    expect(compact(944_400)).toBe('944.4k');
    expect(compact(1_600_000)).toBe('1.6M');
    expect(compact(1_100_000_000)).toBe('1.1B');
  });

  it('show cost only as known: free on this machine, unknown when unreported, a floor with +', () => {
    expect(money({ cost_usd: 0, cost_known: true }, true)).toBe('Free');
    expect(money({ cost_usd: null, cost_known: false })).toBe('Unknown');
    expect(money({ cost_usd: 3.014, cost_known: true })).toBe('$3.01');
    expect(money({ cost_usd: 3.014, cost_known: false })).toBe('$3.01+');
    expect(money({ cost_usd: 0.004, cost_known: true })).toBe('<$0.01');
    // Nothing known at all is unknown, not "$0.00+".
    expect(money({ cost_usd: 0, cost_known: false })).toBe('Unknown');
  });

  it('shorten model names to what tells them apart', () => {
    expect(shortModel('huihui_ai/qwen3.5-abliterated:9b')).toBe('qwen3.5-abliterated:9b');
    expect(shortModel('gemma4:26b-a4b-it-q4_K_M')).toBe('gemma4:26b');
    expect(shortModel('anthropic/claude-sonnet-5')).toBe('claude-sonnet-5');
    expect(shortModel('gpt-5')).toBe('gpt-5');
  });

  it('count today from local midnight', () => {
    const now = new Date(2026, 8, 26, 15, 30);
    expect(sinceFor('today', now).since).toBe(new Date(2026, 8, 26).getTime());
    expect(sinceFor('session', now)).toEqual({ session: true });
    expect(sinceFor('all', now)).toEqual({});
  });
});

describe('the usage panel', () => {
  it('breaks tokens and cost down by the two models used most, beside the total', () => {
    wrap(<UsageView summary={SUMMARY} />);
    const table = screen.getByRole('table');
    const headers = within(table).getAllByRole('columnheader').map((h) => h.textContent);
    expect(headers).toEqual(['Tokens', 'qwen3.5:9b', 'cloud-a', 'Total']);
    const cost = within(table).getByRole('row', { name: /Cost/ });
    expect(within(cost).getAllByRole('cell').map((c) => c.textContent)).toEqual(['Free', '$3.01', '$3.01+']);
    const output = within(table).getByRole('row', { name: /Output/ });
    expect(within(output).getAllByRole('cell').map((c) => c.textContent)).toEqual(['900k', '44.4k', '944.4k']);
    expect(screen.getByText('99%')).toBeInTheDocument();
  });

  it('lists what is using it, and opens that chat', async () => {
    const open = vi.fn();
    wrap(<UsageView summary={SUMMARY} onOpenConversation={open} />);
    await userEvent.click(screen.getByRole('button', { name: 'Paint tools: 18% of tokens' }));
    expect(open).toHaveBeenCalledWith('conv_1');
  });

  it('says so when nothing was used', () => {
    wrap(<UsageView summary={{ ...SUMMARY, totals: counts(), models: [], conversations: [] }} />);
    expect(screen.getByText('No replies in this period.')).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('asks for this session first, then for the period chosen', async () => {
    const usage = vi.spyOn(api, 'usage').mockResolvedValue(SUMMARY);
    wrap(<UsageButton />);
    await userEvent.click(screen.getByRole('button', { name: 'Usage' }));
    expect(await screen.findByRole('table')).toBeInTheDocument();
    expect(usage).toHaveBeenLastCalledWith({ session: true });

    await userEvent.click(screen.getByRole('combobox', { name: 'Period' }));
    await userEvent.click(screen.getByRole('option', { name: 'All time' }));
    expect(usage).toHaveBeenLastCalledWith({});
  });

  it('shows why when the backend cannot answer', async () => {
    vi.spyOn(api, 'usage').mockRejectedValue(new TypeError('Failed to fetch'));
    wrap(<UsageButton />);
    await userEvent.click(screen.getByRole('button', { name: 'Usage' }));
    expect(await screen.findByText(/background service isn’t responding/)).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });
});
