/* The file viewers: a deck drawn as slides, a workbook as a sheet, a document on its page. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { FilePreviewDialog } from '../src/app/FilePreviewDialog';
import { steps } from '../src/app/viewer/ChartView';
import { gridOf, letter, sumOf } from '../src/app/viewer/SheetViewer';
import { unitOf } from '../src/app/viewer/ChartView';
import { cut } from '../src/app/viewer/shapes';
import { rangesOf } from '../src/app/viewer/FindBox';

afterEach(() => vi.restoreAllMocks());
const open = (preview: object, name = 'a.pptx', extra = {}) => {
  vi.spyOn(api, 'preview').mockResolvedValue(preview as never);
  vi.spyOn(api, 'assetVersions').mockResolvedValue({ versions: [] } as never);
  const onClose = vi.fn();
  render(<PrimnoxFluentProvider><FilePreviewDialog target={{ id: 'f', name }} onClose={onClose} {...extra} /></PrimnoxFluentProvider>);
  return onClose;
};
const box = { x: 0.1, y: 0.1, w: 0.5, h: 0.2 };
const words = (t: string, more = {}) => ({ type: 'text', box, text: t, paras: [{ runs: [{ t, size: 40, color: '#123456' }] }], ...more });
const chart = { kind: 'column', cats: ['Jan', 'Feb'], series: [{ name: 'Sales', values: [3, 5], color: '#ff0000' }], title: 'Sales', stacked: false };
const deck = { kind: 'slides', aspect: 1.7778, width_pt: 960, slides: [
  { index: 1, title: 'First', notes: 'Say hello.', bg: '#111111', ink: '#ffffff', shapes: [words('First', { title: true }), { type: 'image', ref: 0, box, alt: 'A temple' }] },
  { index: 2, title: 'Second', notes: '', bg: '#ffffff', shapes: [words('Second', { title: true }), { type: 'chart', box, chart }, { type: 'table', box, cols: [0.5, 0.5], rows: [{ h: 0.1, cells: [{ text: 'A', paras: [{ runs: [{ t: 'A' }] }] }, { text: 'B', paras: [{ runs: [{ t: 'B' }] }] }] }] }] },
] };

describe('slides', () => {
  it('draws the first picture too, its notes, and turns with the arrows', async () => {
    const onClose = open(deck);
    expect(await screen.findByRole('heading', { name: 'First' })).toBeTruthy();
    // Picture 0 was skipped for being "false".
    expect(screen.getByAltText('A temple').getAttribute('src')).toMatch(/\/assets\/f\/slide-image\/0$/);
    fireEvent.click(screen.getByRole('button', { name: 'Notes' }));
    expect(screen.getByRole('note').textContent).toBe('Say hello.');
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'ArrowRight' });
    expect(await screen.findByRole('heading', { name: 'Second' })).toBeTruthy();
    expect(screen.getByText('2 of 2')).toBeTruthy();
    expect(screen.getAllByRole('img', { name: /Sales: Jan 3, Feb 5/ }).length).toBeGreaterThan(0);
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
    expect(onClose).toHaveBeenCalled();
  });
  it('presents, and Esc ends that before it closes the file', async () => {
    const onClose = open(deck);
    fireEvent.click(await screen.findByRole('button', { name: 'Present' }));
    const show = await screen.findByRole('dialog', { name: /^Presenting/ });
    fireEvent.keyDown(show, { key: 'ArrowRight' });
    expect(within(show).getByText('2 of 2')).toBeTruthy();
    fireEvent.keyDown(show, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog', { name: /^Presenting/ })).toBeNull());
    expect(onClose).not.toHaveBeenCalled();
  });
});

describe('sheets', () => {
  const grid = { rows: [[{ t: 'Item', b: 1 }, { t: 'Cost', b: 1 }], [{ t: 'Boat' }, { t: '₹100', n: 1, f: '=50*2' }], [{ t: 'Bike' }, { t: '-₹5', n: 1, c: '#C00000' }]], widths: [90, 80], freeze: [1, 0], lines: true, charts: [chart], cut: false, total: [3, 2] };
  it('shows formats, the formula behind a cell, charts, and finds words', async () => {
    open({ kind: 'sheets', sheets: [{ name: 'Costs', header: [], rows: [], total_rows: 2, truncated: false, grid }] }, 'a.xlsx');
    fireEvent.click(await screen.findByText('₹100'));
    expect(screen.getByText('B2')).toBeTruthy();
    expect(screen.getByText('=50*2')).toBeTruthy();
    // Shift and a click reach further; what is chosen is added up in its own money.
    fireEvent.click(document.querySelector('[data-at="1-1"]')!);
    fireEvent.click(screen.getByText('-₹5'), { shiftKey: true });
    expect(screen.getByText('B2:B3')).toBeTruthy();
    expect(screen.getByText('Sum ₹95')).toBeTruthy();
    expect(screen.getByRole('img', { name: /^Sales/ })).toBeTruthy();
    fireEvent.change(screen.getByRole('searchbox', { name: 'Find in this sheet' }), { target: { value: 'b' } });
    expect(await screen.findByText('1 of 2')).toBeTruthy();
  });
  it('makes a sheet of plain rows: header, numbers on the right', () => {
    const g = gridOf({ name: 'x', header: ['Name', 'Age'], rows: [['Asha', '31'], ['Ravi', '']], total_rows: 2, truncated: false });
    expect(g.freeze).toEqual([1, 0]);
    expect(g.rows[1]![1]).toMatchObject({ t: '31', a: 'right' });
    expect(g.rows[1]![0]).toEqual({ t: 'Asha' });
    expect([1, 26, 27, 52, 703].map(letter)).toEqual(['A', 'Z', 'AA', 'AZ', 'AAA']);
  });
  it('picks round steps for an axis', () => {
    expect(steps(0, 2800)).toEqual([0, 1000, 2000, 3000]);
    expect(steps(0, 1)).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1]);
    expect(steps(-3, 4)[0]).toBeLessThanOrEqual(-3);
    expect(steps(5, 5).length).toBeGreaterThan(0);
  });
});

it('a document keeps its tables and links in place, and a link of another kind is only text', async () => {
  open({ kind: 'document', blocks: [
    { type: 'heading', level: 0, text: 'Guide' },
    { type: 'table', text: '', rows: [['What', 'Cost'], ['Boat', '100']], head: true },
    { type: 'number', n: 2, text: 'Then walk', runs: [{ t: 'Then ' }, { t: 'walk', b: 1 }] },
    { type: 'paragraph', text: 'See site', runs: [{ t: 'See ' }, { t: 'site', href: 'https://example.com' }] },
  ] }, 'a.docx');
  const page = await screen.findByRole('article');
  expect(within(page).getByRole('heading', { name: 'Guide' })).toBeTruthy();
  expect(within(page).getByRole('columnheader', { name: 'Cost' })).toBeTruthy();
  expect(page.textContent).toMatch(/Guide.*Boat.*2\..*Then walk.*See site/);
  expect(within(page).getByRole('link', { name: 'site' }).getAttribute('rel')).toContain('noopener');
});

it('a page opens as a page, sealed, with its code beside it', async () => {
  open({ kind: 'web', text: '<h1>Hi</h1>', truncated: false }, 'a.html');
  const frame = (await screen.findByTitle('a.html')) as HTMLIFrameElement;
  expect(frame.getAttribute('sandbox')).not.toContain('allow-same-origin');
  fireEvent.click(screen.getByRole('tab', { name: 'Code' }));
  expect(await screen.findByText('<h1>Hi</h1>')).toBeTruthy();
});

describe('the small parts', () => {
  it('adds up what is in the cells, not what is shown', () => {
    expect(sumOf([{ t: '33%', n: 1, v: 0.333 }, { t: '33%', n: 1, v: 0.333 }])).toMatchObject({ sum: '66.6%', count: 2 });
    expect(sumOf([{ t: '1,200', n: 1 }, { t: '-50', n: 1 }, { t: 'x' }])).toEqual({ sum: '1,150', average: '575', count: 3 });
    expect(sumOf([{ t: 'a' }, { t: '4', n: 1, v: 4 }])).toBeNull();
  });
  it('draws only the rows in view, and can still find the last one', async () => {
    const rows = Array.from({ length: 1500 }, (_, i) => [{ t: `Row ${i}` }]);
    open({ kind: 'sheets', sheets: [{ name: 'Long', header: [], rows: [], total_rows: 1500, truncated: false, grid: { rows, widths: [90], freeze: [0, 0], lines: true, charts: [], cut: false, total: [1500, 1] } }] }, 'a.xlsx');
    expect((await screen.findAllByText('Row 0')).length).toBeGreaterThan(0);
    expect(screen.queryByText('Row 1400')).toBeNull();
    fireEvent.change(screen.getByRole('searchbox', { name: 'Find in this sheet' }), { target: { value: 'row 1499' } });
    expect(await screen.findByText('1 of 1')).toBeTruthy();
  });
  it('finds words split between styles, and never across two paragraphs', () => {
    const el = document.createElement('div');
    el.innerHTML = '<p>The <b>riv</b>er</p><p>side</p>';
    expect(rangesOf(el, 'RIVER').map(String)).toEqual(['river']);
    expect(rangesOf(el, 'riverside')).toEqual([]);
  });
  it('knows money, percent and the shapes it can cut', () => {
    expect(unitOf('"₹"#,##0').before).toBe('₹');
    expect(unitOf('0%')).toMatchObject({ after: '%', times: 100 });
    for (const n of ['triangle', 'chevron', 'rightArrow', 'upArrow', 'star5', 'plus', 'wedgeRectCallout']) expect(cut(n, 100, 50)).toMatch(/^M[^N]*Z$/);
    expect(cut('cloud', 100, 50)).toBeNull();
  });
  it('gives a line over bars its own scale, in its own unit', async () => {
    const two = { ...chart, fmt: '"₹"#,##0', series: [chart.series[0], { name: 'Margin', values: [0.1, 0.2], color: '#00f', line: true, own: true, fmt: '0%' }] };
    open({ ...deck, slides: [{ ...deck.slides[0], shapes: [{ type: 'chart', box, chart: two }] }] });
    expect((await screen.findAllByText('20%')).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/^₹\d/).length).toBeGreaterThan(0);
  });
  it('closes with Esc even when what had focus is gone', async () => {
    const onClose = open(deck);
    await screen.findByRole('heading', { name: 'First' });
    (document.activeElement as HTMLElement).blur();
    fireEvent.keyDown(document.body, { key: 'Escape' });
    expect(onClose).toHaveBeenCalled();
  });
  it('says in words why a file will not open', async () => {
    open({ kind: 'unreadable', error: 'BadZipFile: File is not a zip file', reason: 'It is password-protected.' }, 'a.docx');
    expect(await screen.findByText('This file won’t open here. It is password-protected.')).toBeTruthy();
    expect(screen.queryByText(/BadZipFile/)).toBeNull();
  });
});
