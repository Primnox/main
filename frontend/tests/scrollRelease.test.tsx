/* A small scroll up during a reply stays where it was put. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { emptyState, emptyTurn, type ConversationState, type Turn } from '../src/lib/crs';
import { ChatView } from '../src/app/views/ChatView';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const turn = (text: string): Turn => ({
  ...emptyTurn('t1', 'question', 1_758_600_000_000),
  status: 'streaming',
  assistantText: text,
});

const view = (text: string) => {
  const state: ConversationState = { ...emptyState(), id: 'c1', turns: [turn(text)], connected: true, synced: true };
  return (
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
    </PrimnoxFluentProvider>
  );
};

describe('scrolling up while a reply streams', () => {
  it('stays put after a small scroll, and follows again once back at the end', async () => {
    const { container, rerender } = render(view('one'));
    const el = container.querySelector('.pnx-fade-edges') as HTMLElement;
    let height = 1000;
    let top = 600;
    Object.defineProperty(el, 'scrollHeight', { configurable: true, get: () => height });
    Object.defineProperty(el, 'clientHeight', { configurable: true, get: () => 400 });
    Object.defineProperty(el, 'scrollTop', { configurable: true, get: () => top, set: (v) => { top = Math.min(v, height - 400); } });
    fireEvent.scroll(el);                 // at the end

    top = 570;                            // 30px up
    fireEvent.scroll(el);
    height = 1100;
    await act(async () => rerender(view('one two')));
    expect(top).toBe(570);

    top = 700;                            // back to the end
    fireEvent.scroll(el);
    height = 1200;
    await act(async () => rerender(view('one two three')));
    expect(top).toBe(800);
  });
});
