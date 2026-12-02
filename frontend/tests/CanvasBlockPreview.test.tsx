/* The desktop app's document viewer running a page. This is the viewer users
 * see (in a chat, in Notes, and from Library > Artifacts), so this is where the
 * wall around a model-written page is checked: scripts only, never the app's
 * origin, what the page says back shown as text. */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';

vi.mock('../src/lib/crs', () => ({ api: { workspace: vi.fn(), revert: vi.fn(), diff: vi.fn() } }));

import { api } from '../src/lib/crs';
import { CanvasBlock } from '../src/app/CanvasBlock';

const mocked = api as unknown as Record<string, ReturnType<typeof vi.fn>>;
const ws = (over: Record<string, unknown> = {}) => ({
  id: 'ws_1', title: 'Tip calculator', kind: 'html', version: 1, current_version: 1,
  files: { 'index.html': '<!doctype html><link rel=stylesheet href=style.css><b id=o></b><script src=app.js></script>', 'style.css': 'b{color:red}', 'app.js': 'window.ran=1' },
  versions: [{ version: 1, summary: 'first', created_at: 1 }],
  ...over,
});
const show = (workspace: unknown, props: Record<string, unknown> = {}) => {
  mocked.workspace.mockResolvedValue(workspace);
  return render(
    <PrimnoxFluentProvider>
      <CanvasBlock id="ws_1" title="Tip calculator" version={1} {...props} />
    </PrimnoxFluentProvider>,
  );
};
const frame = () => screen.getByTitle('Preview of Tip calculator') as HTMLIFrameElement;
const say = (source: Window | null, data: unknown) => fireEvent(window, new MessageEvent('message', { data, source }));

beforeEach(() => { Object.values(mocked).forEach((fn) => fn.mockReset()); });

