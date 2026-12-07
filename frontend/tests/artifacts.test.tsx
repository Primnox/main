/* Artifacts, phase 1: the card, the panel for every kind, the sandbox, version
   stepping and restore, the Library tab, and the reducer that feeds the card. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ARTIFACT_CSP, PrimnoxFluentProvider, svgDataUrl, withArtifactCsp } from '@primnox/ui';
import { ArtifactCard } from '../src/app/ArtifactCard';
import { ArtifactPanel } from '../src/app/ArtifactPanel';
import { downloadName } from '../src/app/artifactMeta';
import { LibraryView } from '../src/app/views/LibraryView';
import { api, emptyState, emptyTurn, reduce, type ArtifactFull, type CrsEvent } from '../src/lib/crs';

vi.mock('../src/app/DiagramBlock', () => ({
  DiagramBlock: ({ source }: { source: string }) => <div data-testid="diagram">{source}</div>,
}));

const full = (over: Partial<ArtifactFull> = {}): ArtifactFull => ({
  id: 'art_1', conversation_id: 'c1', title: 'Budget', kind: 'markdown', language: null,
  current_version: 3, version: 3, content: '# Heading\n\nbody', summary: 'edited', turn_id: 't1',
  created_at: 1, updated_at: 2,
  versions: [1, 2, 3].map((v) => ({ version: v, summary: null, turn_id: null, created_at: v, bytes: 5 })),
  ...over,
});

const ui = (el: React.ReactElement) => render(<PrimnoxFluentProvider>{el}</PrimnoxFluentProvider>);
afterEach(() => vi.restoreAllMocks());

describe('the sandbox', () => {
  it('puts a CSP that blocks every request first in the page', () => {
    const doc = withArtifactCsp('<!doctype html><html><head><title>x</title></head><body><script>1</script></body></html>');
    expect(doc.indexOf('Content-Security-Policy')).toBeLessThan(doc.indexOf('<title>'));
    expect(doc.indexOf('Content-Security-Policy')).toBeLessThan(doc.indexOf('<script>'));
    for (const d of ["default-src 'none'", "connect-src 'none'", "frame-src 'none'", "form-action 'none'"]) {
      expect(ARTIFACT_CSP).toContain(d);
    }
    expect(ARTIFACT_CSP).not.toMatch(/https?:|\*/);
  });

  it('adds the policy to fragments, bare html and doctype-only pages, and drops <base>', () => {
    for (const src of ['<p>hi</p>', '<html><body>x</body></html>', '<!DOCTYPE html><p>x</p>', '']) {
      expect(withArtifactCsp(src)).toContain('Content-Security-Policy');
    }
    expect(withArtifactCsp('<head><base href="https://evil.example/"></head>')).not.toContain('evil.example');
    expect(withArtifactCsp('<!doctype html><p>x</p>').startsWith('<!doctype html>')).toBe(true);
  });

  it('runs scripts but never with allow-same-origin, popups or navigation', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'html', content: '<h1>hi</h1><script>fetch("https://x.test")</script>' }));
    const { container } = ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await waitFor(() => expect(container.querySelector('iframe')).not.toBeNull());
    const frame = container.querySelector('iframe') as HTMLIFrameElement;
    expect(frame.title).toBe('Budget');
    const tokens = (frame.getAttribute('sandbox') ?? '').split(/\s+/);
    expect(tokens).toEqual(['allow-scripts']);
    expect(frame.getAttribute('src')).toBeNull();
    expect(frame.srcdoc).toContain("connect-src 'none'");
    expect(frame.srcdoc).toContain('fetch("https://x.test")'); // content is untouched, just fenced
    expect(frame.getAttribute('referrerpolicy')).toBe('no-referrer');
  });

  it('shows svg through <img>, never as injected markup', async () => {
    const svg = '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script><rect/></svg>';
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'svg', content: svg }));
    const { container } = ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    const img = (await screen.findByRole('img', { name: 'Budget' })) as HTMLImageElement;
    expect(img.src).toBe(svgDataUrl(svg));
    expect(img.src.startsWith('data:image/svg+xml')).toBe(true);
    expect(container.querySelector('svg script, script')).toBeNull();
  });
});

describe('the card', () => {
  it('names the artifact, its kind and version, and opens on press', () => {
    const open = vi.fn();
    ui(<ArtifactCard id="art_1" title="Budget" kind="html" version={2} latest={4} onOpen={open} />);
    const card = screen.getByRole('button', { name: /Open Web page artifact: Budget, version 2/ });
    expect(card).toHaveTextContent('Web page · v2 · latest is v4');
    fireEvent.click(card);
    expect(open).toHaveBeenCalledWith('art_1');
  });

  it('is keyboard usable and shows the language for code', () => {
    const open = vi.fn();
    ui(<ArtifactCard id="a" title="Sorter" kind="code" language="python" version={1} onOpen={open} />);
    const card = screen.getByRole('button', { name: /Sorter/ });
    expect(card).toHaveTextContent('python · v1');
    expect(card.tagName).toBe('BUTTON'); // Enter and Space come with it
  });
});

