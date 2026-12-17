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

  it('gives a page storage that works where the real one throws', () => {
    const doc = withArtifactCsp('<head></head>');
    const shim = /<script>([\s\S]*?)<\/script>/.exec(doc)![1];
    const fake: Record<string, any> = {};
    for (const n of ['localStorage', 'sessionStorage']) {
      Object.defineProperty(fake, n, { configurable: true, get: () => { throw new Error('SecurityError'); } });
    }
    new Function('window', shim)(fake);
    expect(fake.localStorage.getItem('todos')).toBeNull();
    fake.localStorage.setItem('todos', 3);
    expect(fake.localStorage.getItem('todos')).toBe('3');
    expect(fake.localStorage.length).toBe(1);
    fake.localStorage.removeItem('todos');
    expect(fake.localStorage.length).toBe(0);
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
    // allow-forms so a page's own submit handler runs; the policy's
    // form-action 'none' still stops a form being sent anywhere.
    expect(tokens).toEqual(['allow-scripts', 'allow-forms']);
    expect(frame.srcdoc).toContain("form-action 'none'");
    expect(frame.getAttribute('src')).toBeNull();
    expect(frame.srcdoc).toContain("connect-src 'none'");
    expect(frame.srcdoc).toContain('fetch("https://x.test")'); // content is untouched, just fenced
    expect(frame.getAttribute('referrerpolicy')).toBe('no-referrer');
  });

  it('refreshes a page without fetching it again, and only offers that for pages', async () => {
    const spy = vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'html', content: '<h1>hi</h1>' }));
    const { container } = ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await waitFor(() => expect(container.querySelector('iframe')).not.toBeNull());
    const before = container.querySelector('iframe');
    const calls = spy.mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Refresh the page' }));
    await waitFor(() => expect(container.querySelector('iframe')).not.toBe(before));
    expect(spy.mock.calls.length).toBe(calls);
  });

  it('points at part of a page and asks for a change to just that part', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'html', content: '<button id="go">Buy now</button>' }));
    const onAsk = vi.fn();
    const { container } = ui(<ArtifactPanel id="art_1" onClose={() => {}} onAsk={onAsk} />);
    await waitFor(() => expect(container.querySelector('iframe')).not.toBeNull());
    const frame = container.querySelector('iframe') as HTMLIFrameElement;
    expect(frame.srcdoc).toContain('pnxPicked'); // the picker is in the page
    fireEvent.click(screen.getByRole('button', { name: 'Point and change' }));
    // The page reports the click; only this frame's messages count.
    act(() => {
      window.dispatchEvent(new MessageEvent('message', { source: frame.contentWindow, data: { pnxPicked: { tag: 'button', text: 'Buy now', outer: '<button id="go">Buy now</button>', path: 'body > button#go' } } }));
    });
    const input = await screen.findByLabelText('What should change in the chosen part');
    fireEvent.change(input, { target: { value: 'make it green' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send change' }));
    expect(onAsk).toHaveBeenCalledOnce();
    const text = onAsk.mock.calls[0][0] as string;
    expect(text).toContain('make it green');
    expect(text).toContain('Buy now');
    expect(text).toContain('body > button#go');
  });

  it('ignores a pick that did not come from the page', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'html', content: '<p>x</p>' }));
    const { container } = ui(<ArtifactPanel id="art_1" onClose={() => {}} onAsk={() => {}} />);
    await waitFor(() => expect(container.querySelector('iframe')).not.toBeNull());
    act(() => {
      window.dispatchEvent(new MessageEvent('message', { source: window, data: { pnxPicked: { tag: 'p', text: 'x', outer: '', path: 'p' } } }));
    });
    expect(screen.queryByLabelText('What should change in the chosen part')).toBeNull();
  });

  it('can be changed by hand without a chat to ask in, but not asked about', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'html', content: '<p>x</p>' }));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Point and change' }));
    expect(screen.getByRole('region', { name: 'Change part of the page' })).toBeTruthy();
    expect(screen.queryByLabelText('What should change in the chosen part')).toBeNull();
  });

  it('has no refresh for a document', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await screen.findByText('Heading');
    expect(screen.queryByRole('button', { name: 'Refresh the page' })).toBeNull();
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
    expect(card).toHaveTextContent('Web page · Version 2 · latest is 4');
    fireEvent.click(card);
    expect(open).toHaveBeenCalledWith('art_1');
  });

  it('is keyboard usable and shows the language for code', () => {
    const open = vi.fn();
    ui(<ArtifactCard id="a" title="Sorter" kind="code" language="python" version={2} onOpen={open} />);
    const card = screen.getByRole('button', { name: /^Open .*Sorter/ });
    expect(card).toHaveTextContent('Python · Version 2');
    expect(card.tagName).toBe('BUTTON'); // Enter and Space come with it
  });

  it('downloads that version without opening it', async () => {
    const get = vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'code', language: 'python', title: 'Sorter', content: 'x' }));
    Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:x'), revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe('Sorter.py');
    });
    const open = vi.fn();
    ui(<ArtifactCard id="a" title="Sorter" kind="code" language="python" version={2} onOpen={open} />);
    fireEvent.click(screen.getByRole('button', { name: 'Download Sorter' }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(get).toHaveBeenCalledWith('a', 2);
    expect(open).not.toHaveBeenCalled();
  });
});

