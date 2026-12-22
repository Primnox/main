/* What shows under a reply that made something: the thing, and not how it was made (2026-12-22). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CanvasBlock } from '../src/app/CanvasBlock';
import { api } from '../src/lib/crs';
import { madeByScript, madeFiles } from '../src/lib/autoOpenFiles';
import { plainTitle, titleOf } from '../src/web/artifacts';

afterEach(() => vi.restoreAllMocks());
const f = (name: string, id = name) => ({ id, name });

describe('the files under a reply', () => {
  it('leaves out what a tool handed the model, and keeps what the person ran', () => {
    expect(madeFiles([f('read_skill-output.txt'), f('artifact_read-output.txt'), f('report.docx'), f('python-output.txt')]).map((a) => a.name)).toEqual(['report.docx', 'python-output.txt']);
    expect(madeFiles([{ ...f('notes.pdf'), sent: true }])).toEqual([]);
  });
  it('shows a deck that was built again once, as it is now', () => {
    expect(madeFiles([f('deck.pptx', 'old'), f('chart.png'), f('deck.pptx', 'new')]).map((a) => a.id)).toEqual(['chart.png', 'new']);
  });
  it('knows a script by what it made, and a script that made nothing as the answer', () => {
    const run = { name: 'run_workspace_script', status: 'success' };
    expect(madeByScript({ toolCalls: [run], assets: [f('deck.pptx')] })).toBe('deck.pptx');
    expect(madeByScript({ toolCalls: [run], assets: [f('node-output.txt')] })).toBeUndefined();
    expect(madeByScript({ toolCalls: [{ ...run, status: 'error' }], assets: [f('deck.pptx')] })).toBeUndefined();
    expect(madeByScript({ toolCalls: [], assets: [f('deck.pptx')] })).toBeUndefined();
  });
});

describe('the script behind a file', () => {
  const ws = { id: 'w', title: 'Pitch', kind: 'node', current_version: 1, version: 1, files: { 'deck.js': 'buildDeck()' }, versions: [] };
  it('waits behind one line, opens, and goes back', async () => {
    const load = vi.spyOn(api, 'workspace').mockResolvedValue(ws as never);
    render(<PrimnoxFluentProvider><CanvasBlock id="w" title="Pitch" version={1} pinned behind="deck.pptx" /></PrimnoxFluentProvider>);
    expect(load).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'How deck.pptx was made' }));
    expect(await screen.findByText('buildDeck()')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Hide' }));
    expect(screen.queryByText('buildDeck()')).toBeNull();
  });
  it('is shown at once when it is all there is', async () => {
    vi.spyOn(api, 'workspace').mockResolvedValue(ws as never);
    render(<PrimnoxFluentProvider><CanvasBlock id="w" title="Pitch" version={1} pinned /></PrimnoxFluentProvider>);
    expect(await screen.findByText('buildDeck()')).toBeInTheDocument();
  });
});

it('a title written as HTML is read as words', () => {
  expect(plainTitle('Kettle &amp; Leaf &#8212; tea &lt;3')).toBe('Kettle & Leaf \u2014 tea <3');
  expect(plainTitle('R&D; AT&T &unknown;')).toBe('R&D; AT&T &unknown;');
  expect(titleOf('<title>Salt &amp; Pepper</title>')).toBe('Salt & Pepper');
});
