/* What Primnox picked up by itself is on the Memory screen, with the reason and a way to change it. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, type LatelyLine, type Like, type QuietWish } from '../src/lib/crs';
import { KnowsYou } from '../src/app/views/KnowsYou';

afterEach(() => vi.restoreAllMocks());

const like = (trait: string, side: string | null, over: Partial<Like> = {}): Like => ({
  trait, side, settled: false, why: side ? 'You asked for it again and again.' : '', words: side ? 'Short answers' : '',
  choices: [{ side: 'short', words: 'Short answers' }, { side: 'long', words: 'Detailed answers' }], changed: null, ...over,
});
const line: LatelyLine = { id: 'ltl_1', text: 'Interview at Zoho on Friday.', when: '2026-12-25', tender: false, said: Date.UTC(2026, 11, 22), until: Date.UTC(2026, 11, 28), conversation_id: 'c1' };

function show(likes: Like[], lately: LatelyLine[] = [], on = true, quiet: QuietWish[] = []) {
  vi.spyOn(api, 'likes').mockResolvedValue({ likes, on });
  vi.spyOn(api, 'lately').mockResolvedValue({ lately, on });
  vi.spyOn(api, 'quiet').mockResolvedValue({ quiet });
  return render(<PrimnoxFluentProvider><KnowsYou /></PrimnoxFluentProvider>);
}

describe('how they like their answers', () => {
  it('shows what was learned and why, and lets them choose otherwise', async () => {
    const choose = vi.spyOn(api, 'chooseLike').mockResolvedValue({});
    show([like('length', 'short'), like('tone', null)]);
    expect(await screen.findByText('You asked for it again and again. Still learning.')).toBeTruthy();
    expect(screen.queryByText('Tone')).toBeNull();
    fireEvent.click(screen.getByRole('combobox', { name: 'Length' }));
    fireEvent.click(await screen.findByRole('option', { name: 'Detailed answers' }));
    await waitFor(() => expect(choose).toHaveBeenCalledWith('length', 'long'));
    fireEvent.click(screen.getByRole('combobox', { name: 'Length' }));
    fireEvent.click(await screen.findByRole('option', { name: 'No preference' }));
    await waitFor(() => expect(choose).toHaveBeenLastCalledWith('length', null));
  });

  it('lets them choose before anything was learned, and forget what was', async () => {
    const again = vi.spyOn(api, 'learnLikeAgain').mockResolvedValue({});
    show([like('length', 'short', { settled: true }), like('tone', null)]);
    fireEvent.click(await screen.findByRole('button', { name: 'Choose for yourself' }));
    expect(screen.getByText('Tone')).toBeTruthy();
    expect(screen.queryByText(/Still learning/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Forget this, and learn it again' }));
    await waitFor(() => expect(again).toHaveBeenCalledWith('length'));
  });

  it('can be switched off, and says when a change did not go through', async () => {
    const set = vi.spyOn(api, 'setTunables').mockRejectedValue(new Error('Primnox is not running.'));
    show([like('length', 'short')]);
    fireEvent.click(await screen.findByRole('switch', { name: 'Learn how I like my answers' }));
    await waitFor(() => expect(set).toHaveBeenCalledWith({ 'memory.likes': 0 }));
    expect(await screen.findByText(/Primnox is not running/)).toBeTruthy();
  });
});

describe('what is going on lately', () => {
  it('shows each line with when it goes, and a way to drop it', async () => {
    const forget = vi.spyOn(api, 'forgetLately').mockResolvedValue({});
    show([like('length', null)], [line]);
    const card = (await screen.findByText('Lately')).closest('.fui-Card') as HTMLElement;
    expect(within(card).getByText('Interview at Zoho on Friday.')).toBeTruthy();
    expect(within(card).getByText(/gone after/)).toBeTruthy();
    fireEvent.click(within(card).getByRole('button', { name: 'Forget this' }));
    await waitFor(() => expect(forget).toHaveBeenCalledWith('ltl_1'));
  });

  it('takes no room when there is nothing, and none at all from an older engine', async () => {
    show([like('length', null)]);
    await screen.findByText('How you like your answers');
    expect(screen.queryByText('Lately')).toBeNull();
    vi.spyOn(api, 'likes').mockRejectedValue(new Error('404'));
    const { container } = render(<PrimnoxFluentProvider><KnowsYou /></PrimnoxFluentProvider>);
    await waitFor(() => expect(container.querySelector('.fui-Card')).toBeNull());
  });
});

describe('what is never brought up', () => {
  it('is listed as they would say it, and can be taken back', async () => {
    const again = vi.spyOn(api, 'bringUpAgain').mockResolvedValue({});
    show([like('length', null)], [], true, [{ id: 1798123456789, text: 'Your dad (Ramesh)', at: Date.UTC(2026, 11, 24) }]);
    const card = (await screen.findByText('Never brought up')).closest('.fui-Card') as HTMLElement;
    expect(within(card).getByText('Your dad (Ramesh)')).toBeTruthy();
    fireEvent.click(within(card).getByRole('button', { name: 'It may be brought up again' }));
    await waitFor(() => expect(again).toHaveBeenCalledWith(1798123456789));
  });

  it('takes no room when there is nothing', async () => {
    show([like('length', null)]);
    await screen.findByText('How you like your answers');
    expect(screen.queryByText('Never brought up')).toBeNull();
  });
});
