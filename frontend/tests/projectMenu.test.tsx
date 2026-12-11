/* A project's menu saves instructions and asks before deleting. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ProjectMenu } from '../src/app/ProjectMenu';

function show() {
  const calls = { onRename: vi.fn(async () => {}), onInstructions: vi.fn(async () => {}), onDelete: vi.fn(async () => {}) };
  render(
    <PrimnoxFluentProvider>
      <ProjectMenu project={{ id: 'f1', name: 'Exam', instructions: 'Be brief.' }} {...calls} />
    </PrimnoxFluentProvider>,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Options for project Exam' }));
  return calls;
}

describe('project menu', () => {
  it('opens the saved instructions and saves the new ones', async () => {
    const { onInstructions } = show();
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Instructions' }));
    const box = (await screen.findByRole('textbox')) as HTMLTextAreaElement;
    expect(box.value).toBe('Be brief.');
    fireEvent.change(box, { target: { value: 'Answer in French.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onInstructions).toHaveBeenCalledWith('Answer in French.'));
  });

  it('deletes only after the confirmation', async () => {
    const { onDelete } = show();
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Delete project' }));
    expect(onDelete).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByRole('button', { name: 'Delete project' }));
    await waitFor(() => expect(onDelete).toHaveBeenCalled());
  });
});
