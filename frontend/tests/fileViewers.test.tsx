/* The file viewers: a deck drawn as slides, a workbook as a sheet, a document on its page. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { FilePreviewDialog } from '../src/app/FilePreviewDialog';
import { steps } from '../src/app/viewer/ChartView';
import { gridOf, letter } from '../src/app/viewer/SheetViewer';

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
    expect(screen.getByRole('img', { name: /^Sales/ })).toBeTruthy();
    fireEvent.change(screen.getByRole('searchbox', { name: 'Find in this sheet' }), { target: { value: 'b' } });
    expect(await screen.findByText('2 found')).toBeTruthy();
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
