/* The Library's Artifacts tab: what it lists, how folders filter it, and the edge
 * cases of filing and linking: empty library, no match, a server refusal, a
 * lesson still being made, a folder with nothing left in it. */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import type { ArtifactDetail, ArtifactFolder, ArtifactRow } from '../src/lib/crs';

vi.mock('../src/lib/crs', () => ({
  api: {
    artifacts: vi.fn(),
    artifact: vi.fn(),
    memories: vi.fn(),
    createArtifactFolder: vi.fn(),
    updateArtifactFolder: vi.fn(),
    deleteArtifactFolder: vi.fn(),
    fileArtifact: vi.fn(),
    linkArtifactMemory: vi.fn(),
    unlinkArtifactMemory: vi.fn(),
    workspace: vi.fn(),
    revert: vi.fn(),
    diff: vi.fn(),
  },
}));

import { api } from '../src/lib/crs';
import { ArtifactsView, filterArtifacts, kindGroup, kindLabel, orderedFolders } from '../src/app/views/ArtifactsView';

const mocked = api as unknown as Record<string, ReturnType<typeof vi.fn>>;
const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

const art = (over: Partial<ArtifactRow>): ArtifactRow => ({
  id: 'ws_1', kind: 'html', title: 'Tip calculator', status: null, created_at: 1, updated_at: 1000,
  folder_id: null, memory_count: 0, ...over,
});
const dir = (over: Partial<ArtifactFolder>): ArtifactFolder => ({
  id: 'af_1', name: 'Maths', parent_id: null, created_at: 1, updated_at: 1, count: 0, ...over,
});

const load = (artifacts: ArtifactRow[], folders: ArtifactFolder[] = []) =>
  mocked.artifacts.mockResolvedValue({ artifacts, folders });

beforeEach(() => {
  Object.values(mocked).forEach((fn) => fn.mockReset());
  mocked.memories.mockResolvedValue({ memories: [], stats: { total: 0, forgotten: 0, by_category: {} }, categories: [] });
});

describe('what an artifact is', () => {
  it('groups every kind, and a kind it has never seen counts as code', () => {
    expect(kindGroup('lesson')).toBe('lessons');
    for (const k of ['markdown', 'doc', 'notebook']) expect(kindGroup(k)).toBe('documents');
    for (const k of ['html', 'react']) expect(kindGroup(k)).toBe('pages');
    for (const k of ['python', 'node', 'shell', 'something-new']) expect(kindGroup(k)).toBe('code');
    expect(kindLabel('html')).toBe('Web page');
    expect(kindLabel('something-new')).toBe('something-new');
  });
});

describe('filtering', () => {
  const rows = [
    art({ id: 'a', title: 'Budget page', kind: 'html', folder_id: 'f1' }),
    art({ id: 'b', title: 'Hash tables', kind: 'lesson', folder_id: null }),
    art({ id: 'c', title: 'Notes on Budgets', kind: 'markdown', folder_id: 'f1' }),
  ];
  const ids = (r: ArtifactRow[]) => r.map((a) => a.id);

  it('by folder: all, none, or one', () => {
    expect(ids(filterArtifacts(rows, { folder: 'all', group: 'all', q: '' }))).toEqual(['a', 'b', 'c']);
    expect(ids(filterArtifacts(rows, { folder: 'none', group: 'all', q: '' }))).toEqual(['b']);
    expect(ids(filterArtifacts(rows, { folder: 'f1', group: 'all', q: '' }))).toEqual(['a', 'c']);
    expect(ids(filterArtifacts(rows, { folder: 'gone', group: 'all', q: '' }))).toEqual([]);
  });

  it('by kind and by words, ignoring case and stray spaces, and all three together', () => {
    expect(ids(filterArtifacts(rows, { folder: 'all', group: 'lessons', q: '' }))).toEqual(['b']);
    expect(ids(filterArtifacts(rows, { folder: 'all', group: 'all', q: '  BUDGET ' }))).toEqual(['a', 'c']);
    expect(ids(filterArtifacts(rows, { folder: 'f1', group: 'documents', q: 'budget' }))).toEqual(['c']);
    expect(ids(filterArtifacts([], { folder: 'all', group: 'all', q: 'x' }))).toEqual([]);
  });
});