/* The version menu's button names the version on screen. */
const onVersion = (v: number, of: number) => screen.findByRole('button', { name: new RegExp(`^Version ${v} of ${of}\\b`) });
const pickVersion = async (v: number) => {
  fireEvent.click(screen.getByRole('button', { name: /Choose a version/ }));
  fireEvent.click(await screen.findByRole('menuitemradio', { name: new RegExp(`^Version ${v}\\b`) }));
};

describe('the panel', () => {
  it('shows a skeleton, then markdown through the chat renderer', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    expect(screen.getByRole('status', { name: 'Opening the artifact…' })).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Heading' })).toBeInTheDocument();
    expect(screen.queryByRole('status', { name: 'Opening the artifact…' })).toBeNull();
  });

  it('draws mermaid with the diagram block, and code opens on the code with no switch', async () => {
    const spy = vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'mermaid', content: 'graph TD; A-->B' }));
    const a = ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    expect(await screen.findByTestId('diagram')).toHaveTextContent('graph TD; A-->B');
    a.unmount();
    spy.mockResolvedValue(full({ kind: 'code', language: 'python', content: 'print(1)' }));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    expect(await screen.findByLabelText('Copy code')).toBeInTheDocument();
    expect(screen.getAllByText('python').length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByRole('tab', { name: 'Preview' })).toBeNull();
  });

  const mode = async (to: string) => {
    fireEvent.click(screen.getByRole('button', { name: /^Mode:/ }));
    fireEvent.click(await screen.findByRole('menuitemradio', { name: to }));
  };
  it('works on a document, looks at it, or shows its text', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await screen.findByRole('heading', { name: 'Heading' });
    expect(screen.getByRole('textbox', { name: 'Budget' })).toHaveAttribute('contenteditable', 'true');
    await mode('As text');
    const src = await screen.findByLabelText('Code of Budget');
    expect(src).toHaveTextContent('# Heading');
    expect(src).toHaveAttribute('tabindex', '0');
    expect(screen.queryByRole('heading', { name: 'Heading' })).toBeNull();
    await mode('Viewing');
    expect(await screen.findByRole('heading', { name: 'Heading' })).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: 'Budget' })).toBeNull();
  });

  it('picks versions from the menu, and restores an old one as a new version', async () => {
    const get = vi.spyOn(api, 'artifact').mockImplementation(async (_id, v) =>
      full({ version: v ?? 3, content: `text of v${v ?? 3}` }));
    const restore = vi.spyOn(api, 'restoreArtifact').mockResolvedValue({ id: 'art_1', version: 4 });
    const changed = vi.fn();
    ui(<ArtifactPanel id="art_1" onClose={() => {}} onChanged={changed} />);
    expect(await onVersion(3, 3)).toHaveTextContent('v3');
    expect(screen.queryByRole('button', { name: 'Restore this version' })).toBeNull();

    await pickVersion(1);
    expect(await onVersion(1, 3)).toBeInTheDocument();
    expect(get).toHaveBeenLastCalledWith('art_1', 1);
    expect(await screen.findByText('text of v1')).toBeInTheDocument();
    await pickVersion(2);
    expect(await screen.findByText('text of v2')).toBeInTheDocument();
    expect(screen.getByText(/Version 2 of 3/, { selector: 'span' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Restore this version' }));
    await waitFor(() => expect(restore).toHaveBeenCalledWith('art_1', 2));
    expect(changed).toHaveBeenCalled();
    // back on the newest
    expect(await onVersion(3, 3)).toBeInTheDocument();
  });

  it('re-reads when the chat announces a newer version, and follows it', async () => {
    const get = vi.spyOn(api, 'artifact').mockResolvedValue(full({ current_version: 3, version: 3 }));
    const r = ui(<ArtifactPanel id="art_1" liveVersion={3} onClose={() => {}} />);
    await onVersion(3, 3);
    get.mockResolvedValue(full({ current_version: 4, version: 4, content: 'newest' }));
    r.rerender(<PrimnoxFluentProvider><ArtifactPanel id="art_1" liveVersion={4} onClose={() => {}} /></PrimnoxFluentProvider>);
    expect(await onVersion(4, 4)).toBeInTheDocument();
  });

  it('copies the source', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    const write = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: write }, configurable: true });
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await onVersion(3, 3);
    fireEvent.click(screen.getByRole('button', { name: 'Share' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Copy' }));
    await waitFor(() => expect(write).toHaveBeenCalledWith('# Heading\n\nbody'));
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument();
  });

  it('downloads a file named for the title and kind, from Share', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ title: 'a/b: plan?' }));
    const create = vi.fn(() => 'blob:x');
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe('a b plan.md');
    });
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await onVersion(3, 3);
    fireEvent.click(screen.getByRole('button', { name: 'Share' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: /Download as Markdown/ }));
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
    expect(await onVersion(3, 3)).toBeInTheDocument();
  });

  it('keeps the old version on screen and says why when restore fails', async () => {
    vi.spyOn(api, 'artifact').mockImplementation(async (_i, v) => full({ version: v ?? 3 }));
    vi.spyOn(api, 'restoreArtifact').mockRejectedValue(new Error('artifact art_1 has no version 2'));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await onVersion(3, 3);
    await pickVersion(2);
    fireEvent.click(await screen.findByRole('button', { name: 'Restore this version' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('has no version 2');
    expect(await onVersion(2, 3)).toBeInTheDocument();
  });

  it('closes on the button and on Escape', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    const close = vi.fn();
    ui(<ArtifactPanel id="art_1" onClose={close} />);
    await onVersion(3, 3);
    fireEvent.click(screen.getByRole('button', { name: 'Close artifact' }));
    fireEvent.keyDown(screen.getByRole('complementary'), { key: 'Escape' });
    expect(close).toHaveBeenCalledTimes(2);
  });

  it("says when a web page throws, and Try fixing asks in the chat", async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'html', content: '<p>x</p>' }));
    const ask = vi.fn();
    const { container } = ui(<ArtifactPanel id="art_1" onClose={() => {}} onAsk={ask} />);
    await waitFor(() => expect(container.querySelector('iframe')).not.toBeNull());
    const frame = container.querySelector('iframe') as HTMLIFrameElement;
    expect(frame.srcdoc.indexOf('pnxArtifactError')).toBeGreaterThan(frame.srcdoc.indexOf('Content-Security-Policy'));
    // A message from some other window is ignored; the frame's own is shown.
    act(() => { window.dispatchEvent(new MessageEvent('message', { data: { pnxArtifactError: 'forged' }, source: window })); });
    expect(screen.queryByText('This page hit an error')).toBeNull();
    // The frame can be in the page before the panel's message listener is, so
    // under load a single dispatch could be missed: send it until it is shown.
    await waitFor(() => {
      act(() => { window.dispatchEvent(new MessageEvent('message', { data: { pnxArtifactError: 'x is not defined (line 3)' }, source: frame.contentWindow })); });
      expect(screen.getByText('This page hit an error')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: 'Try fixing' }));
    expect(ask).toHaveBeenCalledWith(expect.stringContaining('x is not defined (line 3)'));
    expect(ask.mock.calls[0][0]).toContain('"Budget" (version 3)');
  });

  it('offers Edit and Explain on selected text, about that passage', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ content: '# Heading\n\nThe budget is tight.' }));
    const ask = vi.fn();
    ui(<ArtifactPanel id="art_1" onClose={() => {}} onAsk={ask} />);
    const para = await screen.findByText('The budget is tight.');
    const select = () => {
      const range = document.createRange();
      range.selectNodeContents(para);
      const s = window.getSelection()!;
      s.removeAllRanges();
      s.addRange(range);
      fireEvent.mouseUp(para);
    };
    select();
    fireEvent.click(await screen.findByRole('button', { name: 'Explain' }));
    expect(ask).toHaveBeenLastCalledWith('Explain this part of the artifact "Budget":\n\n> The budget is tight.');

    select();
    fireEvent.click(await screen.findByRole('button', { name: 'Edit' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Describe the change to the selected text' }), { target: { value: 'Make it upbeat' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send edit' }));
    expect(ask).toHaveBeenLastCalledWith('In the artifact "Budget", change this passage:\n\n> The budget is tight.\n\nMake it upbeat');
  });
});

