/* The bars over what the model never saw (app/HiddenWords.tsx), told by position (privacy.hidden). */
import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider, hiddenKind } from '@primnox/ui';
import { HiddenNote, HiddenWords, tidy } from '../src/app/HiddenWords';
import { emptyCode, foldCode, mergeHistory } from '../src/app/code/codeFold';
import { reduce, turnsFromHistory, type ConversationState } from '../src/lib/crs';

const TEXT = '😀 write to ada@example.com today';
const at = TEXT.indexOf('ada');
const span = { start: at, end: at + 15, label: 'EMAIL', placeholder: '§EMAIL_1§' };
const show = (hidden?: (typeof span)[]) => <PrimnoxFluentProvider><p data-testid="p"><HiddenWords text={TEXT} hidden={hidden} /></p></PrimnoxFluentProvider>;

describe('the bars', () => {
  it('cover exactly those words, and leave the message whole for copying and reading', () => {
    render(show([span]));
    expect(screen.getByRole('button').textContent).toBe('ada@example.com');
    expect(screen.getByTestId('p').textContent).toBe(TEXT);
  });
  it('come off and go back with a press or a key', () => {
    render(show([span]));
    const bar = screen.getByRole('button');
    fireEvent.click(bar);
    expect(bar.getAttribute('aria-pressed')).toBe('true');
    fireEvent.keyDown(bar, { key: 'Enter' });
    expect(bar.getAttribute('aria-pressed')).toBe('false');
  });
  it('slide on when they have just been told, and are simply there in a chat opened again', () => {
    const { rerender, unmount } = render(show());
    expect(screen.queryByRole('button')).toBeNull();
    rerender(show([span]));
    expect(screen.getByRole('button').hasAttribute('data-slides')).toBe(true);
    unmount();
    render(show([span]));
    expect(screen.getByRole('button').hasAttribute('data-slides')).toBe(false);
  });
  it('are not drawn from positions that make no sense', () => {
    expect(tidy([span, { ...span, start: at + 3 }, { ...span, start: 90, end: 99 }, { ...span, start: 2, end: 2 }], TEXT.length)).toEqual([span]);
  });
  it('say what kind of thing it is, in words', () => {
    expect([hiddenKind('EMAIL'), hiddenKind('FIRSTNAME'), hiddenKind('CITY'), hiddenKind('SOMETHING_NEW')]).toEqual(['An email address', 'A name', 'A place', 'A private detail']);
  });
});

describe('words not shown as they were sent (a long brief, a command)', () => {
  it('say how many there are, and offer to show where', () => {
    const { rerender } = render(<PrimnoxFluentProvider><HiddenNote hidden={[span, span]} open={false} onToggle={() => undefined} /></PrimnoxFluentProvider>);
    expect(screen.getByText('2 private details in this were kept from the model.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Show where' }).getAttribute('aria-expanded')).toBe('false');
    rerender(<PrimnoxFluentProvider><HiddenNote hidden={[]} open={false} onToggle={() => undefined} /></PrimnoxFluentProvider>);
    expect(screen.queryByRole('button')).toBeNull();
  });
});

describe('where they come from', () => {
  it('in Code too: the live event, and a session read from its history', () => {
    const turn = { id: 't', userText: TEXT, status: 'running', items: [], error: null, startedAt: 1 };
    const live = foldCode({ ...emptyCode(), turns: [turn] }, { kind: 'privacy.hidden', scope: 'conversation', conversation_id: 'c', turn_id: 't', payload: { spans: [span] } } as never);
    expect(live.turns[0].hidden).toEqual([span]);
    const read = mergeHistory(emptyCode(), [{ turn_id: 'old', status: 'completed', user_message: { text: TEXT, created_at: 1 }, assistant_message: { text: 'ok', blocks: [{ type: 'hidden', spans: [span] }] } }]);
    expect(read.turns[0].hidden).toEqual([span]);
  });
  it('the live event, and the stored reply', () => {
    const row = { turn_id: 't', status: 'completed', user_message: { text: TEXT, created_at: 1 }, assistant_message: { text: 'ok', blocks: [{ type: 'hidden', spans: [span] }] } };
    const [turn] = turnsFromHistory([row]);
    expect(turn.hidden).toEqual([span]);
    expect(turnsFromHistory([{ ...row, assistant_message: { text: 'ok', blocks: [] } }])[0].hidden).toBeUndefined();
    const s = { id: 'c', turns: [{ ...turn, hidden: undefined }] } as unknown as ConversationState;
    const next = reduce(s, { kind: 'privacy.hidden', scope: 'conversation', conversation_id: 'c', turn_id: 't', payload: { spans: [span] } } as never);
    expect(next.turns[0].hidden).toEqual([span]);
  });
});
