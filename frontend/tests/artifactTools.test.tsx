/* What a person can do to an artifact without the model: tweak its look, edit it, show it. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ArtifactPanel } from '../src/app/ArtifactPanel';
import { api, type ArtifactFull } from '../src/lib/crs';
import { NO_TWEAKS, applyTweaks, needsReload, numberStyles, pageColours, savedTweaks, styleTexts, withoutTweaks } from '../src/lib/artifactTweaks';
import { readingTime, slidesOf, wordCount } from '../src/lib/docSlides';

vi.mock('../src/app/DiagramBlock', () => ({ DiagramBlock: ({ source }: { source: string }) => <div data-testid="diagram">{source}</div> }));

const PAGE = `<!doctype html><html><head><style>:root{--accent:#6B70C9;--radius:12px}
body{background:#fff;color:#222}.card{border-radius:8px;background:#6b70c9}.dot{border-radius:50%}.pill{border-radius:999px}a[href="#abc"]{color:rgb(107, 112, 201)}</style></head>
<body><p style="color:#f00">hi</p><script>const c = "#6b70c9"; el.innerHTML = '<p style="color:#f00">';</script></body></html>`;

describe('tweaks', () => {
  it('finds the colours that make the look, however they are written', () => {
    const c = pageColours(PAGE);
    expect(c[0]).toBe('#6b70c9');
    expect(c).toContain('#ff0000');
    expect(c).toContain('#222222');
  });

  it('changes styling everywhere it is written, and never a script', () => {
    const out = applyTweaks(PAGE, { ...NO_TWEAKS, colours: { '#6b70c9': '#00aa55', '#ff0000': '#0000ff' } });
    expect(out).toContain('--accent:#00aa55');
    expect(out).toContain('background:#00aa55');
    expect(out).toContain('a[href="#abc"]{color:#00aa55}');
    expect(out).toContain('<p style="color:#0000ff">hi</p>');
    expect(out).toContain(`<script>const c = "#6b70c9"; el.innerHTML = '<p style="color:#f00">';</script>`);
  });

  it('rounds or squares corners, and leaves circles and pills alone', () => {
    const out = applyTweaks(PAGE, { ...NO_TWEAKS, corners: 0 });
    expect(out).toContain('--radius:0px');
    expect(out).toContain('.card{border-radius:0px');
    expect(out).toContain('border-radius:50%');
    expect(out).toContain('border-radius:999px');
    expect(applyTweaks(PAGE, { ...NO_TWEAKS, corners: 1.8 })).toContain('--radius:21.6px');
  });

  it('keeps size and typeface in one block it can read back, replace and remove', () => {
    const once = applyTweaks(PAGE, { ...NO_TWEAKS, size: 1.2, font: 'serif' });
    expect(savedTweaks(once)).toMatchObject({ size: 1.2, font: 'serif' });
    const twice = applyTweaks(once, { ...NO_TWEAKS, size: 0.9 });
    expect(twice.match(/pnx-tweaks/g)).toHaveLength(1);
    expect(withoutTweaks(twice)).toBe(PAGE);
    expect(applyTweaks(PAGE, NO_TWEAKS)).toBe(PAGE);
  });

  it('knows which changes a running page can take', () => {
    expect(needsReload(PAGE, applyTweaks(PAGE, { ...NO_TWEAKS, colours: { '#6b70c9': '#00aa55' } }))).toBe(false);
    expect(needsReload(PAGE, applyTweaks(PAGE, { ...NO_TWEAKS, colours: { '#ff0000': '#00aa55' } }))).toBe(true);
    expect(numberStyles('<style>a{}</style><style media="print">b{}</style>')).toBe('<style data-pnx-s="0">a{}</style><style data-pnx-s="1" media="print">b{}</style>');
    expect(styleTexts('<style>a{}</style><style media="print">b{}</style>')).toEqual(['a{}', 'b{}']);
  });
});

describe('documents', () => {
  it('turns to a new slide at each rule, or else at each heading, and never in code', () => {
    expect(slidesOf('# One\n\na\n\n---\n\n# Two')).toEqual(['# One\n\na', '# Two']);
    expect(slidesOf('# T\n\nintro\n\n## A\n\n```\n# not one\n---\n```\n\n### sub\n\n## B')).toEqual(['# T\n\nintro', '## A\n\n```\n# not one\n---\n```\n\n### sub', '## B']);
    expect(slidesOf('Title\n---\nwords')).toHaveLength(1);
    expect(slidesOf('')).toEqual([]);
  });
  it('counts words, not marks or code', () => {
    expect(wordCount("# It's a **test**\n\n```\nlots of code\n```")).toBe(3);
    expect(readingTime(660)).toBe('3 min read');
    expect(readingTime(5)).toBe('1 min read');
  });
});

const full = (over: Partial<ArtifactFull> = {}): ArtifactFull => ({
  id: 'art_1', conversation_id: 'c1', title: 'Budget', kind: 'markdown', language: null, current_version: 1, version: 1,
  content: '# One\n\nfirst\n\n# Two\n\nsecond', summary: 'created', turn_id: 't1', created_at: 1, updated_at: 2,
  versions: [{ version: 1, summary: null, turn_id: null, created_at: 1, bytes: 5 }], ...over,
});
const ui = (el: React.ReactElement) => render(<PrimnoxFluentProvider>{el}</PrimnoxFluentProvider>);
afterEach(() => vi.restoreAllMocks());

describe('the panel', () => {
  it('asks for a change from its own box, and says when Primnox is working', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    const ask = vi.fn();
    const r = ui(<ArtifactPanel id="art_1" onClose={() => {}} onAsk={ask} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Ask Primnox' }));
    const box = screen.getByLabelText('Ask for a change to this artifact');
    expect(screen.getByRole('button', { name: 'Send this change' })).toBeDisabled();
    fireEvent.change(box, { target: { value: ' add a total ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send this change' }));
    expect(ask).toHaveBeenCalledWith('In the artifact "Budget": add a total');
    expect(box).not.toBeInTheDocument();
    r.rerender(<PrimnoxFluentProvider><ArtifactPanel id="art_1" onClose={() => {}} onAsk={ask} working /></PrimnoxFluentProvider>);
    expect(screen.getByText('Primnox is working on it…')).toBeInTheDocument();
  });

  it('tweaks a page and saves it as a version', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'html', content: PAGE }));
    const save = vi.spyOn(api, 'saveArtifactContent').mockResolvedValue({ version: 2, unchanged: false });
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Tweaks' }));
    expect(screen.getByRole('button', { name: 'Save as new version' })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/^Colour 1/), { target: { value: '#00aa55' } });
    fireEvent.click(screen.getByRole('tab', { name: 'Square' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save as new version' }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(save.mock.calls[0][1]).toContain('--accent:#00aa55;--radius:0px');
    expect(save.mock.calls[0][1]).not.toContain('data-pnx-s');
  });

  it('lets code be edited by hand, with Tab indenting', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'code', language: 'python', content: 'x = 1' }));
    const save = vi.spyOn(api, 'saveArtifactContent').mockResolvedValue({ version: 2, unchanged: false });
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit code' }));
    const box = screen.getByLabelText('Edit Budget') as HTMLTextAreaElement;
    box.setSelectionRange(0, 0);
    fireEvent.keyDown(box, { key: 'Tab' });
    expect(box.value).toBe('  x = 1');
    fireEvent.keyDown(box, { key: 's', ctrlKey: true });
    await waitFor(() => expect(save).toHaveBeenCalledWith('art_1', '  x = 1'));
  });

  it('presents a document, turned by the arrows and closed by Escape', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full());
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Present' }));
    const show = await screen.findByRole('dialog', { name: 'Presenting Budget' });
    expect(screen.getByText('1 of 2')).toBeInTheDocument();
    fireEvent.keyDown(show, { key: 'ArrowRight' });
    expect(screen.getByText('2 of 2')).toBeInTheDocument();
    fireEvent.keyDown(show, { key: 'ArrowRight' });
    expect(screen.getByText('2 of 2')).toBeInTheDocument();
    fireEvent.keyDown(show, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Presenting Budget' })).toBeNull();
  });

  it('zooms a picture and goes back to fitting it', async () => {
    vi.spyOn(api, 'artifact').mockResolvedValue(full({ kind: 'svg', content: '<svg xmlns="http://www.w3.org/2000/svg"/>' }));
    ui(<ArtifactPanel id="art_1" onClose={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Zoom in' }));
    fireEvent.click(await screen.findByRole('button', { name: /^Zoom 125%/ }));
    expect(await screen.findByRole('button', { name: /^Zoom 100%/ })).toBeInTheDocument();
  });
});
