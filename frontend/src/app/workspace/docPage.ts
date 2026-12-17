/* What the document page does to itself: blocks, lists, tables, and an undo of its own.
 *
 * The browser types the letters. Everything bigger (a heading, a checklist, a table's row) is
 * done here on the page's own elements, because what browsers do for those differs and can't
 * be taken back evenly. Undo is therefore ours: the page as it was, and where the caret was. */
import { bare, islandOf, markdownOf, pageOf } from '../../lib/docMarkdown';

export type BlockKind = 'p' | 'h1' | 'h2' | 'h3' | 'blockquote' | 'pre' | 'ul' | 'ol' | 'task';

const TOP = 'p,h1,h2,h3,h4,h5,h6,pre,blockquote,ul,ol,table,hr,div';
const isEmpty = (el: Element | null) => !!el && !el.textContent?.replace(/[​﻿]/g, '') && !el.querySelector('img,[data-math],[data-island],hr,table');
const el = (html: string): HTMLElement => {
  const t = document.createElement('template');
  t.innerHTML = html;
  return t.content.firstElementChild as HTMLElement;
};

/** A place in the page as steps from its top, so it can be found again after the page is put back. */
type Path = number[];
function pathTo(root: Node, node: Node, offset: number): Path | null {
  const out: Path = [offset];
  for (let n: Node = node; n !== root; n = n.parentNode!) {
    if (!n.parentNode) return null;
    out.unshift(Array.prototype.indexOf.call(n.parentNode.childNodes, n));
  }
  return out;
}
function pathFrom(root: Node, path: Path): [Node, number] {
  let n = root;
  for (const i of path.slice(0, -1)) n = n.childNodes[Math.min(i, n.childNodes.length - 1)] ?? n;
  const most = n.nodeType === Node.TEXT_NODE ? (n as Text).data.length : n.childNodes.length;
  return [n, Math.min(path[path.length - 1]!, most)];
}

export class DocPage {
  private past: { html: string; from: Path | null; to: Path | null }[] = [];
  private future: typeof this.past = [];
  private lastKind = '';
  private lastAt = 0;

  constructor(readonly root: HTMLElement, private changed: () => void) {}

  // ── the caret ────────────────────────────────────────────────────────────
  range(): Range | null {
    const s = window.getSelection();
    if (!s?.rangeCount) return null;
    const r = s.getRangeAt(0);
    return this.root.contains(r.commonAncestorContainer) ? r : null;
  }
  select(r: Range) {
    const s = window.getSelection();
    s?.removeAllRanges();
    s?.addRange(r);
  }
  caretIn(node: Element, end = false) {
    const r = document.createRange();
    let at: Node = node;
    while (at.childNodes.length && !(at.firstChild instanceof HTMLBRElement && at.childNodes.length === 1)) {
      const next: Node | null = end ? at.lastChild : at.firstChild;
      if (!next || (next instanceof Element && (next as HTMLElement).contentEditable === 'false')) break;
      at = next;
    }
    if (at.nodeType === Node.TEXT_NODE) r.setStart(at, end ? (at as Text).data.length : 0);
    else r.setStart(at, end && !(at.firstChild instanceof HTMLBRElement) ? at.childNodes.length : 0);
    r.collapse(true);
    this.select(r);
  }
  /** The line the caret is on: a paragraph, a heading, a list item, a table cell. */
  line(node: Node | null = this.range()?.startContainer ?? null): HTMLElement | null {
    const at = node instanceof Element ? node : node?.parentElement;
    const found = at?.closest<HTMLElement>('li,td,th,p,h1,h2,h3,h4,h5,h6,pre');
    return found && this.root.contains(found) && found !== this.root ? found : null;
  }
  /** Every line the selection touches. */
  lines(): HTMLElement[] {
    const r = this.range();
    if (!r) return [];
    if (r.collapsed) return [this.line()].filter((x): x is HTMLElement => !!x);
    const all = Array.from(this.root.querySelectorAll<HTMLElement>('li,p,h1,h2,h3,h4,h5,h6,pre,td,th'));
    return all.filter((x) => r.intersectsNode(x) && !(x.tagName === 'P' && x.closest('li,td,th') && x.closest('li,td,th') !== x));
  }
  /** Is there nothing between the start of the line and the caret? */
  atStart(line: HTMLElement): boolean {
    const r = this.range();
    if (!r?.collapsed) return false;
    const b = document.createRange();
    b.setStart(line, 0);
    b.setEnd(r.startContainer, r.startOffset);
    return !b.toString().replace(/[​﻿]/g, '') && !b.cloneContents().querySelector('br,[data-math]');
  }
  /** The words of the line up to the caret. */
  before(line: HTMLElement): string {
    const r = this.range();
    if (!r) return '';
    const b = document.createRange();
    b.setStart(line, 0);
    b.setEnd(r.startContainer, r.startOffset);
    return b.toString();
  }