describe('the folder tree', () => {
  it('nests, and sorts siblings by name', () => {
    const out = orderedFolders([
      dir({ id: 'z', name: 'Zoology' }),
      dir({ id: 'a', name: 'Algebra', parent_id: 'm' }),
      dir({ id: 'm', name: 'Maths' }),
      dir({ id: 'g', name: 'Geometry', parent_id: 'm' }),
    ]);
    expect(out.map((o) => `${o.depth}:${o.folder.name}`)).toEqual(['0:Maths', '1:Algebra', '1:Geometry', '0:Zoology']);
  });

  it('shows a folder whose parent is missing at the top instead of losing it', () => {
    const out = orderedFolders([dir({ id: 'o', name: 'Orphan', parent_id: 'gone' })]);
    expect(out.map((o) => `${o.depth}:${o.folder.name}`)).toEqual(['0:Orphan']);
  });

  it('never loses or repeats a folder when bad data makes two folders each other\'s parent', () => {
    const out = orderedFolders([dir({ id: 'a', name: 'A', parent_id: 'b' }), dir({ id: 'b', name: 'B', parent_id: 'a' })]);
    expect(out.map((o) => o.folder.id).sort()).toEqual(['a', 'b']);
  });

  it('is empty for no folders', () => {
    expect(orderedFolders([])).toEqual([]);
  });
});

describe('the screen', () => {
  it('lists artifacts with their kind, folder and linked memories, newest first as sent', async () => {
    load(
      [art({ id: 'ls_1', kind: 'lesson', title: 'How a hash table works', folder_id: 'af_1', memory_count: 2 }),
       art({ id: 'ws_2', title: 'Budget page' })],
      [dir({ count: 1 })],
    );
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    const lesson = await screen.findByRole('button', { name: 'How a hash table works, Lesson' });
    expect(within(lesson).getByText('in Maths')).toBeInTheDocument();
    expect(within(lesson).getByLabelText('2 linked memories')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Budget page, Web page' })).toBeInTheDocument();
    expect(screen.getByText('Not in a folder').closest('button')).toHaveTextContent('1');
  });

  it('says so, once, when there is nothing yet, and differently when a filter matches nothing', async () => {
    load([]);
    const { unmount } = wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument();
    unmount();
    load([art({})]);
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    await screen.findByRole('button', { name: /Tip calculator/ });
    fireEvent.change(screen.getByPlaceholderText('Search artifacts'), { target: { value: 'zzz' } });
    expect(screen.getByText('No artifacts match')).toBeInTheDocument();
    expect(screen.queryByText('Nothing here yet')).not.toBeInTheDocument();
  });

  it('a folder narrows the list, and "Not in a folder" shows what is unfiled', async () => {
    load(
      [art({ id: 'a', title: 'Filed one', folder_id: 'af_1' }), art({ id: 'b', title: 'Loose one' })],
      [dir({ count: 1 })],
    );
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    await screen.findByText('Loose one');
    fireEvent.click(screen.getByRole('button', { name: /^Maths/ }));
    expect(screen.queryByText('Loose one')).not.toBeInTheDocument();
    expect(screen.getByText('Filed one')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Not in a folder/ }));
    expect(screen.getByText('Loose one')).toBeInTheDocument();
    expect(screen.queryByText('Filed one')).not.toBeInTheDocument();
  });

  it('shows a lesson that is still being made as such', async () => {
    load([art({ id: 'ls_9', kind: 'lesson', title: 'Binary heaps', status: 'generating' })]);
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    expect(await screen.findByText('being made…')).toBeInTheDocument();
  });

  it('a failed load says why and Retry tries again', async () => {
    mocked.artifacts.mockRejectedValueOnce(new Error('Primnox is not running.'));
    load([art({})]);
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    expect(await screen.findByText(/Primnox is not running\./)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByRole('button', { name: /Tip calculator/ })).toBeInTheDocument();
    expect(mocked.artifacts).toHaveBeenCalledTimes(2);
  });
});

