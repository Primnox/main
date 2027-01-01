import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import * as said from '../src/web/writingPrompt';

/* How an answer reads: what the model is told about writing it, and how it is laid out (2027-01-01, "making it more readable"). */
const src = (f: string) => readFileSync(resolve(__dirname, '../src', f), 'utf8');

it('the web is told what the desktop is told', () => {
  const py = readFileSync(resolve(__dirname, '../../backend/primnox2/context/writing.py'), 'utf8').replace(/\r\n/g, '\n');
  for (const name of ['SIZE', 'SENT', 'LAYOUT'] as const) expect(said[name], name).toBe(new RegExp(`^${name} = """([\\s\\S]*?)"""`, 'm').exec(py)![1]);
  expect(src('web/backend.ts')).toContain('${SIZE} ${SENT}\\n\\n${LAYOUT}');
});

describe('an answer', () => {
  const show = (text: string) => render(<PrimnoxFluentProvider><MarkdownMessage text={text} /></PrimnoxFluentProvider>).container;
  it('has its bold in the full ink, and a card in it keeps its own', () => {
    const plain = show('Press **Save** now.').querySelector('strong')!;
    expect(plain.className).not.toBe('');
    const card = show('```cards\n{"title":"Goa","bars":[["Food",3000,"₹3,000"],["Stay",2500,"₹2,500"]]}\n```');
    expect(card.querySelector('.pnx-card-bars b')!.className).toBe('');
  });
  it('has headings each larger than the next, and larger than its words', () => {
    const px = (h: string) => Number(new RegExp(`\\b${h}: \\{ \\.\\.\\.size\\(([\\d.]+),`).exec(src('app/MarkdownMessage.tsx'))![1]);
    const text = Number(/'--fontSizeBase300': 'calc\((\d+)px/.exec(src('app/MarkdownMessage.tsx'))![1]);
    expect(px('h1')).toBeGreaterThan(px('h2') + 3);
    expect(px('h2')).toBeGreaterThan(px('h3') + 3);
    expect(px('h3')).toBeGreaterThan(text);
  });
  it('has lines of some 80 letters, and a table the whole width', () => {
    const s = src('app/MarkdownMessage.tsx');
    for (const part of ['h1', 'h2', 'h3', 'h4', 'p', 'list', 'quote']) expect(new RegExp(`\\n  ${part}: \\{[\\s\\S]*?maxWidth: LINE`).test(s), part).toBe(true);
    expect(/\n  (?:tableWrap|table): \{[^\n]*LINE/.test(s)).toBe(false);
  });
});

/* jsdom lays nothing out: how it is written, each for something that was seen. */
it('bars on a card share one scale, and the drawing of a cover keeps off its words', () => {
  const css = src('styles/desk.css');
  expect(css).toMatch(/\.pnx-card-bars li \{ grid-column: 1 \/ -1; grid-template-columns: subgrid; \}/);
  const words = Number(/\n\.pnx-cover \.pnx-cover-words \{ max-width: (\d+)%/.exec(css)![1]);
  const art = Number(/\.pnx-cover \.pnx-tile-art \{[^}]*width: (\d+)%/.exec(css)![1]);
  expect(words + art).toBeLessThanOrEqual(100);
});
