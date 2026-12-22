/* Changing part of a page by pointing at it, comparing versions, and sending a broken page back. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { countFromPage, withArtifactCsp, withErrorProbe } from '../../packages/ui/src/components/ArtifactFrame';
import { api } from '../src/lib/crs';
import { ArtifactPanel } from '../src/app/ArtifactPanel';
import { asHex } from '../src/app/artifact/ArtifactPoint';
import { fixMessage, worthFixing } from '../src/lib/autoFix';
import { canDo, editElement, numberElements, unnumbered } from '../src/lib/elementEdit';
import { applyEdits, editsIn } from '../src/lib/patchText';

const PAGE = `<!doctype html>
<html><head><title>a < b</title><style>p > b { color: red }</style></head>
<body class="x">
  <h1 id="top">Trips &amp; costs</h1>
  <p style="color: red; background: url(a;b.png)">One <b>two</b></p>
  <ul>
    <li>First</li>
    <li>Second</li>
  </ul>
  <img src="data:," alt="x > y">
  <script>document.write('<p>made</p>')</script>
</body></html>`;
const at = (html: string, text: string) => Number(/data-pnx-e="(\d+)"/.exec(html.slice(html.lastIndexOf('<', html.indexOf(text))))![1]);

describe('changing the source', () => {
  const n = numberElements(PAGE);
  it('numbers what is seen, leaves scripts and styles alone, and comes back as it was', () => {
    expect(unnumbered(n)).toBe(PAGE);
    expect(n).toContain("document.write('<p>made</p>')");
    expect(n).toContain('<title>a < b</title>');
    expect(n.match(/data-pnx-e/g)).toHaveLength(8); // body h1 p b ul li li img
    expect(numberElements(n)).toBe(n);
  });
  it('changes words and keeps the rest to the letter', () => {
    expect(unnumbered(editElement(n, at(n, 'Trips'), { text: 'A <b> & c' }))).toBe(PAGE.replace('Trips &amp; costs', 'A &lt;b&gt; &amp; c'));
    expect(canDo(n, at(n, 'Trips'))!.text).toBe('Trips & costs');
    expect(canDo(n, at(n, 'One'))!.text).toBeNull(); // it has a <b> in it
  });
  it('adds to a style without losing what was there', () => {
    const p = at(n, 'One');
    const once = editElement(n, p, { style: { color: '#00ff00', 'font-size': '20px' } });
    expect(once).toContain('style="background: url(a;b.png); color: #00ff00; font-size: 20px"');
    expect(editElement(once, p, { style: { color: null } })).toContain('style="background: url(a;b.png); font-size: 20px"');
    expect(editElement(n, at(n, 'Trips'), { style: { color: 'red"><script>' } })).toContain('style="color: redscript"');
    expect(editElement(n, 7, { style: { width: '50%' } })).toContain('alt="x > y" style="width: 50%">');
  });
  it('moves, copies and removes', () => {
    const [a, b] = [at(n, 'First'), at(n, 'Second')];
    expect(canDo(n, a)!.move).toEqual([false, true]);
    expect(canDo(n, b)!.move).toEqual([true, false]);
    expect(unnumbered(editElement(n, a, { move: 1 }))).toBe(PAGE.replace('<li>First</li>\n    <li>Second</li>', '<li>Second</li>\n    <li>First</li>'));
    expect(editElement(n, a, { move: -1 })).toBe(n);
    expect(unnumbered(editElement(n, a, { remove: true }))).toBe(PAGE.replace('\n    <li>First</li>', ''));
    const copied = editElement(n, at(n, 'Trips'), { copy: true });
    expect(unnumbered(copied)).toContain('<h1 id="top">Trips &amp; costs</h1>\n  <h1>Trips &amp; costs</h1>');
    expect(new Set(copied.match(/data-pnx-e="\d+"/g)).size).toBe(9);
  });
  it('never removes or moves what it cannot see the end of', () => {
    const loose = numberElements('<body><ul><li>One<li>Two</ul></body>');
    const one = at(loose, 'One');
    expect(canDo(loose, one)).toMatchObject({ remove: false, move: [false, false] });
    expect(editElement(loose, one, { remove: true })).toBe(loose);
    expect(editElement(loose, one, { style: { color: 'red' } })).toContain('<li data-pnx-e="2" style="color: red">One');
  });
  it('reads colours as the browser says them', () => {
    expect(asHex('rgb(1, 2, 255)')).toBe('#0102ff');
    expect(asHex('rgba(0, 0, 0, 0)')).toBe('#ffffff');
  });
});

it('says which line of the page broke, not which line of what is put in front of it', () => {
  const page = '<!doctype html>\n<html><head></head>\n<body>\n<script>nope()</script></body></html>';
  const doc = countFromPage(withErrorProbe(withArtifactCsp(page)), page);
  const ours = Number(/ours=(\d+)/.exec(doc)![1]);
  const line = doc.slice(0, doc.indexOf('nope()')).split('\n').length;
  expect(ours).toBeGreaterThan(10);
  expect(line - ours).toBe(4);
});

describe('small edits from the model', () => {
  it('reads a block of edits, and only that', () => {
    expect(editsIn('<edit>\n<old>\na\n</old>\n<new>b</new>\n</edit>')).toEqual([{ old: 'a', new: 'b' }]);
    expect(editsIn('<!doctype html><p><edit></p>')).toBeNull();
    expect(editsIn('<edit><old>a</old><new>b')).toEqual([]);
  });
  it('makes all of them or none, and never guesses between two places', () => {
    expect(applyEdits('one two three', [{ old: 'two', new: '2' }, { old: 'three', new: '$& 3' }])).toBe('one 2 $& 3');
    expect(applyEdits('one one', [{ old: 'one', new: '1' }])).toBeNull();
    expect(applyEdits('one two', [{ old: 'one', new: '1' }, { old: 'nine', new: '9' }])).toBeNull();
    expect(applyEdits('  <p class="a">\n    Hi\n  </p>\nend', [{ old: '<p class=“a”>\nHi\n</p>', new: '<p>Yo</p>' }])).toBe('<p>Yo</p>\nend');
  });
});

const v = (n: number) => ({ version: n, summary: n === 1 ? 'created' : 'edited', turn_id: 't', created_at: 1, bytes: 10 });
const full = (more = {}) => ({ id: 'a', conversation_id: 'c', title: 'Trip', kind: 'html', language: null, current_version: 2, version: 2, content: PAGE, summary: 'edited', turn_id: 't', created_at: 1, updated_at: 1, pinned_at: null, versions: [v(1), v(2)], ...more });
const ui = (el: JSX.Element) => render(<PrimnoxFluentProvider>{el}</PrimnoxFluentProvider>);
const tell = (frame: HTMLIFrameElement, data: object) => act(() => { window.dispatchEvent(new MessageEvent('message', { source: frame.contentWindow, data })); });

describe('in the panel', () => {
  beforeEach(() => {
    vi.spyOn(api, 'artifactData').mockResolvedValue({ data: {} } as never);
    vi.spyOn(api, 'artifact').mockImplementation(async (_id: string, n?: number) => full({ version: n ?? 2, content: n === 1 ? '<p>Old</p>' : PAGE }) as never);
  });
  afterEach(() => { vi.restoreAllMocks(); vi.useRealTimers(); });
  const open = async (props = {}) => {
    const r = ui(<ArtifactPanel id="a" onClose={() => {}} onAsk={() => {}} {...props} />);
    await waitFor(() => expect(r.container.querySelector('iframe')?.srcdoc).toContain('data-pnx-e'));
    await act(async () => { await new Promise((ok) => setTimeout(ok, 0)); }); // the frame is listened to a moment after it is there
    return r.container.querySelector('iframe') as HTMLIFrameElement;
  };
  const n = numberElements(PAGE);
  const picked = (text: string) => ({ pnxPicked: { tag: 'h1', text, outer: '<h1>', path: 'h1#top', e: at(n, text), up: true, look: { color: 'rgb(0, 0, 0)', background: 'rgba(0, 0, 0, 0)', size: 32, weight: 700, align: 'start' } } });

  it('changes the chosen words and size, undoes, and saves the page without its numbers', async () => {
    const save = vi.spyOn(api, 'saveArtifactContent').mockResolvedValue({ version: 3, unchanged: false });
    const frame = await open();
    fireEvent.click(screen.getByRole('button', { name: 'Point and change' }));
    tell(frame, picked('Trips'));
    expect(await screen.findByText('Heading: “Trips”')).toBeTruthy();
    const words = screen.getByLabelText('Its words');
    expect((words as HTMLInputElement).value).toBe('Trips & costs');
    fireEvent.change(words, { target: { value: 'Tri' } });
    fireEvent.change(words, { target: { value: 'Trip plan' } });
    fireEvent.click(screen.getByRole('button', { name: 'Larger' }));
    fireEvent.click(screen.getByRole('button', { name: 'Undo the last change' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save as new version' }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    // The size was undone; the typing was one step, so it is still there.
    expect(save.mock.calls[0]![1]).toBe(PAGE.replace('Trips &amp; costs', 'Trip plan'));
  });
  it('saves what was changed by hand before asking about the same part', async () => {
    const order: string[] = [];
    vi.spyOn(api, 'saveArtifactContent').mockImplementation(async () => { order.push('saved'); return { version: 3, unchanged: false }; });
    const ask = vi.fn(() => void order.push('asked'));
    const frame = await open({ onAsk: ask });
    fireEvent.click(screen.getByRole('button', { name: 'Point and change' }));
    tell(frame, picked('Trips'));
    fireEvent.click(await screen.findByRole('button', { name: 'Bold' }));
    fireEvent.change(screen.getByLabelText('What should change in the chosen part'), { target: { value: 'add a map' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send change' }));
    await waitFor(() => expect(order).toEqual(['saved', 'asked']));
    expect(ask.mock.calls[0]).toEqual([expect.stringContaining('change only this h1 element (it reads "Trips"): add a map')]);
  });
  it('says so when a script drew the part, and still takes words', async () => {
    const frame = await open();
    fireEvent.click(screen.getByRole('button', { name: 'Point and change' }));
    tell(frame, { pnxPicked: { tag: 'p', text: 'made', outer: '<p>made</p>', path: 'p', e: null } });
    expect(await screen.findByText(/own code draws this part/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Remove it' })).toBeNull();
    expect(screen.getByLabelText('What should change in the chosen part')).toBeTruthy();
  });
  it('compares two versions, and keeps the one chosen', async () => {
    const back = vi.spyOn(api, 'restoreArtifact').mockResolvedValue({ version: 3 } as never);
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Compare two versions' }));
    expect(await screen.findByTitle('Trip, version 1')).toBeTruthy();
    expect(screen.getByTitle('Trip, version 2')).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: 'Slide between' }));
    const line = screen.getByRole('slider', { name: 'How much of version 1 shows' });
    fireEvent.keyDown(line, { key: 'ArrowRight' });
    expect(line.getAttribute('aria-valuenow')).toBe('55');
    fireEvent.click(screen.getByRole('button', { name: 'Keep version 1' }));
    await waitFor(() => expect(back).toHaveBeenCalledWith('a', 1));
    await waitFor(() => expect(screen.queryByRole('slider')).toBeNull());
  });

  const breaks = (frame: HTMLIFrameElement, early = true) => tell(frame, { pnxArtifactError: 'x is not defined (line 3)', pnxEarly: early });
  it('sends a page that broke as it opened back, once, after a count', async () => {
    const ask = vi.fn();
    const frame = await open({ onAsk: ask, autoFix: true });
    vi.useFakeTimers();
    breaks(frame);
    expect(screen.getByText(/Primnox will fix it in 5 seconds/)).toBeTruthy();
    for (let i = 0; i < 6; i++) act(() => { vi.advanceTimersByTime(1000); });
    expect(ask).toHaveBeenCalledOnce();
    expect(ask.mock.calls[0]![0]).toBe(fixMessage('Trip', 2, ['x is not defined (line 3)']));
    breaks(frame);
    for (let i = 0; i < 8; i++) act(() => { vi.advanceTimersByTime(1000); });
    expect(ask).toHaveBeenCalledOnce();
  });
  it('can be told no, and leaves alone what broke under a hand or was not just made', async () => {
    const ask = vi.fn();
    const frame = await open({ onAsk: ask, autoFix: true });
    vi.useFakeTimers();
    breaks(frame, false);
    expect(screen.queryByText(/will fix it/)).toBeNull();
    tell(frame, { pnxArtifactError: 'another', pnxEarly: true });
    fireEvent.click(screen.getByRole('button', { name: 'Don’t fix' }));
    for (let i = 0; i < 8; i++) act(() => { vi.advanceTimersByTime(1000); });
    expect(ask).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Try fixing' })).toBeTruthy();
  });
  it('is only for the newest answer, finished, and never for a fix of its own', () => {
    const turn = (more = {}) => ({ status: 'completed', userText: 'make a page', artifacts: [{ id: 'a', version: 2 }], ...more });
    expect(worthFixing(turn(), 'a', 2)).toBe(true);
    expect(worthFixing(turn({ status: 'streaming' }), 'a', 2)).toBe(false);
    expect(worthFixing(turn(), 'a', 1)).toBe(false);
    expect(worthFixing(turn({ userText: fixMessage('My "best" page', 2, ['x']) }), 'a', 2)).toBe(false);
    expect(worthFixing(undefined, 'a', 2)).toBe(false);
  });
});

it('a Start that starts nothing is told plainly to the person, and with where to look to the model', () => {
  const said = 'Pressing "Start" starts nothing. The page keeps drawing, but nothing in it moves, by itself or when a key is pressed.';
  expect(fixMessage('Snake', 1, [said])).toMatch(/keeps drawing[^]*Look first at how time passes in its loop[^]*Please fix it\.$/);
  expect(fixMessage('Snake', 1, ['x is not defined'])).not.toContain('Look first');
  // It counts as a fix like any other, so it is never sent twice.
  expect(worthFixing({ status: 'completed', userText: fixMessage('Snake', 1, [said]), artifacts: [{ id: 'a', version: 2 }] }, 'a', 2)).toBe(false);
});