describe('folders', () => {
  it('shows the server\'s own refusal, keeps the dialog open, and never sends a blank name', async () => {
    load([art({})]);
    mocked.createArtifactFolder.mockRejectedValue(new Error('There is already a folder with that name here.'));
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    await screen.findByRole('button', { name: /Tip calculator/ });
    fireEvent.click(screen.getByRole('button', { name: 'New folder' }));
    const dialog = await screen.findByRole('dialog');
    const create = within(dialog).getByRole('button', { name: 'Create' });
    expect(create).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText('Folder name'), { target: { value: '   ' } });
    expect(create).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText('Folder name'), { target: { value: 'Maths' } });
    fireEvent.click(create);
    expect(await within(dialog).findByText('There is already a folder with that name here.')).toBeInTheDocument();
    expect(mocked.createArtifactFolder).toHaveBeenCalledWith('Maths', null);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('a new folder is selected once made, and the list reloads', async () => {
    load([art({})]);
    mocked.createArtifactFolder.mockResolvedValue(dir({ id: 'af_new', name: 'Physics' }));
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    await screen.findByRole('button', { name: /Tip calculator/ });
    load([art({})], [dir({ id: 'af_new', name: 'Physics' })]);
    fireEvent.click(screen.getByRole('button', { name: 'New folder' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText('Folder name'), { target: { value: 'Physics' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create' }));
    await screen.findByRole('button', { name: /^Physics/ });
    expect(mocked.artifacts).toHaveBeenCalledTimes(2);
    // Nothing is filed in it yet: it says the folder is empty, not that nothing matches.
    expect(await screen.findByText('This folder is empty')).toBeInTheDocument();
    expect(screen.queryByText('No artifacts match')).not.toBeInTheDocument();
  });

  it('"Not in a folder" says everything is filed when nothing is loose', async () => {
    load([art({ folder_id: 'af_1' })], [dir({ count: 1 })]);
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    await screen.findByRole('button', { name: /Tip calculator/ });
    fireEvent.click(screen.getByRole('button', { name: /Not in a folder/ }));
    expect(screen.getByText('Everything is in a folder')).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText('Search artifacts'), { target: { value: 'zzz' } });
    expect(screen.getByText('No artifacts match')).toBeInTheDocument();     // a search that finds nothing is different
  });

  it.each([
    [0, 'The folder is empty.'],
    [1, 'Its 1 artifact stays in your Library'],
    [3, 'Its 3 artifacts stay in your Library'],
  ])('deleting a folder with %i artifacts says what happens to them', async (count, text) => {
    load([art({})], [dir({ count })]);
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    await screen.findByRole('button', { name: /Tip calculator/ });
    fireEvent.click(screen.getByRole('button', { name: 'Options for Maths' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Delete' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(new RegExp(text.replace(/[.]/g, '\\.')))).toBeInTheDocument();
    expect(within(dialog).getByText(/Folders inside it move up a level/)).toBeInTheDocument();
  });

  it('a selected folder that was deleted drops the view back to all artifacts', async () => {
    load([art({ folder_id: 'af_1' })], [dir({ count: 1 })]);
    mocked.deleteArtifactFolder.mockResolvedValue({ deleted: 'af_1', unfiled: 1 });
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    await screen.findByRole('button', { name: /Tip calculator/ });
    fireEvent.click(screen.getByRole('button', { name: /^Maths/ }));
    load([art({ folder_id: null })], []);
    fireEvent.click(screen.getByRole('button', { name: 'Options for Maths' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Delete' }));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Delete folder' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: /^Maths/ })).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: /^All artifacts/ })).toHaveAttribute('aria-current', 'true');
    expect(screen.getByRole('button', { name: /Tip calculator/ })).toBeInTheDocument();
  });
});

describe('one artifact', () => {
  const detail = (over: Partial<ArtifactDetail> = {}): ArtifactDetail => ({ ...art({ id: 'ls_1', kind: 'lesson', title: 'Hash tables' }), memories: [], ...over });

  it('opens a lesson in Study, not in a viewer', async () => {
    load([art({ id: 'ls_1', kind: 'lesson', title: 'Hash tables' })]);
    mocked.artifact.mockResolvedValue(detail());
    const onOpenLesson = vi.fn();
    wrap(<ArtifactsView onOpenLesson={onOpenLesson} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Hash tables, Lesson' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Open in Study' }));
    expect(onOpenLesson).toHaveBeenCalledWith('ls_1');
  });

  it('opens a document in the viewer, running, and never sends it to Study', async () => {
    load([art({ id: 'ws_7', title: 'Tip calculator' })]);
    mocked.artifact.mockResolvedValue({ ...art({ id: 'ws_7', title: 'Tip calculator' }), memories: [] });
    mocked.workspace.mockResolvedValue({
      id: 'ws_7', title: 'Tip calculator', kind: 'html', version: 1, current_version: 1,
      files: { 'index.html': '<p>hi</p>' }, versions: [],
    });
    const onOpenLesson = vi.fn();
    wrap(<ArtifactsView onOpenLesson={onOpenLesson} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Tip calculator, Web page' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Open' }));
    expect(await screen.findByTitle('Preview of Tip calculator')).toBeInTheDocument();
    expect(mocked.workspace).toHaveBeenCalledWith('ws_7', undefined);
    expect(onOpenLesson).not.toHaveBeenCalled();
  });

  it('links a memory that is not linked yet, and offers none that already is', async () => {
    load([art({ id: 'ls_1', kind: 'lesson', title: 'Hash tables' })]);
    mocked.artifact.mockResolvedValueOnce(detail({ memories: [{ id: 'm1', text: 'Prefers worked examples.', category: null, created_at: 1, source: 'user' }] }));
    mocked.memories.mockResolvedValue({
      memories: [{ id: 'm1', text: 'Prefers worked examples.' }, { id: 'm2', text: 'Studies computer science.' }],
      stats: { total: 2, forgotten: 0, by_category: {} }, categories: [],
    });
    mocked.linkArtifactMemory.mockResolvedValue({ artifact_id: 'ls_1', memory_id: 'm2' });
    mocked.artifact.mockResolvedValue(detail());
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Hash tables, Lesson' }));
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText('Studies computer science.')).toBeInTheDocument();
    expect(within(dialog).getAllByText('Prefers worked examples.')).toHaveLength(1);   // linked, not offered again
    fireEvent.click(within(dialog).getByRole('button', { name: /Link memory: Studies/ }));
    await waitFor(() => expect(mocked.linkArtifactMemory).toHaveBeenCalledWith('ls_1', 'm2'));
  });

  it('says so when nothing is linked and no other memory exists', async () => {
    load([art({ id: 'ls_1', kind: 'lesson', title: 'Hash tables' })]);
    mocked.artifact.mockResolvedValue(detail());
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Hash tables, Lesson' }));
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText(/Nothing linked yet/)).toBeInTheDocument();
    expect(await within(dialog).findByText('No other memories to link.')).toBeInTheDocument();
  });

  it('marks a memory a lesson learned about the learner, and unlinks one', async () => {
    load([art({ id: 'ls_1', kind: 'lesson', title: 'Hash tables', memory_count: 1 })]);
    mocked.artifact.mockResolvedValue(detail({ memories: [{ id: 'm9', text: 'Got a hashing prediction wrong.', category: null, created_at: 1, source: 'lesson' }] }));
    mocked.unlinkArtifactMemory.mockResolvedValue({ removed: 1 });
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Hash tables, Lesson' }));
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText(/learned in this lesson/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: /Unlink memory: Got a hashing/ }));
    await waitFor(() => expect(mocked.unlinkArtifactMemory).toHaveBeenCalledWith('ls_1', 'm9'));
  });

  it('an artifact that was deleted meanwhile shows the server\'s message and cannot be opened', async () => {
    load([art({ id: 'ls_1', kind: 'lesson', title: 'Hash tables' })]);
    mocked.artifact.mockRejectedValue(new Error('That artifact doesn\'t exist any more.'));
    wrap(<ArtifactsView onOpenLesson={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Hash tables, Lesson' }));
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText(/doesn't exist any more/)).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Open' })).toBeDisabled();
  });
});
