/* A project can keep its chats out of memory; the menu says which it is. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ProjectMenu } from '../src/app/ProjectMenu';

function mount(memory_off: boolean, onMemoryOff = vi.fn().mockResolvedValue(undefined)) {
  render(
    <PrimnoxFluentProvider>
      <ProjectMenu
        project={{ id: 'f1', name: 'Taxes', memory_off }}
        onRename={async () => {}}
        onInstructions={async () => {}}
        onMemoryOff={onMemoryOff}
        onDelete={async () => {}}
      />
    </PrimnoxFluentProvider>,
  );
  fireEvent.click(screen.getByRole('button', { name: /options for project taxes/i }));
  return onMemoryOff;
}

describe('Project memory switch', () => {
  it('turns memory off for a project that uses it', async () => {
    const fn = mount(false);
    fireEvent.click(await screen.findByRole('menuitem', { name: /memory in this project: on/i }));
    expect(fn).toHaveBeenCalledWith(true);
  });
  it('turns it back on', async () => {
    const fn = mount(true);
    fireEvent.click(await screen.findByRole('menuitem', { name: /memory in this project: off/i }));
    expect(fn).toHaveBeenCalledWith(false);
  });
});
