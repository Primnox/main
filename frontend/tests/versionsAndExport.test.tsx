/* Retried replies are versions of one answer; a chat can be saved as Markdown. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { emptyState, emptyTurn, type ConversationState, type Turn } from '../src/lib/crs';
import { ChatView } from '../src/app/views/ChatView';
import { retryVersions } from '../src/lib/retryVersions';
import { chatAsMarkdown } from '../src/lib/exportChat';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const turn = (id: string, over: Partial<Turn> = {}): Turn => ({
  ...emptyTurn(id, 'the question', 1_758_600_000_000),
  status: 'completed',
  assistantText: `answer ${id}`,
  ...over,
});

function renderChat(turns: Turn[]) {
  const state: ConversationState = { ...emptyState(), id: 'c1', turns, connected: true, synced: true };
  render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat"
        onSend={vi.fn(async () => {})}
        onCancel={vi.fn(async () => {})}
        onRetry={vi.fn(async () => {})}
        onOpenSearch={() => {}}
        onOpenMemory={() => {}}
        contextOpen={false}
        onToggleContext={() => {}}
        onResume={() => {}}
        onEndIncognito={() => {}}
        onManageModels={() => {}}
        onRenameConversation={async () => {}}
        onStartIncognito={() => {}}
        onDeleteConversation={() => {}}
        railCollapsed={false}
        onExpandRail={() => {}}
        onOpenToolSettings={() => {}}
      />
    </PrimnoxFluentProvider>,
  );
}

describe('a retried reply', () => {
  it('shows the newest answer, with arrows back to the old one', () => {
    renderChat([turn('t1'), turn('t2', { retryOf: 't1' })]);
    expect(screen.getByText('answer t2')).toBeTruthy();
    expect(screen.queryByText('answer t1')).toBeNull();
    expect(screen.getByLabelText('Version 2 of 2')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Previous version' }));
    expect(screen.getByText('answer t1')).toBeTruthy();
    expect(screen.queryByText('answer t2')).toBeNull();
  });

  it('goes back to the newest when another retry arrives, and leaves distant retries apart', () => {
    const turns = [turn('a'), turn('b', { retryOf: 'a' })];
    const picked = { a: { id: 'a', of: 2 } };
    expect([...retryVersions(turns, picked).hidden]).toEqual(['b']);
    expect([...retryVersions([...turns, turn('c', { retryOf: 'b' })], picked).hidden]).toEqual(['a', 'b']);
    expect(retryVersions([turn('a'), turn('x'), turn('b', { retryOf: 'a' })], {}).hidden.size).toBe(0);
  });
});

describe('exporting a chat', () => {
  it('writes both sides as Markdown', () => {
    expect(chatAsMarkdown('My chat', [turn('t1')])).toBe('# My chat\n\n## You\n\nthe question\n\n## Primnox\n\nanswer t1\n');
    // An answer on a question card, and a note sent meanwhile, were said too.
    const asked = { ...turn('t1'), questions: [{ id: 'q', question: 'Which job?', options: [{ id: 'opt0', label: 'Front desk' }], answered: 'opt0' }, { id: 'r', question: 'When?', options: [], answered: '__text__', answeredText: 'on monday' }, { id: 's', question: 'Never answered?', options: [], answered: null }], notes: [{ id: 'n', text: 'in english', status: 'delivered' as const }] };
    expect(chatAsMarkdown('My chat', [asked])).toBe('# My chat\n\n## You\n\nthe question\n\n> Primnox asked: Which job?\n>\n> You: Front desk\n\n> Primnox asked: When?\n>\n> You: on monday\n\n> You, while it worked: in english\n\n## Primnox\n\nanswer t1\n');
    // Only a picture, with no words: the reply would answer nothing.
    const picture = { ...turn('t1'), userText: '', assets: [{ id: 'a', name: 'photo.png', kind: 'image', sent: true }, { id: 'b', name: 'made.docx', kind: 'docx', sent: false }] };
    expect(chatAsMarkdown('My chat', [picture])).toBe('# My chat\n\n## You\n\n(Sent without words: photo.png)\n\n## Primnox\n\nanswer t1\n');
  });
});
