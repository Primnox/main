/* The composer's Tools menu has a Memory item: switchable while the chat has no
 * messages, and only a status afterwards. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { ComposerActions } from '../src/app/ComposerActions';

beforeEach(() => {
  vi.spyOn(api, 'tools').mockResolvedValue({ tools: [{ name: 'recall_memory' }] } as never);
});
afterEach(() => vi.restoreAllMocks());

function mount(props: { memoryOff?: boolean; onToggleMemory?: () => void }) {
  render(
    <PrimnoxFluentProvider>
      <ComposerActions canSend={false} onSend={() => {}} onAttach={() => {}} running={false} onStop={() => {}} onInsert={() => {}} {...props} />
    </PrimnoxFluentProvider>,
  );
}

async function openTools() {
  const btn = await screen.findByRole('button', { name: /tools/i });
  await waitFor(() => expect((btn as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(btn);
}

describe('Memory in the Tools menu', () => {
  it('toggles on an empty chat', async () => {
    const onToggleMemory = vi.fn();
    mount({ onToggleMemory });
    await openTools();
    const item = await screen.findByRole('menuitem', { name: /memory/i });
    expect(item.textContent).toMatch(/On/);
    fireEvent.click(item);
    expect(onToggleMemory).toHaveBeenCalledOnce();
  });

  it('says it is off for this chat, and cannot be flipped once messages exist', async () => {
    mount({ memoryOff: true });
    await openTools();
    const item = await screen.findByRole('menuitem', { name: /memory/i });
    expect(item.textContent).toMatch(/Off for this chat/);
    expect(item.getAttribute('aria-disabled')).toBe('true');
  });

  it('shows nothing when memory is on and the chat already has messages', async () => {
    mount({});
    await openTools();
    await screen.findByRole('menuitem', { name: /ask what it remembers/i });
    expect(screen.queryByRole('menuitem', { name: /^memory/i })).toBeNull();
  });
});