describe('the panel', () => {
  it('shows a skeleton, then markdown through the chat renderer', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    expect(screen.getByRole('status', { name: 'Opening the artifact…' })).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Heading' })).toBeInTheDocument();
    expect(screen.queryByRole('status', { name: 'Opening the artifact…' })).toBeNull();
  });

  it('draws mermaid with the diagram block and code with the code block', async () => {
    const spy = vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'mermaid', content: 'graph TD; A-->B' }));
    const a = ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    expect(await screen.findByTestId('diagram')).toHaveTextContent('graph TD; A-->B');
    a.unmount();
    spy.mockResolvedValue(full({ kind: 'code', language: 'python', content: 'print(1)' }));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    expect(await screen.findByLabelText('Copy code')).toBeInTheDocument();
    expect(screen.getAllByText('python').length).toBeGreaterThanOrEqual(1);
  });

  it('toggles Preview and Source', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await screen.findByRole('heading', { name: 'Heading' });
    fireEvent.click(screen.getByRole('tab', { name: 'Source' }));
    const src = await screen.findByLabelText('Source of Budget');
    expect(src).toHaveTextContent('# Heading');
    expect(src).toHaveAttribute('tabindex', '0');
    expect(screen.queryByRole('heading', { name: 'Heading' })).toBeNull();
    fireEvent.click(screen.getByRole('tab', { name: 'Preview' }));
    expect(await screen.findByRole('heading', { name: 'Heading' })).toBeInTheDocument();
  });

  it('steps through versions, and restores an old one as a new version', async () => {
    const get = vi.spyOn(api, 'artifact').mockImplementation(async (_id, v) =>
      full({ version: v ?? 3, content: `text of v${v ?? 3}` }));
    const restore = vi.spyOn(api, 'restoreArtifact').mockResolvedValue({ id: 'art_1', version: 4 });
    const changed = vi.fn();
    ui(<ArtifactPanel id="art_1" onClose={() => {}} onChanged={changed} />);
    expect(await screen.findByText('Version 3 of 3')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Next version' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Restore this version' })).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Previous version' }));
    expect(await screen.findByText('Version 2 of 3')).toBeInTheDocument();
    expect(get).toHaveBeenLastCalledWith('art_1', 2);
    expect(await screen.findByText('text of v2')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Previous version' }));
    expect(await screen.findByText('Version 1 of 3')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Previous version' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Next version' }));
    expect(await screen.findByText('Version 2 of 3')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Restore this version' }));
    await waitFor(() => expect(restore).toHaveBeenCalledWith('art_1', 2));
    expect(changed).toHaveBeenCalled();
    // back on the newest
    expect(await screen.findByText('Version 3 of 3')).toBeInTheDocument();
  });

  it('re-reads when the chat announces a newer version, and follows it', async () => {
    const get = vi.spyOn(api, 'artifact').mockResolvedValue(full({ current_version: 3, version: 3 }));
    const r = ui(<ArtifactPanel id="art_1" liveVersion={3} onClose={() => {}} />);
    await screen.findByText('Version 3 of 3');
    get.mockResolvedValue(full({ current_version: 4, version: 4, content: 'newest' }));
    r.rerender(<PrimnoxFluentProvider><ArtifactPanel id="art_1" liveVersion={4} onClose={() => {}} /></PrimnoxFluentProvider>);
    expect(await screen.findByText('Version 4 of 4')).toBeInTheDocument();
  });

  it('copies the source', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    const write = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: write }, configurable: true });
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await screen.findByText('Version 3 of 3');
    fireEvent.click(screen.getByRole('button', { name: 'Copy' }));
    await waitFor(() => expect(write).toHaveBeenCalledWith('# Heading\n\nbody'));
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument();
  });

  it('downloads a file named for the title and kind', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ title: 'a/b: plan?' }));
    const create = vi.fn(() => 'blob:x');
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe('a b plan.md');
    });
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await screen.findByText('Version 3 of 3');
    fireEvent.click(screen.getByRole('button', { name: 'Download' }));
    expect(click).toHaveBeenCalled();
    expect(downloadName('', 'code', 'rust')).toBe('artifact.rs');
    expect(downloadName('x', 'mermaid')).toBe('x.mmd');
  });

  it('says so, with a retry, when it cannot open', async () => {
    const get = vi.spyOn(api, 'artifact').mockRejectedValue(new Error('no artifact art_1'));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('no artifact art_1');
    get.mockResolvedValue(full());
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Version 3 of 3')).toBeInTheDocument();
  });

  it('keeps the old version on screen and says why when restore fails', async () => {
    vi.spyOn(api, 'artifact').mockImplementation(async (_i, v) => full({ version: v ?? 3 }));
    vi.spyOn(api, 'restoreArtifact').mockRejectedValue(new Error('artifact art_1 has no version 2'));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await screen.findByText('Version 3 of 3');
    fireEvent.click(screen.getByRole('button', { name: 'Previous version' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Restore this version' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('has no version 2');
    expect(screen.getByText('Version 2 of 3')).toBeInTheDocument();
  });

  it('closes on the button and on Escape', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    const close = vi.fn();
    ui(<ArtifactPanel id="art_1" onClose={close} />);
    await screen.findByText('Version 3 of 3');
    fireEvent.click(screen.getByRole('button', { name: 'Close artifact' }));
    fireEvent.keyDown(screen.getByRole('complementary'), { key: 'Escape' });
    expect(close).toHaveBeenCalledTimes(2);
  });
});

