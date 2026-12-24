/* What was forgotten can be put back for a month, or erased at once. Its words aren't shown until asked for. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, type ForgottenFact } from '../src/lib/crs';
import { Forgotten } from '../src/app/views/Forgotten';

afterEach(() => vi.restoreAllMocks());

const fact = (id: string, text: string): ForgottenFact => ({ id, text, at: Date.UTC(2026, 11, 20), until: Date.UTC(2027, 0, 19, 12) });

function show(facts: ForgottenFact[]) {
  const changed = vi.fn();
  vi.spyOn(api, 'forgotten').mockResolvedValue({ forgotten: facts, days: 30 });
  render(<PrimnoxFluentProvider><Forgotten count={facts.length} onChanged={changed} /></PrimnoxFluentProvider>);
  return changed;
}

describe('what was forgotten', () => {
  it('says how many and how long, and shows the words only when asked', async () => {
    show([fact('m1', 'Was with Riya for three years'), fact('m2', 'Weighs 92 kg')]);
    expect(await screen.findByText('2 things, not used any more and erased for good 30 days after you forgot them.')).toBeTruthy();
    expect(screen.queryByText(/Riya/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Show' }));
    expect(screen.getByText('Was with Riya for three years')).toBeTruthy();
    expect(screen.getAllByText(/Erased on/)).toHaveLength(2);
    fireEvent.click(screen.getByRole('button', { name: 'Hide' }));
    expect(screen.queryByText(/Riya/)).toBeNull();
  });

  it('puts one back, or erases it now', async () => {
    const back = vi.spyOn(api, 'restoreMemory').mockResolvedValue({} as never);
    const erase = vi.spyOn(api, 'eraseForgotten').mockResolvedValue({});
    const changed = show([fact('m1', 'Weighs 92 kg')]);
    fireEvent.click(await screen.findByRole('button', { name: 'Show' }));
    fireEvent.click(screen.getByRole('button', { name: 'Put back' }));
    await waitFor(() => expect(back).toHaveBeenCalledWith('m1'));
    fireEvent.click(screen.getByRole('button', { name: 'Erase now: Weighs 92 kg' }));
    await waitFor(() => expect(erase).toHaveBeenCalledWith('m1'));
    await waitFor(() => expect(changed).toHaveBeenCalledTimes(2));
  });

  it('asks before all of it is erased', async () => {
    const erase = vi.spyOn(api, 'eraseForgotten').mockResolvedValue({});
    show([fact('m1', 'Weighs 92 kg')]);
    fireEvent.click(await screen.findByRole('button', { name: 'Erase all now' }));
    expect(erase).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Keep' }));
    fireEvent.click(screen.getByRole('button', { name: 'Erase all now' }));
    fireEvent.click(screen.getByRole('button', { name: 'Erase' }));
    await waitFor(() => expect(erase).toHaveBeenCalledWith());
  });

  it('is not there when nothing was forgotten', async () => {
    show([]);
    await waitFor(() => expect(api.forgotten).toHaveBeenCalled());
    expect(screen.queryByText('Forgotten')).toBeNull();
  });
});
