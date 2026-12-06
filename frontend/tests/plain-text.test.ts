import { describe, expect, it } from 'vitest';
import { markdownToPlain as p } from '../src/app/plainText';

describe('a reply as plain text (tracker 1.7)', () => {
  it('drops emphasis, headings and quote marks, keeps the words', () => {
    expect(p('# Title\n\nSome **bold**, *italic*, ~~gone~~ and `code`.\n\n> quoted')).toBe(
      'Title\n\nSome bold, italic, gone and code.\n\nquoted',
    );
  });

  it('never mistakes snake_case, a lone star or maths for formatting', () => {
    expect(p('use my_var_name and 2 * 3 * 4')).toBe('use my_var_name and 2 * 3 * 4');
    expect(p('Area is $a*b*c$ here')).toBe('Area is a*b*c here');
  });

  it('keeps code exactly, without its fence, ** and all', () => {
    expect(p('Run:\n\n```py\ndef f(**kw):\n    return `x`\n```\n\nDone')).toBe('Run:\n\ndef f(**kw):\n    return `x`\n\nDone');
  });

  it('lists keep bullets, numbers, start numbers, ticks and nesting', () => {
    expect(p('- one\n- two\n  - inner')).toBe('• one\n• two\n  • inner');
    expect(p('3. c\n4. d')).toBe('3. c\n4. d');
    expect(p('- [x] done\n- [ ] todo')).toBe('• ☑ done\n• ☐ todo');
  });

  it('links read as text (url), and a bare url once', () => {
    expect(p('See [the docs](https://x.dev/a).')).toBe('See the docs (https://x.dev/a).');
    expect(p('Go to https://x.dev now')).toBe('Go to https://x.dev now');
    expect(p('<https://x.dev>')).toBe('https://x.dev');
    expect(p('![a chart](c.png)')).toBe('[a chart]');
  });

  it('a table pastes into a spreadsheet: tabs between cells, no rule row', () => {
    expect(p('| a | b |\n|---|---|\n| 1 | **2** |')).toBe('a\tb\n1\t2');
  });

  it('escapes are undone, rules dropped, blank input stays blank', () => {
    expect(p('not \\*bold\\*')).toBe('not *bold*');
    expect(p('a\n\n---\n\nb')).toBe('a\n\nb');
    expect(p('   ')).toBe('');
  });

  it('a hard line break stays a line break', () => {
    expect(p('line one  \nline two')).toBe('line one\nline two');
  });

  it('unicode and emoji pass through untouched', () => {
    expect(p('**修正** 🎉 — done')).toBe('修正 🎉 — done');
  });
});
