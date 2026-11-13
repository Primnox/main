/* "Save to…" on a file a sandbox run made: the one way out of the sandbox's own
 * folder from the app (launch-video gap 5). The run card says where the file
 * went, or why it could not go. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ExecutionRun, PrimnoxFluentProvider } from '@primnox/ui';

const run = {
  id: 'ex_1', runtime: 'python', status: 'completed', summary: 'Made the report', output: ['done'],
  changes: { created: ['Q3 report.pdf'], modified: [], deleted: [] },
  artifacts: [{ asset_id: 'asset_1', name: 'Q3 report.pdf' }],
};

function show(onSave?: (id: string, name: string, folder: 'desktop' | 'documents' | 'downloads') => Promise<string>) {
  render(
    <PrimnoxFluentProvider>
      <ExecutionRun execution={run as never} onSaveArtifact={onSave} />
    </PrimnoxFluentProvider>,
  );
  fireEvent.click(screen.getByRole('button', { name: /Made the report/ }));
}

describe('saving a file a run made', () => {
  it('saves to the folder picked and says where it went', async () => {
    const onSave = vi.fn(async () => 'Desktop\\Q3 report.pdf');
    show(onSave);
    fireEvent.click(await screen.findByRole('button', { name: 'Save Q3 report.pdf to…' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Desktop' }));
    expect(await screen.findByText('Saved to Desktop\\Q3 report.pdf')).toBeInTheDocument();
    expect(onSave).toHaveBeenCalledWith('asset_1', 'Q3 report.pdf', 'desktop');
  });

  it('says why when it could not be saved', async () => {
    show(async () => {
      throw new Error('Saving to your folders works in the Windows app.');
    });
    fireEvent.click(await screen.findByRole('button', { name: 'Save Q3 report.pdf to…' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Documents' }));
    expect(await screen.findByText('Saving to your folders works in the Windows app.')).toBeInTheDocument();
  });

  it('offers no save where the app cannot save', async () => {
    show(undefined);
    expect(await screen.findByText('Q3 report.pdf')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Save Q3 report.pdf/ })).toBeNull();
  });
});