  // ── undo ─────────────────────────────────────────────────────────────────
  private shot() {
    const r = this.range();
    const copy = this.root.cloneNode(true) as HTMLElement;
    for (const i of Array.from(copy.querySelectorAll('[data-island]'))) i.replaceChildren();
    return { html: copy.innerHTML, from: r && pathTo(this.root, r.startContainer, r.startOffset), to: r && pathTo(this.root, r.endContainer, r.endOffset) };
  }
  /** Before a change. Letters typed one after another are one thing to take back. */
  mark(kind = '') {
    const now = Date.now();
    const same = kind && kind === this.lastKind && now - this.lastAt < 1000;
    this.lastKind = kind;
    this.lastAt = now;
    if (same) return;
    const s = this.shot();
    if (this.past[this.past.length - 1]?.html === s.html) return;
    this.past.push(s);
    if (this.past.length > 200) this.past.shift();
    this.future = [];
  }
  get canUndo() { return this.past.length > 0; }
  get canRedo() { return this.future.length > 0; }
  private go(from: typeof this.past, to: typeof this.past) {
    const here = this.shot();
    let s = from.pop();
    if (s?.html === here.html) s = from.pop();
    if (!s) return;
    to.push(here);
    this.root.innerHTML = s.html;
    this.lastKind = '';
    if (s.from && s.to) {
      const r = document.createRange();
      r.setStart(...pathFrom(this.root, s.from));
      r.setEnd(...pathFrom(this.root, s.to));
      this.select(r);
    }
    this.changed();
  }
  undo = () => this.go(this.past, this.future);
  redo = () => this.go(this.future, this.past);

  /** One change, which Undo takes back whole. */
  act(go: () => void) {
    this.mark();
    go();
    this.tidy();
    this.changed();
  }

  // ── keeping the page in shape ────────────────────────────────────────────
  /** What typing left behind: words outside any paragraph, browser-made <div>s, a page with nothing in it. */
  tidy() {
    const { root } = this;
    if (!root.firstChild) {
      root.append(el('<p><br></p>'));
      this.caretIn(root.firstElementChild!);
      return;
    }
    const r = this.range();
    const spot = r && [r.startContainer, r.startOffset, r.endContainer, r.endOffset] as const;
    let fixed = false;
    for (const n of Array.from(root.childNodes)) {
      if (n instanceof Element && n.matches(TOP) && !(n.tagName === 'DIV' && !n.hasAttribute('data-island'))) continue;
      if (n.nodeType === Node.TEXT_NODE && !(n as Text).data.trim()) {
        n.remove();
        continue;
      }
      const p = document.createElement('p');
      n.replaceWith(p);
      if (n instanceof Element && n.tagName === 'DIV') p.append(...Array.from(n.childNodes));
      else p.append(n);
      if (!p.childNodes.length) p.append(document.createElement('br'));
      fixed = true;
    }
    // Joining lines, Chromium keeps the look of the old one in <span style>: a heading's words would stay bold.
    for (const x of Array.from(root.querySelectorAll('span:not([data-math]):not([data-math] *):not([data-island] *),font'))) {
      x.replaceWith(...Array.from(x.childNodes));
      fixed = true;
    }
    // A new item isn't done because the one before it was.
    for (const li of Array.from(root.querySelectorAll<HTMLElement>('li[data-task="true"]'))) if (isEmpty(li)) li.dataset.task = 'false';
    // After a table, a picture or code there is always a line to click on.
    const last = root.lastElementChild;
    if (last?.matches('table,hr,[data-island],pre')) root.append(el('<p><br></p>'));
    if (fixed && spot && root.contains(spot[0]) && root.contains(spot[2])) {
      const back = document.createRange();
      back.setStart(spot[0], spot[1]);
      back.setEnd(spot[2], spot[3]);
      this.select(back);
    }
  }

