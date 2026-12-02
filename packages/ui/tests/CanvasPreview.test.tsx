/* The viewer's Preview/Code switch and the frame it runs a page in.
 *
 * What is under test is the part that must not give way: the frame is
 * sandboxed with scripts only and never given the app's origin, what the page
 * reports is shown as text, and an artifact with no page is not offered a
 * preview it cannot have. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import type { ReactElement } from 'react';
import { Canvas } from '../src/components/Canvas';
import { PreviewFrame } from '../src/components/PreviewFrame';
import { HostContext, noopHost, type UiHost } from '../src/host';
import { buildPreview, type PreviewOk } from '../src/lib/preview';

const ws = (over: Record<string, unknown> = {}) => ({
  id: 'ws_1', title: 'Tip calculator', kind: 'html', version: 1, current_version: 1,
  files: { 'index.html': '<!doctype html><title>Tip</title><input id=bill><script>window.ran=1</script>' },
  versions: [{ version: 1, summary: 'first', created_at: 1 }],
  ...over,
});

const withHost = (workspace: unknown, ui: ReactElement) => {
  const host: UiHost = { ...noopHost, workspace: vi.fn(async () => workspace) as UiHost['workspace'] };
  return render(<HostContext.Provider value={host}>{ui}</HostContext.Provider>);
};

const framePreview = (): PreviewOk => {
  const r = buildPreview({ 'index.html': '<p>hi</p>' });
  if (!r.ok) throw new Error('not previewable');
  return r;
};

describe('the viewer', () => {
  it('runs an HTML artifact in a sandboxed frame by default, with scripts and nothing else allowed', async () => {
    withHost(ws(), <Canvas id="ws_1" variant="panel" />);
    const frame = await screen.findByTitle('Preview of Tip calculator');
    expect(frame.getAttribute('sandbox')).toBe('allow-scripts');
    expect(frame.getAttribute('sandbox')).not.toMatch(/same-origin|top-navigation|popups|forms|modals|downloads/);
    expect(frame.getAttribute('referrerpolicy')).toBe('no-referrer');
    expect(frame.getAttribute('srcdoc')).toContain('Content-Security-Policy');
    expect(frame.getAttribute('srcdoc')).toContain('window.ran=1');
    expect(screen.getByRole('button', { name: /Preview/, pressed: true })).toBeInTheDocument();
  });

  it('shows the source on Code and the page again on Preview', async () => {
    withHost(ws(), <Canvas id="ws_1" variant="panel" />);
    await screen.findByTitle('Preview of Tip calculator');
    fireEvent.click(screen.getByRole('button', { name: 'Code' }));
    expect(screen.queryByTitle('Preview of Tip calculator')).not.toBeInTheDocument();
    expect(screen.getByText(/window\.ran=1/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Preview' }));
    expect(await screen.findByTitle('Preview of Tip calculator')).toBeInTheDocument();
  });

  it('offers no switch for an artifact with no page, and says why for React', async () => {
    withHost(ws({ kind: 'react', files: { 'App.jsx': 'export default () => null' } }), <Canvas id="ws_1" variant="panel" />);
    expect(await screen.findByText(/Primnox can't build it/)).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'View' })).not.toBeInTheDocument();
    expect(screen.queryByTitle(/Preview of/)).not.toBeInTheDocument();
  });

  it('does not preview a markdown document or a script', async () => {
    const { unmount } = withHost(ws({ kind: 'markdown', files: { 'notes.md': '# Hello' } }), <Canvas id="ws_1" variant="panel" />);
    await screen.findByText('Hello');
    expect(screen.queryByRole('group', { name: 'View' })).not.toBeInTheDocument();
    unmount();
    withHost(ws({ kind: 'python', files: { 'a.py': 'print(1)' } }), <Canvas id="ws_1" variant="panel" />);
    await screen.findByText('print(1)');
    expect(screen.queryByRole('group', { name: 'View' })).not.toBeInTheDocument();
  });

  it('shows the code, with a reason, when the page is empty', async () => {
    withHost(ws({ files: { 'index.html': '   ', 'style.css': 'a{}' } }), <Canvas id="ws_1" variant="panel" />);
    expect(await screen.findByText('This page is empty.')).toBeInTheDocument();
    expect(screen.queryByTitle(/Preview of/)).not.toBeInTheDocument();
  });

  it('previews a page that belongs to a workspace of another kind', async () => {
    withHost(ws({ kind: 'react', files: { 'index.html': '<p>demo</p>', 'App.jsx': 'x' } }), <Canvas id="ws_1" variant="panel" />);
    expect(await screen.findByTitle('Preview of Tip calculator')).toBeInTheDocument();
  });

  it('keeps the file tabs for the code view only', async () => {
    withHost(ws({ files: { 'index.html': '<p>x</p>', 'app.js': 'var a' } }), <Canvas id="ws_1" variant="panel" />);
    await screen.findByTitle('Preview of Tip calculator');
    expect(screen.queryByRole('button', { name: 'app.js' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Code' }));
    expect(screen.getByRole('button', { name: 'app.js' })).toBeInTheDocument();
  });
});

describe('the frame', () => {
  const frameOf = () => screen.getByTitle('Preview of Demo') as HTMLIFrameElement;
  const say = (source: Window | null, data: unknown) =>
    fireEvent(window, new MessageEvent('message', { data, source }));

  it('shows an error the page reports, as text, with its line', async () => {
    render(<PreviewFrame title="Demo" preview={framePreview()} />);
    say(frameOf().contentWindow, { __primnoxPreview: true, type: 'error', message: 'x is not defined', line: 7 });
    expect(await screen.findByRole('alert')).toHaveTextContent('The page reported an error: x is not defined (line 7)');
  });

  it('shows what is injected in a message as plain text, never as markup', async () => {
    render(<PreviewFrame title="Demo" preview={framePreview()} />);
    say(frameOf().contentWindow, { __primnoxPreview: true, type: 'error', message: '<img src=x onerror=alert(1)>', line: 0 });
    const alert = await screen.findByRole('alert');
    expect(alert.querySelector('img')).toBeNull();
    expect(alert).toHaveTextContent('<img src=x onerror=alert(1)>');
  });

  it('ignores a message from anything but its own frame, or without the marker', () => {
    render(<PreviewFrame title="Demo" preview={framePreview()} />);
    say(window, { __primnoxPreview: true, type: 'error', message: 'from the app itself' });
    say(null, { __primnoxPreview: true, type: 'error', message: 'from nowhere' });
    say(frameOf().contentWindow, { type: 'error', message: 'no marker' });
    say(frameOf().contentWindow, 'a string');
    say(frameOf().contentWindow, null);
    say(frameOf().contentWindow, { __primnoxPreview: true, type: 'error', message: 42 });
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('says a link was not followed, and cuts a long one', async () => {
    render(<PreviewFrame title="Demo" preview={framePreview()} />);
    say(frameOf().contentWindow, { __primnoxPreview: true, type: 'link', href: `https://x.example/${'a'.repeat(400)}` });
    const note = await screen.findByRole('status', { name: '' });
    expect(note.textContent!.length).toBeLessThan(200);
    expect(note).toHaveTextContent("Links don't open from a preview");
  });

  it('reload gives the page a fresh frame and clears what was reported', async () => {
    render(<PreviewFrame title="Demo" preview={framePreview()} />);
    const first = frameOf();
    say(first.contentWindow, { __primnoxPreview: true, type: 'error', message: 'boom', line: 1 });
    await screen.findByRole('alert');
    fireEvent.click(screen.getByRole('button', { name: 'Reload preview' }));
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
    expect(frameOf()).not.toBe(first);
  });

  it('names what the page asked for and could not have', () => {
    const r = buildPreview({ 'index.html': '<script src="https://cdn.example/x.js"></script><script src="gone.js"></script>' });
    if (!r.ok) throw new Error('x');
    render(<PreviewFrame title="Demo" preview={r} />);
    expect(screen.getByText(/Not in this artifact: gone\.js/)).toBeInTheDocument();
    expect(screen.getByText(/Blocked, a preview has no network: https:\/\/cdn\.example\/x\.js/)).toBeInTheDocument();
    expect(within(document.body).queryByText(/Running in a sandbox/)).not.toBeInTheDocument();
  });
});
