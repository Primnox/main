/* The context panel floating over a narrow conversation closes on Escape;
 * inline beside a wide one it does not, and Escape something else already
 * handled is left alone. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { emptyState, emptyTurn } from '../src/lib/crs';
import { ChatView } from '../src/app/views/ChatView';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});
afterEach(() => vi.unstubAllGlobals());

const noop = () => {};
const state = { ...emptyState(), id: 'c1', turns: [{ ...emptyTurn('t1', 'hi', Date.now()), status: 'completed' } as never], connected: true, synced: true };
const show = (contextOverlay: boolean) => {
  const onToggleContext = vi.fn();
  render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat" onSend={vi.fn(async () => {})} onCancel={vi.fn(async () => {})} onRetry={vi.fn(async () => {})}
        onOpenSearch={noop} onOpenMemory={noop} contextOpen onToggleContext={onToggleContext} onResume={noop} onEndIncognito={noop}
        onManageModels={noop} onRenameConversation={async () => {}} onStartIncognito={noop} onDeleteConversation={noop}
        railCollapsed={false} onExpandRail={noop} onOpenToolSettings={noop} contextOverlay={contextOverlay}
      />
    </PrimnoxFluentProvider>,
  );
  return onToggleContext;
};

describe('context panel and Escape', () => {
  it('closes the floating panel', () => {
    const toggle = show(true);
    fireEvent.keyDown(document.body, { key: 'Escape' });
    expect(toggle).toHaveBeenCalledTimes(1);
  });
  it('leaves an Escape already handled alone', () => {
    const toggle = show(true);
    const e = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true });
    e.preventDefault();
    document.body.dispatchEvent(e);
    expect(toggle).not.toHaveBeenCalled();
  });
  it('does nothing to the inline panel', () => {
    const toggle = show(false);
    fireEvent.keyDown(document.body, { key: 'Escape' });
    expect(toggle).not.toHaveBeenCalled();
  });
});
