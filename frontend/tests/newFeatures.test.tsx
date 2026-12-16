import { describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { cellNumber, csvCell, sortedOrder } from '../src/app/ReplyTable';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { commandProblem, parseCommands, tidyName, withCommand } from '../src/app/myCommands';
import { BUILT_IN_NAMES, commandsWith, matching } from '../src/app/CommandPalette';
import { ChatMap, readingIndex } from '../src/app/ChatMap';
import { chatAsPage } from '../src/app/printChat';
import { UndoBar, offerUndo } from '../src/app/undo';
import { scrollsSideways } from '../src/lib/useSwipeDrawer';
import { leanFor } from '../src/app/useLivelyDrop';

const show = (ui: React.ReactElement) => render(<FluentProvider theme={webDarkTheme}>{ui}</FluentProvider>);

describe('tables in replies', () => {
  it('reads the number a cell shows, and leaves words alone', () => {
    expect(cellNumber('$1,200.50')).toBe(1200.5);
    expect(cellNumber('−45%')).toBe(-45);
    expect(cellNumber('-$30')).toBe(-30);
    expect(cellNumber('12 kg')).toBe(12);
    expect(cellNumber('Item 10')).toBeNull();
    expect(cellNumber('2026-12-16')).toBeNull();
  });
  it('sorts numbers by value, words naturally, and keeps blanks last both ways', () => {
    expect(sortedOrder(['10', '9', '', '100'], 'ascending')).toEqual([1, 0, 3, 2]);
    expect(sortedOrder(['10', '9', '', '100'], 'descending')).toEqual([3, 0, 1, 2]);
    expect(sortedOrder(['Item 10', 'Item 2'], 'ascending')).toEqual([1, 0]);
  });
  it('never lets a reply put a formula in a spreadsheet', () => {
    expect(csvCell('=HYPERLINK("http://x","y")')).toBe('"\'=HYPERLINK(""http://x"",""y"")"');
    expect(csvCell('+cmd|calc')).toBe("'+cmd|calc");
    expect(csvCell('-30')).toBe('-30');
    expect(csvCell('a, b')).toBe('"a, b"');
  });
  it('sorts on a heading: up, down, then back to the reply’s order', () => {
    show(<MarkdownMessage text={'| Name | Cost |\n|-|-:|\n| B | 20 |\n| A | 100 |\n| C | 3 |'} turnId="t" />);
    const names = () => screen.getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0].textContent);
    const cost = () => within(screen.getByRole('columnheader', { name: 'Cost' })).getByRole('button');
    fireEvent.click(cost());
    expect(names()).toEqual(['C', 'B', 'A']);
    expect(screen.getByRole('columnheader', { name: 'Cost' })).toHaveAttribute('aria-sort', 'ascending');
    fireEvent.click(cost());
    expect(names()).toEqual(['A', 'B', 'C']);
    fireEvent.click(cost());
    expect(names()).toEqual(['B', 'A', 'C']);
  });
});

describe('your own commands', () => {
  it('turns a name into something typed after "/"', () => {
    expect(tidyName('/My Standup!')).toBe('my-standup');
    expect(tidyName('नमस्ते')).toBe('नमस्ते');
  });
  it('says why one can’t be kept', () => {
    const list = [{ name: 'standup', text: 'x' }];
    expect(commandProblem(list, { name: '!!', text: 'x' }, [])).toMatch(/name/);
    expect(commandProblem(list, { name: 'a', text: '  ' }, [])).toMatch(/message box/);
    expect(commandProblem(list, { name: 'Explain', text: 'x' }, BUILT_IN_NAMES)).toMatch(/already has/);
    expect(commandProblem(list, { name: 'standup', text: 'x' }, [])).toMatch(/already have/);
    expect(commandProblem(list, { name: 'standup', text: 'y' }, [], 'standup')).toBeNull();
  });
  it('keeps the space a command ends with, so the next word doesn’t join it', () => {
    expect(withCommand([], { name: 'Reply', text: 'Reply politely:  \n' })[0].text).toBe('Reply politely:');
    expect(withCommand([], { name: 'Reply', text: 'Reply politely: ' })[0].text).toBe('Reply politely: ');
  });
  it('ignores a list it can’t read', () => {
    expect(parseCommands('nope')).toEqual([]);
    expect(parseCommands('{"a":1}')).toEqual([]);
    expect(parseCommands('[{"name":"a"},{"name":"b","text":"t"}]')).toEqual([{ name: 'b', text: 't' }]);
  });
  it('lists them with ours, and a way to make one', () => {
    const all = commandsWith([{ name: 'standup', text: 'Write my standup: ' }]);
    expect(matching(all, 'stand')[0].template).toBe('Write my standup: ');
    expect(all[all.length - 1].label).toBe('New command');
  });
});