  // ── what a line is ───────────────────────────────────────────────────────
  kindOf(line: HTMLElement | null = this.line()): BlockKind | null {
    if (!line) return null;
    if (line.tagName === 'LI') return line.hasAttribute('data-task') ? 'task' : line.parentElement?.tagName === 'OL' ? 'ol' : 'ul';
    if (line.closest('blockquote')) return 'blockquote';
    const t = line.tagName.toLowerCase();
    return ['p', 'h1', 'h2', 'h3', 'pre'].includes(t) ? (t as BlockKind) : t === 'td' || t === 'th' ? null : 'h3';
  }
  /** The line on its own at the page's top level, out of any list or quote it is in. */
  private lift(line: HTMLElement): HTMLElement {
    const p = document.createElement('p');
    const deep = Array.from(line.children).filter((c) => /^(UL|OL)$/.test(c.tagName));
    p.append(...Array.from(line.childNodes).filter((n) => !deep.includes(n as Element)));
    if (!p.childNodes.length) p.append(document.createElement('br'));
    let top: HTMLElement = line;
    while (top.parentElement && top.parentElement !== this.root) top = top.parentElement;
    if (top === line) {
      line.replaceWith(p, ...deep);
      return p;
    }
    // Cut the list or quote in two around it.
    const after = top.cloneNode(false) as HTMLElement;
    after.removeAttribute('data-b');
    let cut: HTMLElement = line;
    let into: HTMLElement | null = null;
    while (cut !== top) {
      const box: HTMLElement = cut.parentElement!;
      const rest = (box === top ? after : box.cloneNode(false)) as HTMLElement;
      if (into) rest.append(into);
      for (let n = cut.nextSibling; n; ) {
        const next: ChildNode | null = n.nextSibling;
        rest.append(n);
        n = next;
      }
      into = box === top ? null : rest.childNodes.length ? rest : null;
      cut = box;
    }
    if (deep.length) after.prepend(...deep.flatMap((d) => Array.from(d.children)));
    line.remove();
    top.after(p);
    if (after.querySelector('li,p') || after.textContent) p.after(after);
    if (!top.textContent && !top.querySelector('li')) top.remove();
    return p;
  }
  /** Make lines into headings, a list, a quote, code; the same again makes them plain. */
  setKind(kind: BlockKind, lines = this.lines()) {
    const r = this.range();
    const keep = r && ([r.startContainer, r.startOffset, r.endContainer, r.endOffset] as const);
    const plain = lines.length > 0 && lines.every((l) => this.kindOf(l) === kind);
    const want: BlockKind = plain ? 'p' : kind;
    const free = lines.filter((l) => !l.closest('td,th'));
    if (!free.length) return;
    const made = free.map((l) => {
      const same = this.kindOf(l);
      // A list turned into another kind of list stays where it is.
      if (l.tagName === 'LI' && (want === 'ul' || want === 'ol' || want === 'task') && same) {
        const box = l.parentElement!;
        const tag = want === 'ol' ? 'OL' : 'UL';
        if (box.tagName !== tag && box.parentElement) {
          const swap = document.createElement(tag);
          swap.append(...Array.from(box.childNodes));
          box.replaceWith(swap);
        }
        if (want === 'task') l.dataset.task ??= 'false';
        else l.removeAttribute('data-task');
        return l;
      }
      const p = this.lift(l);
      if (want === 'p') return p;
      if (want === 'pre') {
        const pre = el('<pre data-lang=""><code></code></pre>');
        pre.firstElementChild!.textContent = `${p.textContent ?? ''}\n`;
        p.replaceWith(pre);
        return pre;
      }
      if (want === 'blockquote') {
        const q = document.createElement('blockquote');
        p.replaceWith(q);
        q.append(p);
        return p;
      }
      if (want === 'ul' || want === 'ol' || want === 'task') {
        const list = document.createElement(want === 'ol' ? 'ol' : 'ul');
        const li = document.createElement('li');
        if (want === 'task') li.dataset.task = 'false';
        li.append(...Array.from(p.childNodes));
        list.append(li);
        p.replaceWith(list);
        return li;
      }
      const h = document.createElement(want);
      h.append(...Array.from(p.childNodes));
      p.replaceWith(h);
      return h;
    });
    this.mergeLists(made);
    if (keep && this.root.contains(keep[0]) && this.root.contains(keep[2])) {
      const back = document.createRange();
      back.setStart(keep[0], keep[1]);
      back.setEnd(keep[2], keep[3]);
      this.select(back);
    } else if (made[0]) this.caretIn(made[0], want === 'pre' ? false : !isEmpty(made[0]));
  }
  /** A line made into a list joins the lists it touches. Others are left as they were written. */
  private mergeLists(made: HTMLElement[]) {
    const boxes = made.map((m) => m.closest<HTMLElement>('ul,ol,blockquote')).filter((b): b is HTMLElement => !!b);
    for (const l of new Set(boxes.flatMap((b) => [b.previousElementSibling as HTMLElement | null, b]))) {
      const next = l?.nextElementSibling;
      if (!l || !next || !/^(UL|OL|BLOCKQUOTE)$/.test(l.tagName) || next.tagName !== l.tagName || !l.isConnected) continue;
      next.prepend(...Array.from(l.childNodes));
      if (l.getAttribute('start')) next.setAttribute('start', l.getAttribute('start')!);
      l.remove();
    }
  }

