import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AllowMore, SpendSection } from '../src/app/settings/SpendSection';
import { replyPrice } from '../src/app/UsagePanel';
import { api, type Spend } from '../src/lib/crs';

const now = (more: Partial<Spend> = {}): Spend => ({ limit: 0.25, strong: false, spent: 0.031, requests: 12, unpriced: 0, allowed: 0.25, reached: false, ...more });
const show = (ui: React.ReactNode) => render(<FluentProvider theme={webLightTheme}>{ui}</FluentProvider>);
beforeEach(() => vi.restoreAllMocks());

it('prices under a reply keep what adds up', () => {
  expect([0, 0.0002, 0.002, 0.0546, 0.31].map(replyPrice)).toEqual(['Free', '<$0.001', '$0.002', '$0.055', '$0.31']);
});

describe('the daily limit', () => {
  it('says what was spent and keeps a new limit', async () => {
    vi.spyOn(api, 'spend').mockResolvedValue(now({ unpriced: 2 }));
    const change = vi.spyOn(api, 'changeSpend').mockImplementation(async (to) => now({ ...to }));
    show(<SpendSection />);
    expect(await screen.findByText('$0.031')).toBeInTheDocument();
    expect(screen.getByText(/2 of today’s requests came with no price/)).toBeInTheDocument();
    const box = screen.getByRole('textbox', { name: 'Daily limit in dollars' });
    fireEvent.change(box, { target: { value: '$0,10' } });
    fireEvent.blur(box);
    await waitFor(() => expect(change).toHaveBeenCalledWith({ limit: 0.1 }));
    fireEvent.change(box, { target: { value: '' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(change).toHaveBeenLastCalledWith({ limit: 0 }));
  });
  it('keeps nothing that is not a number', async () => {
    vi.spyOn(api, 'spend').mockResolvedValue(now());
    const change = vi.spyOn(api, 'changeSpend');
    show(<SpendSection />);
    const box = await screen.findByRole('textbox', { name: 'Daily limit in dollars' });
    fireEvent.change(box, { target: { value: 'ten' } });
    fireEvent.blur(box);
    expect(await screen.findByText(/as a number/)).toBeInTheDocument();
    expect(change).not.toHaveBeenCalled();
  });
  it('the expensive model is off until it is switched on', async () => {
    vi.spyOn(api, 'spend').mockResolvedValue(now());
    const change = vi.spyOn(api, 'changeSpend').mockResolvedValue(now({ strong: true }));
    show(<SpendSection />);
    const strong = await screen.findByRole('switch', { name: 'Stronger model for hard questions' });
    expect(strong).not.toBeChecked();
    fireEvent.click(strong);
    expect(change).toHaveBeenCalledWith({ strong: true });
  });
  it('one press allows more and tries again', async () => {
    vi.spyOn(api, 'spend').mockResolvedValue(now({ reached: true }));
    const allow = vi.spyOn(api, 'allowMoreSpend').mockResolvedValue(now());
    const again = vi.fn();
    show(<AllowMore onAllowed={again} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Allow $0.25 more today' }));
    await waitFor(() => expect(again).toHaveBeenCalledOnce());
    expect(allow).toHaveBeenCalledOnce();
  });
});