describe('a page the artifact can run', () => {
  it('runs in a frame that has scripts and nothing else, with the files folded in', async () => {
    show(ws());
    await screen.findByTitle('Preview of Tip calculator');
    const f = frame();
    expect(f.getAttribute('sandbox')).toBe('allow-scripts');
    expect(f.getAttribute('sandbox')).not.toMatch(/same-origin|top-navigation|popups|forms|modals|downloads|pointer-lock/);
    expect(f.getAttribute('referrerpolicy')).toBe('no-referrer');
    const doc = f.getAttribute('srcdoc')!;
    expect(doc).toContain('Content-Security-Policy');
    expect(doc).toContain('<style>b{color:red}</style>');
    expect(doc).toContain('<script>window.ran=1</script>');
    expect(screen.getByRole('tab', { name: 'Preview' })).toHaveAttribute('aria-selected', 'true');
  });

  it('shows the source on Code, with a tab for each file, and runs again on Preview', async () => {
    show(ws());
    await screen.findByTitle('Preview of Tip calculator');
    fireEvent.click(screen.getByRole('tab', { name: 'Code' }));
    expect(screen.queryByTitle('Preview of Tip calculator')).not.toBeInTheDocument();
    expect(screen.getByRole('tablist', { name: 'Files' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'style.css' }));
    expect(screen.getByText('b{color:red}')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Preview' }));
    expect(await screen.findByTitle('Preview of Tip calculator')).toBeInTheDocument();
  });

  it('keeps Code selected while another artifact is not opened, and starts a different one on Preview', async () => {
    const { rerender } = show(ws());
    await screen.findByTitle('Preview of Tip calculator');
    fireEvent.click(screen.getByRole('tab', { name: 'Code' }));
    mocked.workspace.mockResolvedValue(ws({ id: 'ws_2', title: 'Other page', files: { 'index.html': '<p>other</p>' } }));
    rerender(
      <PrimnoxFluentProvider><CanvasBlock id="ws_2" title="Other page" version={1} /></PrimnoxFluentProvider>,
    );
    expect(await screen.findByTitle('Preview of Other page')).toBeInTheDocument();
  });

  it('does not call a page that is still loading a preview, and shows no version of 0', async () => {
    mocked.workspace.mockReturnValue(new Promise(() => undefined));
    render(<PrimnoxFluentProvider><CanvasBlock id="ws_1" title="Tip calculator" version={0} /></PrimnoxFluentProvider>);
    expect(screen.getByText('Opening…')).toBeInTheDocument();
    expect(screen.queryByText(/v0/)).not.toBeInTheDocument();
    expect(screen.queryByTitle(/Preview of/)).not.toBeInTheDocument();
  });
});

describe('an artifact that is not a page', () => {
  it('offers no switch for a note, and reads it as prose as before', async () => {
    show(ws({ kind: 'markdown', files: { 'notes.md': '# Groceries\n\n- eggs' } }));
    expect(await screen.findByText('Groceries')).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Preview' })).not.toBeInTheDocument();
  });

  it('shows React source as code and says why it cannot run', async () => {
    show(ws({ kind: 'react', files: { 'App.jsx': 'export default () => null' } }));
    expect(await screen.findByText(/can't build it/)).toBeInTheDocument();
    expect(screen.getByText(/export default/)).toBeInTheDocument();
    expect(screen.queryByTitle(/Preview of/)).not.toBeInTheDocument();
  });

  it('still previews the page that comes with a React workspace', async () => {
    show(ws({ kind: 'react', files: { 'index.html': '<p>demo</p>', 'App.jsx': 'x' } }));
    expect(await screen.findByTitle('Preview of Tip calculator')).toBeInTheDocument();
    expect(screen.queryByText(/can't build it/)).not.toBeInTheDocument();
  });

  it('says a blank page is blank and shows what there is', async () => {
    show(ws({ files: { 'index.html': '   ', 'style.css': 'a{}' } }));
    expect(await screen.findByText('This page is empty.')).toBeInTheDocument();
    expect(screen.queryByTitle(/Preview of/)).not.toBeInTheDocument();
  });

  it('shows the code, with the reason, for a page too large to run', async () => {
    show(ws({ files: { 'index.html': `<p>${'x'.repeat(4_100_000)}</p>` } }));
    expect(await screen.findByText(/too large to preview/)).toBeInTheDocument();
  });

  it('a workspace with no files does not crash the viewer', async () => {
    show(ws({ files: {} }));
    await waitFor(() => expect(screen.queryByText('Opening…')).not.toBeInTheDocument());
    expect(screen.queryByTitle(/Preview of/)).not.toBeInTheDocument();
  });
});

describe('what the page says back', () => {
  it('shows an error it reports, as text and with its line', async () => {
    show(ws());
    await screen.findByTitle('Preview of Tip calculator');
    say(frame().contentWindow, { __primnoxPreview: true, type: 'error', message: 'x is not defined', line: 3 });
    expect(await screen.findByRole('alert')).toHaveTextContent('The page reported an error: x is not defined (line 3)');
  });

  it('never turns a message into markup', async () => {
    show(ws());
    await screen.findByTitle('Preview of Tip calculator');
    say(frame().contentWindow, { __primnoxPreview: true, type: 'error', message: '<img src=x onerror=alert(1)>', line: 0 });
    const alert = await screen.findByRole('alert');
    expect(alert.querySelector('img')).toBeNull();
  });

  it('ignores a message that did not come from its own frame', async () => {
    show(ws());
    await screen.findByTitle('Preview of Tip calculator');
    say(window, { __primnoxPreview: true, type: 'error', message: 'from the app' });
    say(null, { __primnoxPreview: true, type: 'error', message: 'from nowhere' });
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('reload gives a fresh frame and clears the error', async () => {
    show(ws());
    await screen.findByTitle('Preview of Tip calculator');
    const first = frame();
    say(first.contentWindow, { __primnoxPreview: true, type: 'error', message: 'boom', line: 1 });
    await screen.findByRole('alert');
    fireEvent.click(screen.getByRole('button', { name: 'Reload preview' }));
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
    expect(frame()).not.toBe(first);
  });

  it('names what could not load: a missing file, and a CDN that the sandbox blocks', async () => {
    show(ws({ files: { 'index.html': '<script src=gone.js></script><script src="https://cdn.example/x.js"></script>' } }));
    expect(await screen.findByText(/Not in this artifact: gone\.js/)).toBeInTheDocument();
    expect(screen.getByText(/Blocked, a preview has no network: https:\/\/cdn\.example\/x\.js/)).toBeInTheDocument();
  });
});