  /** Tab in a list: under the item above, or back out. False when there is nowhere to go. */
  indent(out: boolean): boolean {
    const li = this.line();
    if (li?.tagName !== 'LI') return false;
    const list = li.parentElement!;
    const r = this.range()!;
    const keep = [r.startContainer, r.startOffset] as const;
    if (!out) {
      const above = li.previousElementSibling;
      if (!above) return true;
      let sub = Array.from(above.children).find((c) => c.tagName === list.tagName);
      if (!sub) {
        sub = document.createElement(list.tagName);
        above.append(sub);
      }
      sub.append(li);
    } else {
      const parent = list.parentElement?.closest('li');
      if (!parent) return true;
      const after = list.cloneNode(false) as HTMLElement;
      while (li.nextSibling) after.append(li.nextSibling);
      parent.after(li);
      if (after.childNodes.length) li.append(after);
      if (!list.children.length) list.remove();
    }
    const back = document.createRange();
    back.setStart(keep[0], keep[1]);
    back.collapse(true);
    this.select(back);
    return true;
  }

  // ── keys ─────────────────────────────────────────────────────────────────
  /** Enter, where the browser's own answer isn't wanted. True when it was dealt with. */
  enter(shift: boolean): boolean {
    const line = this.line();
    if (!line) return false;
    if (line.tagName === 'PRE') {
      this.act(() => {
        const r = this.range()!;
        r.deleteContents();
        const at = this.before(line);
        const rest = (line.textContent ?? '').slice(at.length);
        // A second empty line at the end steps out of the code.
        if (/\n\n$/.test(`${at}\n`) && at.endsWith('\n') && !rest.trim()) {
          (line.firstElementChild ?? line).textContent = `${at.replace(/\n$/, '')}\n`;
          const p = el('<p><br></p>');
          line.after(p);
          this.caretIn(p);
          return;
        }
        const t = document.createTextNode('\n');
        r.insertNode(t);
        if (!rest) t.after(document.createTextNode('\n'));
        r.setStartAfter(t);
        r.collapse(true);
        this.select(r);
      });
      return true;
    }
    if (shift) return false;
    if (/^T[DH]$/.test(line.tagName)) {
      this.act(() => this.cellBelow(line));
      return true;
    }
    if (isEmpty(line) && (line.tagName === 'LI' || line.closest('blockquote'))) {
      this.act(() => {
        if (line.tagName === 'LI' && line.parentElement!.closest('li')) this.indent(true);
        else this.caretIn(this.lift(line));
      });
      return true;
    }
    if (/^H[1-6]$/.test(line.tagName)) {
      const r = this.range()!;
      const tail = document.createRange();
      tail.setStart(r.endContainer, r.endOffset);
      tail.setEnd(line, line.childNodes.length);
      if (tail.toString()) return false;
      this.act(() => {
        r.deleteContents();
        const p = el('<p><br></p>');
        line.after(p);
        if (isEmpty(line)) line.replaceChildren(document.createElement('br'));
        this.caretIn(p);
      });
      return true;
    }
    return false;
  }
  /** Backspace at the start of a line first makes it plain, then joins it to the one above. */
  backspace(): boolean {
    const line = this.line();
    if (!line || !this.atStart(line)) return false;
    const kind = this.kindOf(line);
    if (/^T[DH]$/.test(line.tagName)) return true;
    if (kind && kind !== 'p') {
      this.act(() => {
        if (line.tagName === 'LI' && line.parentElement!.closest('li')) this.indent(true);
        else if (kind === 'pre') this.setKind('pre', [line]);
        else this.setKind(kind, [line]);
      });
      return true;
    }
    const above = line.previousElementSibling;
    if (above?.matches('hr,[data-island]') || (above?.matches('table') && isEmpty(line))) {
      this.act(() => {
        if (above.matches('table')) {
          line.remove();
          this.caretIn(above.querySelector('tr:last-child > :last-child')!, true);
        } else above.remove();
      });
      return true;
    }
    return false;
  }

