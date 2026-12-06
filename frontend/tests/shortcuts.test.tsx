/* The keyboard shortcuts list (tracker 6.4). */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { existsSync } from 'node:fs';
import { execSync } from 'node:child_process';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { SHORTCUTS, filterShortcuts, isMac, keysFor, opensShortcuts } from '../src/app/shortcuts';
import { ShortcutsDialog } from '../src/app/ShortcutsDialog';

const ev = (key: string, mods: object = {}, target: EventTarget | null = document.body) =>
  ({ key, ctrlKey: false, metaKey: false, altKey: false, target, ...mods });

describe('opening the list', () => {
  it('Ctrl+/ or ⌘/ from anywhere, even while typing', () => {
    const box = document.createElement('textarea');
    expect(opensShortcuts(ev('/', { ctrlKey: true }, box))).toBe(true);
    expect(opensShortcuts(ev('/', { metaKey: true }))).toBe(true);
  });
  it('? only when not typing, and not in the terminal', () => {
    expect(opensShortcuts(ev('?'))).toBe(true);
    for (const tag of ['textarea', 'input', 'select']) expect(opensShortcuts(ev('?', {}, document.createElement(tag)))).toBe(false);
    const term = document.createElement('div');
    term.className = 'xterm';
    const inner = document.createElement('span');
    term.appendChild(inner);
    expect(opensShortcuts(ev('?', {}, inner))).toBe(false);
    const editable = document.createElement('div');
    editable.contentEditable = 'true';
    Object.defineProperty(editable, 'isContentEditable', { value: true });
    expect(opensShortcuts(ev('?', {}, editable))).toBe(false);
  });
  it('a plain / (the commands menu) and Alt combos do not open it', () => {
    expect(opensShortcuts(ev('/'))).toBe(false);
    expect(opensShortcuts(ev('/', { ctrlKey: true, altKey: true }))).toBe(false);
    expect(opensShortcuts(ev('?', { ctrlKey: true }))).toBe(false);
  });
});

describe('what it lists', () => {
  it('every shortcut names a file that exists (where it is handled)', () => {
    const root = `${__dirname}/../src`;
    const files = execSync(`find ${root} -name '*.ts' -o -name '*.tsx'`).toString().split('\n');
    const pkg = execSync(`find ${__dirname}/../../packages/ui/src -name '*.tsx'`).toString().split('\n');
    for (const g of SHORTCUTS)
      for (const s of g.items)
        for (const name of s.where.split(', ')) {
          const hit = [...files, ...pkg].find((f) => f.endsWith(`/${name}`));
          expect(hit, `${s.what}: ${name}`).toBeTruthy();
          expect(existsSync(hit!)).toBe(true);
        }
  });
  it('a Mac shows ⌘ ⌥ ⇧', () => {
    expect(keysFor(['Ctrl', 'Shift', 'O'], true)).toEqual(['⌘', '⇧', 'O']);
    expect(keysFor(['Alt', '↑'], true)).toEqual(['⌥', '↑']);
    expect(keysFor(['Ctrl', 'K'], false)).toEqual(['Ctrl', 'K']);
    expect(isMac('MacIntel')).toBe(true);
    expect(isMac('Win32')).toBe(false);
  });
  it('filters by words or keys, and empties out honestly', () => {
    expect(filterShortcuts('terminal').flatMap((g) => g.items.map((i) => i.what))).toEqual(['Show or hide the terminal']);
    expect(filterShortcuts('ctrl+p').flatMap((g) => g.items.map((i) => i.what))).toEqual(['Find a file']);
    expect(filterShortcuts('  ')).toBe(SHORTCUTS);
    expect(filterShortcuts('zzz')).toEqual([]);
  });
});

describe('the dialog', () => {
  it('shows keycaps, filters, says when nothing matches, and closes', () => {
    const onClose = vi.fn();
    render(<PrimnoxFluentProvider><ShortcutsDialog open onClose={onClose} /></PrimnoxFluentProvider>);
    expect(screen.getByText('Keyboard shortcuts')).toBeTruthy();
    expect(screen.getByText('Search everything')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Find a shortcut'), { target: { value: 'commit' } });
    expect(screen.queryByText('Search everything')).toBeNull();
    expect(screen.getByText('Commit, in the commit message box')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Find a shortcut'), { target: { value: 'qqq' } });
    expect(screen.getByText('No shortcut matches “qqq”.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(onClose).toHaveBeenCalled();
  });
  it('renders nothing when closed', () => {
    const r = render(<PrimnoxFluentProvider><ShortcutsDialog open={false} onClose={() => undefined} /></PrimnoxFluentProvider>);
    expect(r.queryByText('Keyboard shortcuts')).toBeNull();
  });
});
