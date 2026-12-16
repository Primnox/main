/* A CSV open for editing, written back the way it was: the same separator, line ends and mark. */
import type { Sheet } from '../../app/viewer/SheetViewer';
import { csvRows } from './sheet';
import { Unreadable } from './zip';

const MAX_CHARS = 4_000_000;
const ROWS = 2000;
const COLS = 60;

export class Csv {
  constructor(public rows: string[][], readonly by: string, readonly nl: string, readonly bom: boolean) {}

  sheet(name: string): Sheet {
    const cols = Math.min(COLS, Math.max(16, this.rows.reduce((n, r) => Math.max(n, r.length), 0) + 2));
    const room = Math.min(ROWS, this.rows.length + 20);
    const [header = [], ...rows] = Array.from({ length: room }, (_, r) => Array.from({ length: cols }, (_, c) => this.rows[r]?.[c] ?? ''));
    return { name: name.replace(/\.[^.]+$/, ''), header, rows, total_rows: Math.max(0, this.rows.length - 1), truncated: this.rows.length > ROWS };
  }

  set(list: { r: number; c: number; text: string }[]): { undo: () => void; redo: () => void } {
    const was = this.rows;
    const now = was.map((r) => [...r]);
    for (const { r, c, text } of list) {
      while (now.length < r) now.push([]);
      const row = now[r - 1]!;
      while (row.length < c) row.push('');
      row[c - 1] = text;
    }
    // Rows that were only looked at aren't written.
    while (now.length && now[now.length - 1]!.every((x) => !x)) now.pop();
    this.rows = now;
    return { undo: () => void (this.rows = was), redo: () => void (this.rows = now) };
  }
}

export function csvOpen(bytes: Uint8Array, name: string): Csv {
  let text: string;
  let bom = bytes[0] === 0xef && bytes[1] === 0xbb;
  try {
    text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    // Excel's own CSV on Windows. It is saved as UTF-8, with the mark Excel looks for.
    text = new TextDecoder('windows-1252').decode(bytes);
    bom = true;
  }
  if (text.length > MAX_CHARS) throw new Unreadable('This file is too large to edit here. Download it and change it in Excel.');
  const first = text.slice(0, 4000).split('\n')[0]!;
  const by = /\.tsv$/i.test(name) ? '\t' : [',', ';', '\t', '|'].reduce((a, b) => (first.split(b).length > first.split(a).length ? b : a));
  return new Csv(csvRows(text, by, true), by, text.includes('\r\n') ? '\r\n' : '\n', bom);
}

export function csvSave({ rows, by, nl, bom }: Csv): Uint8Array {
  const cell = (t: string) => (t.includes(by) || /["\r\n]|^\s|\s$/.test(t) ? `"${t.replace(/"/g, '""')}"` : t);
  const wide = rows.reduce((n, r) => Math.max(n, r.reduce((m, t, i) => (t ? i + 1 : m), 0)), 0);
  const text = rows.map((r) => Array.from({ length: wide }, (_, i) => cell(r[i] ?? '')).join(by)).join(nl);
  return new TextEncoder().encode(`${bom ? '﻿' : ''}${text}${nl}`);
}