  /** "# ", "- ", "1. ", "[] ", "> ", "```" at the start of a line. */
  shortcut(): boolean {
    const line = this.line();
    if (!line || line.tagName !== 'P' || line.closest('blockquote,li,td,th')) return false;
    const typed = this.before(line).replace(/ /g, ' ');
    const kind = ({ '# ': 'h1', '## ': 'h2', '### ': 'h3', '- ': 'ul', '* ': 'ul', '1. ': 'ol', '1) ': 'ol', '[] ': 'task', '[ ] ': 'task', '> ': 'blockquote', '``` ': 'pre' } as Record<string, BlockKind>)[typed];
    if (!kind && typed !== '--- ') return false;
    this.act(() => {
      const r = this.range()!;
      r.setStart(line, 0);
      r.deleteContents();
      if (!line.childNodes.length || isEmpty(line)) line.replaceChildren(document.createElement('br'));
      this.caretIn(line);
      if (kind) this.setKind(kind, [line]);
      else this.put('<hr>');
    });
    return true;
  }

  // ── putting things in ────────────────────────────────────────────────────
  /** A block after the line the caret is on (in its place, when that line is empty). */
  put(html: string): HTMLElement {
    const made = el(html);
    let at: HTMLElement | null = this.line() ?? (this.root.lastElementChild as HTMLElement | null);
    while (at && at.parentElement !== this.root) at = at.parentElement;
    if (!at) this.root.append(made);
    else if (at.tagName === 'P' && isEmpty(at)) at.replaceWith(made);
    else at.after(made);
    if (!made.nextElementSibling) made.after(el('<p><br></p>'));
    const first = made.querySelector<HTMLElement>('th,td,code,p');
    if (first) this.caretIn(first);
    else if (made.nextElementSibling) this.caretIn(made.nextElementSibling);
    return made;
  }
  table(rows = 3, cols = 3) {
    const cells = (t: string) => `<tr>${`<${t}><br></${t}>`.repeat(cols)}</tr>`;
    this.put(`<table><thead>${cells('th')}</thead><tbody>${cells('td').repeat(rows - 1)}</tbody></table>`);
  }
  island = (md: string) => this.put(islandOf(md));
  words(text: string) {
    const r = this.range();
    if (!r) return;
    r.deleteContents();
    const t = document.createTextNode(text);
    r.insertNode(t);
    r.setStartAfter(t);
    r.collapse(true);
    this.select(r);
  }