describe('the Library tab', () => {
  const rows = [
    { id: 'a1', conversation_id: 'c1', conversation_title: 'Trip', title: 'Packing list', kind: 'markdown', language: null, current_version: 2, bytes: 9, created_at: 1, updated_at: 5 },
    { id: 'a2', conversation_id: 'c2', title: 'Budget app', kind: 'html', language: null, current_version: 1, bytes: 9, created_at: 1, updated_at: 4 },
  ];
  const open = async () => {
    vi.spyOn(api, 'assets').mockResolvedValue({ assets: [] } as never);
    const onOpen = vi.fn();
    ui(<LibraryView onOpenArtifact={onOpen} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Artifacts' }));
    return onOpen;
  };

  it('lists artifacts, filters by title, and opens one in its chat', async () => {
    vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: rows } as never);
    const onOpen = await open();
    expect(await screen.findByRole('button', { name: 'Open Packing list' })).toHaveTextContent('Trip');
    const search = screen.getByPlaceholderText('Search artifacts…');
    fireEvent.change(search, { target: { value: 'BUDGET' } });
    expect(screen.queryByRole('button', { name: 'Open Packing list' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Open Budget app' }));
    expect(onOpen).toHaveBeenCalledWith(expect.objectContaining({ id: 'a2', conversation_id: 'c2' }));
    fireEvent.change(search, { target: { value: 'zzz' } });
    expect(await screen.findByText('Nothing matches')).toBeInTheDocument();
  });

  it('shows a skeleton while loading, an empty state, and an error', async () => {
    let resolve!: (v: unknown) => void;
    const spy = vi.spyOn(api, 'artifacts').mockReturnValue(new Promise((r) => (resolve = r)) as never);
    await open();
    expect(screen.getByRole('status', { name: 'Loading artifacts…' })).toBeInTheDocument();
    await act(async () => resolve({ artifacts: [] }));
    expect(await screen.findByText('No artifacts yet')).toBeInTheDocument();

    spy.mockRejectedValue(new Error('down'));
    fireEvent.click(screen.getByRole('tab', { name: 'All' }));
    fireEvent.click(screen.getByRole('tab', { name: 'Artifacts' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('down');
  });

  it('deletes one', async () => {
    vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: rows } as never);
    const del = vi.spyOn(api, 'deleteArtifact').mockResolvedValue({ id: 'a1', deleted: true });
    await open();
    fireEvent.click(await screen.findByRole('button', { name: 'Delete Packing list' }));
    await waitFor(() => expect(del).toHaveBeenCalledWith('a1'));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Open Packing list' })).toBeNull());
  });
});

describe('the reducer', () => {
  const base = () => ({ ...emptyState(), id: 'c1', turns: [emptyTurn('t1', 'make it', 1)] });
  const ev = (kind: string, payload: object, seq = 1): CrsEvent => ({
    event_id: `e${seq}`, sequence: seq, ts: 1, scope: 'conversation', conversation_id: 'c1', turn_id: 't1', kind, payload,
  });

  it('adds a card on created, moves its version on updated, ignores renames', () => {
    let s = reduce(base(), ev('artifact.created', { artifact_id: 'a', title: 'T', kind: 'html', version: 1 }));
    expect(s.turns[0].artifacts).toEqual([{ id: 'a', title: 'T', kind: 'html', language: null, version: 1 }]);
    s = reduce(s, ev('artifact.updated', { artifact_id: 'a', title: 'T', kind: 'html', version: 2, change: 'edited' }, 2));
    expect(s.turns[0].artifacts).toHaveLength(1);
    expect(s.turns[0].artifacts![0].version).toBe(2);
    s = reduce(s, ev('artifact.updated', { artifact_id: 'a', title: 'New', kind: 'html', version: 2, change: 'renamed' }, 3));
    expect(s.turns[0].artifacts![0].title).toBe('T');
    s = reduce(s, ev('artifact.updated', { artifact_id: 'b', title: 'B', kind: 'svg', version: 3 }, 4));
    expect(s.turns[0].artifacts!.map((a) => a.id)).toEqual(['a', 'b']);
  });
});