describe('the panel, like Claude', () => {
  it('moves focus into its header when the person opens it, and not otherwise', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    const r = ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await onVersion(3, 3);
    expect(document.activeElement).toBe(document.body);
    expect(screen.getByRole('complementary', { name: 'Artifact panel: Budget' })).toBeInTheDocument();
    r.rerender(<PrimnoxFluentProvider><ArtifactPanel id="art_1" focusToken={1} onClose={() => {}} /></PrimnoxFluentProvider>);
    await waitFor(() => expect(document.activeElement).toHaveAttribute('role', 'tab'));
    expect(document.activeElement).toHaveTextContent('Budget');
  });

  it('offers Undo when a change arrives, putting the previous version back', async () => {
    const get = vi.spyOn(api, 'artifact').mockResolvedValue(full({ current_version: 3, version: 3 }));
    const restore = vi.spyOn(api, 'restoreArtifact').mockResolvedValue({ id: 'art_1', version: 5 });
    const r = ui(<ArtifactPanel id="art_1" liveVersion={3} onClose={() => {}} />);
    await onVersion(3, 3);
    expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull();
    get.mockResolvedValue(full({ current_version: 4, version: 4, summary: 'made it shorter' }));
    r.rerender(<PrimnoxFluentProvider><ArtifactPanel id="art_1" liveVersion={4} onClose={() => {}} /></PrimnoxFluentProvider>);
    expect(await screen.findByText(/Updated to version 4 · made it shorter/)).toBeInTheDocument();
    get.mockResolvedValue(full({ current_version: 5, version: 5, summary: 'restored version 3' }));
    fireEvent.click(screen.getByRole('button', { name: 'Undo' }));
    await waitFor(() => expect(restore).toHaveBeenCalledWith('art_1', 3));
    expect(await onVersion(5, 5)).toBeInTheDocument();
    // Undoing is not itself announced as a change to undo.
    expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull();
  });

  it('switches to another artifact in the chat from the header', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    const sw = vi.fn();
    const sib = [
      { id: 'art_1', title: 'Budget', kind: 'markdown' },
      { id: 'art_2', title: 'Sorter', kind: 'code', language: 'python' },
    ];
    ui(<ArtifactPanel id="art_1" siblings={sib} onSwitch={sw} onClose={() => {}} />);
    await onVersion(3, 3);
    expect(screen.getByRole('tab', { name: 'Budget' })).toHaveAttribute('aria-selected', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'Open or make a file' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Sorter' }));
    expect(sw).toHaveBeenCalledWith('art_2');
  });

  it('offers quick edits that ask the chat, for documents and for code', async () => {
    const get = vi.spyOn(api, 'artifact').mockResolvedValue(full());
    const ask = vi.fn();
    const r = ui(<ArtifactPanel id="art_1" onAsk={ask} onClose={() => {}} />);
    await onVersion(3, 3);
    fireEvent.click(screen.getByRole('button', { name: 'Ask Primnox' }));
    fireEvent.click(screen.getByRole('button', { name: 'Quick edits' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Make it shorter' }));
    expect(ask).toHaveBeenLastCalledWith('In the artifact "Budget": Make it shorter. Keep every point that matters.');
    r.unmount();
    get.mockResolvedValue(full({ kind: 'code', language: 'python', content: 'x = 1' }));
    ui(<ArtifactPanel id="art_1" onAsk={ask} onClose={() => {}} />);
    await onVersion(3, 3);
    fireEvent.click(screen.getByRole('button', { name: 'Ask Primnox' }));
    fireEvent.click(screen.getByRole('button', { name: 'Quick edits' }));
    expect(await screen.findByRole('menuitem', { name: 'Review code' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('menuitem', { name: 'Fix bugs' }));
    expect(ask).toHaveBeenLastCalledWith('In the artifact "Budget": Find and fix the bugs.');
  });

  it('has no quick edits when the chat cannot take a message', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await onVersion(3, 3);
    expect(screen.queryByRole('button', { name: 'Quick edits' })).toBeNull();
  });

  it('shows what changed since the version before', async () => {
    const get = vi.spyOn(api, 'artifact').mockImplementation(async (_id, v) =>
      v === 2 ? full({ version: 2, content: 'one\ntwo\nthree' }) : full({ version: 3, content: 'one\nTWO\nthree\nfour' }));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await onVersion(3, 3);
    fireEvent.click(screen.getByRole('button', { name: /Choose a version/ }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Show changes' }));
    const pre = await screen.findByLabelText('Changes in version 3 of Budget');
    expect(get).toHaveBeenCalledWith('art_1', 2);
    expect(screen.getByText(/Changes since version 2/)).toHaveTextContent('+2 −1');
    fireEvent.click(screen.getByRole('button', { name: 'Hide changes' }));
    await waitFor(() => expect(screen.queryByLabelText('Changes in version 3 of Budget')).toBeNull());
    expect(pre.querySelector('del')).toHaveTextContent('two');
    expect([...pre.querySelectorAll('ins')].map((e) => e.textContent)).toEqual(['TWO', 'four']);
  });

  it('has no Changes on a first version', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ version: 1, current_version: 1 }));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await screen.findByRole('heading', { name: 'Heading' });
    expect(screen.queryByRole('button', { name: /Choose a version/ })).toBeNull();
  });

  it('saves a document as a web page of what it shows', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    let saved = '';
    Object.assign(URL, {
      createObjectURL: vi.fn((b: Blob) => {
        const r = new FileReader();
        r.onload = () => (saved = String(r.result));
        r.readAsText(b);
        return 'blob:x';
      }),
      revokeObjectURL: vi.fn(),
    });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe('Budget.html');
    });
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    await screen.findByRole('heading', { name: 'Heading' });
    fireEvent.click(screen.getByRole('button', { name: 'Share' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: /Download as HTML/ }));
    expect(click).toHaveBeenCalled();
    await waitFor(() => expect(saved).toContain('<title>Budget</title>'));
    expect(saved).toMatch(/<h1[^>]*>Heading<\/h1>/);
    expect(saved).not.toMatch(/https?:\/\//);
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
    fireEvent.click(screen.getByRole('button', { name: 'Open Budget app in its chat' }));
    expect(onOpen).toHaveBeenCalledWith(expect.objectContaining({ id: 'a2', conversation_id: 'c2' }));
    fireEvent.change(search, { target: { value: 'zzz' } });
    expect(await screen.findByText('Nothing matches')).toBeInTheDocument();
  });

  it('opens an artifact beside the list and stays in the Library', async () => {
    vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: rows } as never);
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'markdown', title: 'Budget app', content: 'hello' }));
    const onOpen = await open();
    fireEvent.click(await screen.findByRole('button', { name: 'Open Budget app' }));
    expect(await screen.findByRole('button', { name: 'Close artifact' })).toBeInTheDocument();
    expect(onOpen).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Open Budget app' })).toBeInTheDocument();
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