  /** Something pasted. Pages and documents come in as clean as if they had been typed here. */
  paste(html: string, text: string) {
    const line = this.line();
    if (line?.tagName === 'PRE') return this.act(() => this.words(text.replace(/\r\n?/g, '\n')));
    let md = '';
    if (html) {
      const doc = new DOMParser().parseFromString(html, 'text/html');
      doc.querySelectorAll('script,style,meta,link,title,iframe,object').forEach((x) => x.remove());
      // A browser's own copy of plain words is wrapped in a page; words are still words.
      md = markdownOf(doc.body);
    }
    if (!md.trim()) md = text.replace(/\r\n?/g, '\n');
    this.act(() => {
      const t = document.createElement('template');
      t.innerHTML = pageOf(md);
      const parts = Array.from(t.content.children) as HTMLElement[];
      const r = this.range();
      if (!r) return;
      r.deleteContents();
      const only = parts[0];
      if (parts.length === 1 && only?.tagName === 'P') {
        const last = only.lastChild;
        // A space at either end is part of a phrase cut from a sentence.
        const pad = !html || /\n/.test(text) ? ['', ''] : [/^ /.test(text) ? ' ' : '', / $/.test(text) ? ' ' : ''];
        r.insertNode(t.content.ownerDocument.createTextNode(pad[1]!));
        for (const n of Array.from(only.childNodes).reverse()) r.insertNode(n);
        if (pad[0]) r.insertNode(document.createTextNode(pad[0]));
        if (last) {
          const after = document.createRange();
          after.setStartAfter(last.nextSibling ?? last);
          after.collapse(true);
          this.select(after);
        }
        return;
      }
      let at: HTMLElement | null = this.line();
      while (at && at.parentElement !== this.root) at = at.parentElement;
      if (!at) {
        this.root.append(...parts);
      } else {
        // The line is split where the caret is, and the rest follows what was pasted.
        const tail = document.createRange();
        tail.setStart(r.startContainer, r.startOffset);
        tail.setEnd(at, at.childNodes.length);
        const rest = /^(P|H[1-6])$/.test(at.tagName) && tail.toString().trim() ? tail.extractContents() : null;
        at.after(...parts);
        if (rest) {
          const p = document.createElement(at.tagName);
          p.append(rest);
          parts[parts.length - 1]!.after(p);
        }
        if (isEmpty(at) && at.matches('p,h1,h2,h3,h4,h5,h6')) at.remove();
      }
      const end = parts[parts.length - 1];
      if (end) this.caretIn(end.querySelector('li:last-child,tr:last-child > :last-child,code') ?? end, true);
    });
  }

  // ── tables ───────────────────────────────────────────────────────────────
  cell(): HTMLTableCellElement | null {
    const c = this.line()?.closest<HTMLTableCellElement>('td,th');
    return c && this.root.contains(c) ? c : null;
  }
  /** Tab through a table. Past the last cell there is a new row. */
  tab(back: boolean): boolean {
    const c = this.cell();
    if (!c) return false;
    const all = Array.from(c.closest('table')!.querySelectorAll<HTMLElement>('th,td'));
    const next = all[all.indexOf(c) + (back ? -1 : 1)];
    if (next) this.caretIn(next, true);
    else if (!back) this.act(() => {
      this.row(1);
      const t = c.closest('table')!;
      this.caretIn(t.querySelector('tr:last-child > td, tr:last-child > th')!);
    });
    return true;
  }
  private cellBelow(line: HTMLElement) {
    const c = line as HTMLTableCellElement;
    const rows = Array.from(c.closest('table')!.querySelectorAll('tr'));
    const next = rows[rows.indexOf(c.parentElement as HTMLTableRowElement) + 1];
    if (next?.children[c.cellIndex]) this.caretIn(next.children[c.cellIndex]!, true);
    else {
      this.row(1);
      this.caretIn(Array.from(c.closest('table')!.querySelectorAll('tr')).pop()!.children[c.cellIndex]!);
    }
  }
  /** A row below (1), above (-1), or this one gone (0). */
  row(by: -1 | 0 | 1) {
    const c = this.cell();
    const tr = c?.parentElement as HTMLTableRowElement | undefined;
    const table = c?.closest('table');
    if (!c || !tr || !table) return;
    if (!by) {
      if (table.querySelectorAll('tr').length < 2) return this.dropTable();
      const near = (tr.nextElementSibling ?? tr.previousElementSibling ?? table.querySelector('tr')) as HTMLElement;
      // Without its first row the next one is the heading.
      if (tr.closest('thead')) {
        const up = table.querySelector('tbody tr');
        if (!up) return this.dropTable();
        tr.replaceChildren(...Array.from(up.children).map((x) => { const th = document.createElement('th'); th.style.textAlign = (x as HTMLElement).style.textAlign; th.append(...Array.from(x.childNodes)); return th; }));
        up.remove();
        return this.caretIn(tr.children[c.cellIndex] ?? tr.firstElementChild!);
      }
      tr.remove();
      return this.caretIn(near.children[c.cellIndex] ?? near.firstElementChild ?? near);
    }
    const made = document.createElement('tr');
    for (const x of Array.from(tr.children)) {
      const td = document.createElement('td');
      td.style.textAlign = (x as HTMLElement).style.textAlign;
      td.append(document.createElement('br'));
      made.append(td);
    }
    const body = table.querySelector('tbody') ?? table.appendChild(document.createElement('tbody'));
    if (tr.closest('thead')) body.prepend(made);
    else if (by > 0) tr.after(made);
    else tr.before(made);
    this.caretIn(made.children[c.cellIndex]!);
  }
  /** A column to the right (1), to the left (-1), or this one gone (0). */
  col(by: -1 | 0 | 1) {
    const c = this.cell();
    const table = c?.closest('table');
    if (!c || !table) return;
    const at = c.cellIndex;
    const rows = Array.from(table.querySelectorAll('tr'));
    if (!by && rows[0]!.children.length < 2) return this.dropTable();
    const here = c.parentElement!;
    for (const tr of rows) {
      const x = tr.children[at];
      if (!by) x?.remove();
      else {
        const made = document.createElement(tr.closest('thead') ? 'th' : 'td');
        made.append(document.createElement('br'));
        if (by > 0) x?.after(made);
        else x?.before(made);
      }
    }
    this.caretIn(here.children[Math.max(0, Math.min(by < 0 ? at : at + by, here.children.length - 1))]!);
  }
  align(how: 'left' | 'center' | 'right') {
    const c = this.cell();
    if (c) for (const tr of Array.from(c.closest('table')!.querySelectorAll('tr'))) (tr.children[c.cellIndex] as HTMLElement | undefined)?.style.setProperty('text-align', how);
  }
  dropTable() {
    const t = this.cell()?.closest('table');
    if (!t) return;
    const p = el('<p><br></p>');
    t.replaceWith(p);
    this.caretIn(p);
  }

