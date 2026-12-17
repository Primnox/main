/* A document edited as a page (lib/docMarkdown.ts): what wasn't touched is written as it was. */
import { describe, expect, it } from 'vitest';
import { markdownOf, openDoc, pageOf, settle, writeDoc } from '../src/lib/docMarkdown';

const open = (md: string) => {
  const { html, source } = openDoc(md);
  const root = document.createElement('div');
  root.innerHTML = html;
  settle(root, source);
  return { root, save: () => writeDoc(root, source) };
};
const DOC = `---
owner: ops
---

# Trip to *Hampi*

Two days, **one** beach: ~~no~~ \`maybe\`. Costs $5 or $10, not $x^2$.
Second line of it.


* Ropes
* Water
   1. still
   2. sparkling

- [ ] Book
- [x] Pack

> Quoted
> twice

| Item | Cost |
|:--|--:|
| Rope | 1,200 |

\`\`\`py
def a():
    return 1
\`\`\`

\`\`\`mermaid
graph TD; A-->B
\`\`\`

A note[^1] and <kbd>Ctrl</kbd>.

[^1]: The note.

***

Last [link](https://example.com "t").
`;

describe('a document as a page', () => {
  it('comes back letter for letter when nothing was changed', () => {
    expect(open(DOC).save()).toBe(DOC);
    for (const t of ['', 'one line', 'a\n\n\n\nb\n\n', '# Only\n', '\n\nlead']) expect(open(t).save()).toBe(t);
  });
  it('writes only the block that was changed', () => {
    const d = open(DOC);
    d.root.querySelector('h1')!.firstChild!.textContent = 'A trip to ';
    d.root.querySelector('td')!.textContent = 'Rope | 20 m';
    const now = d.save();
    const gone = DOC.split('\n').filter((l) => !now.split('\n').includes(l));
    expect(gone).toEqual(['# Trip to *Hampi*', '|:--|--:|', '| Rope | 1,200 |', '| Item | Cost |'].sort((a, b) => DOC.indexOf(a) - DOC.indexOf(b)));
    expect(now).toContain('# A trip to *Hampi*');
    expect(now).toContain('Rope \\| 20 m');
  });
  it('shows what it can’t edit whole, and keeps it', () => {
    const d = open(DOC);
    expect([...d.root.querySelectorAll('[data-island]')].map((x) => x.getAttribute('data-island')!.slice(0, 10))).toEqual(['```mermaid', 'A note[^1]', '[^1]: The ']);
    expect(d.root.querySelector('[data-math]')!.getAttribute('data-math')).toBe('x^2');
    d.root.prepend(document.createElement('p'));
    d.root.firstElementChild!.textContent = 'New first line';
    expect(d.save()).toContain('New first line\n\n# Trip');
  });
  it('writes new pieces as Markdown people would', () => {
    const el = document.createElement('div');
    el.innerHTML = '<h2>Plan</h2><p>Meet <b>at </b><strong>nine</strong>, <i>not</i> 5 * 3 or snake_case<br>Next</p><ul><li>One<ul><li>Deep</li></ul></li><li data-task="true">Done</li></ul><ol start="3"><li>Three</li></ol><blockquote><p>Said</p></blockquote><pre data-lang="js"><code>let a;\n</code></pre><table><thead><tr><th>A</th><th>B</th></tr></thead><tbody><tr><td>1<br>2</td><td></td></tr></tbody></table><hr><p><a href="javascript:alert(1)">bad</a> <a href="https://x.io">good</a></p>';
    expect(markdownOf(el)).toBe(`## Plan

Meet **at** **nine**, *not* 5 \\* 3 or snake\\_case\\
Next

- One
  - Deep
- [x] Done

3. Three

> Said

\`\`\`js
let a;
\`\`\`

| A      | B |
| ------ | - |
| 1<br>2 |   |

---

bad [good](https://x.io)`);
  });
  it('never turns what was typed into something that runs', () => {
    const html = pageOf('<img src=x onerror=alert(1)> [a](javascript:alert(1)) `<b>` <script>x</script>');
    const el = document.createElement('div');
    el.innerHTML = html;
    expect(el.querySelector('script,img')).toBeNull();
    expect(el.innerHTML).not.toMatch(/href="javascript/);
  });
});
