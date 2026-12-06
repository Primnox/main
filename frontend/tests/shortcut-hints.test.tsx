import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { FluentRail } from '@primnox/ui';
import { keyHint } from '../src/app/shortcuts';

/* Tracker 6.3: shortcuts shown where their actions are, written for the
   platform; the shortcuts list reachable from the account menu. */

describe('keyHint', () => {
  it('Windows and Linux join with +', () => {
    expect(keyHint(['Ctrl', 'P'], false)).toBe('Ctrl+P');
    expect(keyHint(['Ctrl', 'Shift', 'O'], false)).toBe('Ctrl+Shift+O');
  });
  it('a Mac writes the symbols run together', () => {
    expect(keyHint(['Ctrl', 'K'], true)).toBe('⌘K');
    expect(keyHint(['Alt', 'Shift', '↑'], true)).toBe('⌥⇧↑');
  });
  it('a single key is just the key', () => {
    expect(keyHint(['Esc'], false)).toBe('Esc');
    expect(keyHint(['?'], true)).toBe('?');
  });
});

describe('no tooltip hard-codes Ctrl', () => {
  it('every tooltip or label naming a shortcut goes through keyHint, so a Mac reads ⌘', () => {
    const root = resolve(__dirname, '../src');
    const files: string[] = [];
    const walk = (d: string) =>
      readdirSync(d).forEach((n) => {
        const p = join(d, n);
        if (statSync(p).isDirectory()) walk(p);
        else if (p.endsWith('.tsx')) files.push(p);
      });
    walk(root);
    const offenders = files.flatMap((f) =>
      readFileSync(f, 'utf8')
        .split('\n')
        .map((l, i) => ({ l, at: `${f.slice(root.length)}:${i + 1}` }))
        .filter(({ l }) => /(content|title|aria-label|placeholder)=["'{][^>]*\bCtrl\+/.test(l))
        .map(({ at }) => at),
    );
    expect(offenders).toEqual([]);
  });
});

describe('the account menu', () => {
  const rail = (onShortcuts?: () => void) =>
    render(
      <FluentProvider theme={webLightTheme}>
        <FluentRail activeView="chats" onNavigate={() => {}} onNewChat={() => {}} connected onSettings={() => {}} accountName="Tess" onShortcuts={onShortcuts} />
      </FluentProvider>,
    );
  it('has Keyboard shortcuts, with its keys, and opens the list', async () => {
    const open = vi.fn();
    rail(open);
    fireEvent.click(screen.getByRole('button', { name: /Tess/ }));
    const item = await screen.findByRole('menuitem', { name: /Keyboard shortcuts/ });
    expect(item.textContent).toMatch(/Ctrl\+\/|⌘\//);
    fireEvent.click(item);
    expect(open).toHaveBeenCalledOnce();
  });
  it('without a handler the item is not offered', async () => {
    rail();
    fireEvent.click(screen.getByRole('button', { name: /Tess/ }));
    await screen.findByRole('menuitem', { name: /Settings/ });
    expect(screen.queryByRole('menuitem', { name: /Keyboard shortcuts/ })).toBeNull();
  });
});