  // ── marks on words ───────────────────────────────────────────────────────
  /** Bold, italic, struck through: the browser's own, which all agree on. */
  look(name: 'bold' | 'italic' | 'strikeThrough') {
    this.mark();
    document.execCommand('styleWithCSS', false, 'false');
    document.execCommand(name);
    this.changed();
  }
  has(name: 'bold' | 'italic' | 'strikeThrough'): boolean {
    // A heading is heavy already; that isn't bold.
    const n = this.range()?.startContainer;
    const at = n instanceof Element ? n : n?.parentElement;
    if (name === 'bold' && at?.closest('h1,h2,h3,h4,h5,h6,th')) return !!at.closest('b,strong');
    try {
      return document.queryCommandState(name);
    } catch {
      return false;
    }
  }
  code() {
    this.act(() => {
      const r = this.range();
      if (!r || r.collapsed) return;
      const at = r.commonAncestorContainer;
      const inside = (at instanceof Element ? at : at.parentElement)?.closest('code');
      if (inside && !inside.closest('pre')) {
        const t = document.createTextNode(inside.textContent ?? '');
        inside.replaceWith(t);
        r.selectNodeContents(t);
      } else {
        const c = document.createElement('code');
        c.textContent = r.toString();
        r.deleteContents();
        r.insertNode(c);
        r.selectNodeContents(c);
      }
      this.select(r);
    });
  }
  linkAt(): HTMLAnchorElement | null {
    const n = this.range()?.startContainer;
    return (n instanceof Element ? n : n?.parentElement)?.closest<HTMLAnchorElement>('a') ?? null;
  }
  /** Give the selected words an address, change the one they have, or ('') take it away. */
  link(url: string) {
    this.act(() => {
      const r = this.range();
      if (!r) return;
      const was = this.linkAt();
      if (!url) {
        if (was) was.replaceWith(...Array.from(was.childNodes));
        return;
      }
      const to = /^[a-z][\w+.-]*:|^[#/]/i.test(url) ? url : /^\S+@\S+\.\S+$/.test(url) ? `mailto:${url}` : `https://${url}`;
      if (was) {
        was.href = to;
        return;
      }
      const a = document.createElement('a');
      a.href = to;
      if (r.collapsed) a.textContent = url;
      else a.append(r.extractContents());
      r.insertNode(a);
      r.setStartAfter(a);
      r.collapse(true);
      this.select(r);
    });
  }
}

export { bare, isEmpty };