describe('the map beside a long chat', () => {
  it('lights the question being read', () => {
    expect(readingIndex([-900, -100, 250, 900], 800)).toBe(2);
    expect(readingIndex([20, 700], 800)).toBe(0);
  });
  it('stays away from a short chat', () => {
    const ref = { current: document.createElement('div') };
    const items = ['a', 'b', 'c', 'd'].map((id) => ({ id, text: `question ${id}` }));
    const { rerender } = show(<ChatMap scroller={ref} items={items.slice(0, 3)} />);
    expect(screen.queryByRole('navigation')).toBeNull();
    rerender(<FluentProvider theme={webDarkTheme}><ChatMap scroller={ref} items={items} /></FluentProvider>);
    expect(within(screen.getByRole('navigation', { name: 'Your messages in this chat' })).getAllByRole('button')).toHaveLength(4);
  });
});

it('prints the words, without buttons and with what was typed escaped', () => {
  const box = document.createElement('div');
  box.innerHTML = '<div data-turn="t1"><div data-reply=""><p>Hello</p><table><tr><th><button>Cost</button></th></tr></table><button>Copy</button></div></div>';
  const page = chatAsPage('A <b>chat</b>', [{ id: 't1', userText: '<img src=x onerror=alert(1)>' }], box);
  expect(page).toContain('&lt;img src=x');
  expect(page).not.toContain('<img src=x');
  expect(page).toContain('<p>Hello</p>');
  expect(page).toContain('<th>Cost</th>');
  expect(page).not.toContain('>Copy<');
});

it('takes back what was done, and says so when it can’t', async () => {
  show(<UndoBar />);
  const undo = vi.fn().mockResolvedValue(undefined);
  act(() => offerUndo('Chat archived.', undo));
  fireEvent.click(await screen.findByRole('button', { name: 'Undo' }));
  await waitFor(() => expect(screen.queryByText('Chat archived.')).toBeNull());
  expect(undo).toHaveBeenCalledOnce();
  act(() => offerUndo('Chat archived.', () => Promise.reject(new Error('The service is not answering.'))));
  fireEvent.click(await screen.findByRole('button', { name: 'Undo' }));
  expect(await screen.findByText(/not answering/)).toBeInTheDocument();
});

it('leaves a sideways swipe to what scrolls sideways', () => {
  const wide = document.createElement('div');
  wide.style.overflowX = 'auto';
  Object.defineProperties(wide, { scrollWidth: { value: 900 }, clientWidth: { value: 300 } });
  const inside = wide.appendChild(document.createElement('p'));
  document.body.append(wide);
  expect(scrollsSideways(inside, null)).toBe(true);
  expect(scrollsSideways(document.body.appendChild(document.createElement('p')), null)).toBe(false);
});

it('leans the drop a little, never far', () => {
  expect(leanFor(0, 0)).toEqual({ x: 0, y: 0 });
  const far = leanFor(4000, 0);
  expect(far.x).toBeGreaterThan(5);
  expect(far.x).toBeLessThanOrEqual(9);
});
