/* Changing a Word, Excel or PowerPoint file by hand, on desktop and on the web alike.
 *
 * The file's own XML is changed in place, so its styles, charts, notes and anything else the
 * viewer doesn't show come through as they were; only the parts that were touched are written
 * again (pack.ts). The viewers draw it (DocViewer, SheetViewer, SlideViewer with `edit`).
 * Cells and their formulas are in cells.ts, what every kind shares (undo, saving) in tape.ts. */
import type { DeckPreview } from '../../app/viewer/SlideViewer';
import type { DocBlock } from '../../app/viewer/DocViewer';
import type { Sheet } from '../../app/viewer/SheetViewer';
import { Cells, type CellChange } from './cells';
import { csvOpen, csvSave, type Csv } from './csv';
import { deck } from './deck';
import { wordDoc } from './doc';
import { pack } from './pack';
import { Tape } from './tape';
import { Refused, XML, make } from './write';
import { Live, Unreadable, Zip, all, att, kid, kids, type Picture } from './zip';
import type { OfficeKind } from './index';

export { Refused };
export type { CellChange };
export type Look = 'b' | 'i' | 'u';
export type EditView = { kind: 'document'; blocks: DocBlock[]; cut?: boolean } | ({ kind: 'slides' } & DeckPreview) | { kind: 'sheets'; sheets: Sheet[] };

const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
const clone = <T extends Node>(n: T): T => n.cloneNode(true) as T;
const unwrap = (el: Element): Element[] =>
  kids(el).flatMap((c) => (c.localName === 'sdt' ? unwrap(kid(c, 'sdtContent') ?? c) : ['ins', 'smartTag', 'fldSimple', 'customXml', 'moveTo', 'hyperlink'].includes(c.localName) ? unwrap(c) : [c]));
const setText = (t: Element, words: string) => {
  t.textContent = words;
  if (/^\s|\s$|\s\s/.test(words) && t.namespaceURI?.includes('wordprocessingml')) t.setAttributeNS(XML, 'xml:space', 'preserve');
};

/** One piece of a paragraph's text: a run's words, or the one letter a tab or a line break stands for. */
type Atom = { el: Element; run: Element | null; from: number; to: number; text: string; words: boolean };
function atoms(p: Element, word: boolean): Atom[] {
  const out: Atom[] = [];
  let n = 0;
  const add = (el: Element, run: Element | null, text: string, words = false) => {
    out.push({ el, run, from: n, to: n + text.length, text, words });
    n += text.length;
  };
  if (!word) {
    for (const r of kids(p)) {
      const t = ['r', 'fld'].includes(r.localName) ? kid(r, 't') : null;
      if (r.localName === 'br') add(r, null, '\n');
      else if (t) add(t, r, t.textContent ?? '', true);
    }
    return out;
  }
  for (const r of unwrap(p)) {
    if (r.localName !== 'r') continue;
    for (const c of kids(r)) {
      if (c.localName === 't') add(c, r, c.textContent ?? '', true);
      else if (c.localName === 'tab') add(c, r, '\t');
      else if (c.localName === 'noBreakHyphen') add(c, r, '-');
      else if (c.localName === 'cr' || (c.localName === 'br' && !['page', 'column'].includes(att(c, 'type') ?? ''))) add(c, r, '\n');
    }
  }
  return out;
}
/** Word wants a run's looks in this order. */
const RPR = 'rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign'.split(' ');
/** Everything from `first` on, into `to`. */
const moveOn = (first: ChildNode | null, to: Element) => {
  for (let n = first; n; ) {
    const next: ChildNode | null = n.nextSibling;
    to.append(n);
    n = next;
  }
};

export class OfficeEdit {
  view!: EditView;
  /** Goes up with every change, so the page knows to draw again. */
  version = 0;
  /** Paragraphs whose words on the page must be drawn afresh (undo, bold, a split). */
  paints = new Map<string, number>();
  /** Where the caret belongs once they are. */
  caret: { at: string; offset: number; end?: number } | null = null;
  /** Finish the cell being typed in. False when it can't be, and the page says why. */
  settle: (() => Promise<boolean>) | null = null;

  private zip: Zip | null = null;
  private live = new Live();
  private tape = new Tape(this.live);
  private cells: Cells | null = null;
  private csv: Csv | null = null;
  private pictures: Picture[] = [];
  private watchers = new Set<() => void>();
  private urls = new Map<string, Promise<string | undefined>>();
  private timer: ReturnType<typeof setTimeout> | undefined;

  private constructor(readonly kind: OfficeKind | 'csv', private name: string) {}

  static async open(kind: OfficeKind | 'csv', bytes: Uint8Array, name: string): Promise<OfficeEdit> {
    const it = new OfficeEdit(kind, name);
    if (kind === 'csv') it.csv = csvOpen(bytes, name);
    else {
      it.zip = new Zip(bytes);
      it.zip.live = it.live;
      // A zip past 4 GB keeps its sizes elsewhere.
      if ([...it.zip.entries.values()].some((e) => e.at === 0xffffffff || e.packed === 0xffffffff)) throw new Unreadable('This file is too large to edit here.');
      if (it.zip.has('_xmlsignatures/origin.sigs')) throw new Unreadable('This file is signed, and changing it would break the signature. Save a copy without the signature first.');
      if (kind === 'xlsx') it.cells = new Cells(it.zip, it.tape);
    }
    await it.refresh();
    return it;
  }

  /** Read again what the viewer draws. */
  async refresh(): Promise<void> {
    if (this.csv) this.view = { kind: 'sheets', sheets: [this.csv.sheet(this.name)] };
    else if (this.cells) this.view = { kind: 'sheets', sheets: await this.cells.refresh() };
    else if (this.kind === 'docx') {
      const { preview, pictures } = await wordDoc(this.zip!);
      [this.view, this.pictures] = [preview, pictures];
    } else {
      const { preview, pictures } = await deck(this.zip!);
      [this.view, this.pictures] = [preview, pictures];
    }
    this.tell();
  }
  watch = (fn: () => void): (() => void) => {
    this.watchers.add(fn);
    return () => void this.watchers.delete(fn);
  };
  private tell() {
    this.version++;
    for (const fn of this.watchers) fn();
  }
  /** Totals this couldn't work out: Excel does when it opens the file. */
  get late(): number {
    return this.cells?.late ?? 0;
  }

  /** A picture in the file, by the number the viewer has for it. */
  picture(ref: number): Promise<string | undefined> {
    const pic = this.pictures[ref];
    if (!pic) return Promise.resolve(undefined);
    if (!this.urls.has(pic.part))
      this.urls.set(pic.part, this.zip!.read(pic.part).then((b) => (b ? URL.createObjectURL(new Blob([b as unknown as BlobPart], { type: pic.mime })) : undefined)).catch(() => undefined));
    return this.urls.get(pic.part)!;
  }
  close() {
    clearTimeout(this.timer);
    for (const u of this.urls.values()) void u.then((x) => x && URL.revokeObjectURL(x));
    this.urls.clear();
    this.watchers.clear();
  }

  // ── undo ──────────────────────────────────────────────────────────────────
  get canUndo() { return this.tape.canUndo; }
  get canRedo() { return this.tape.canRedo; }
  get dirty() { return this.tape.dirty; }
  undo = () => this.inTurn(() => this.wind(true));
  redo = () => this.inTurn(() => this.wind(false));
  /** Cells are worked out in the order they were typed. */
  private line: Promise<unknown> = Promise.resolve();
  private inTurn<T>(go: () => Promise<T>): Promise<T> {
    const mine = this.line.then(go);
    this.line = mine.catch(() => undefined);
    return mine;
  }
  private async wind(back: boolean): Promise<void> {
    const moved = back ? this.tape.undo() : this.tape.redo();
    if (!moved) return;
    if (!this.cells && !this.csv) {
      for (const el of moved) this.paint(this.live.mark(el));
      const el = moved.find((x) => x.localName === 'p' && x.parentNode);
      if (el) this.caret = { at: this.live.mark(el), offset: this.textOf(this.live.mark(el)).length };
    }
    await this.refresh();
  }
  private paint(at: string) {
    this.paints.set(at, (this.paints.get(at) ?? 0) + 1);
  }

  // ── words: Word paragraphs and the text on slides ─────────────────────────
  private get word() { return this.kind === 'docx'; }
  private find(at: string): Element {
    const p = this.live.find(at);
    if (!p?.parentNode) throw new Refused('That is no longer in the file.');
    return p;
  }
  textOf(at: string): string {
    return atoms(this.find(at), this.word).map((a) => a.text).join('');
  }

  /** The words of a paragraph are now these. Only what differs is changed, so a bold word in the middle stays bold. */
  setWords(at: string, text: string, redraw = false): boolean {
    const was = this.textOf(at);
    if (was === text) return false;
    let a = 0;
    while (a < was.length && a < text.length && was[a] === text[a]) a++;
    let b = 0;
    while (b < was.length - a && b < text.length - a && was[was.length - 1 - b] === text[text.length - 1 - b]) b++;
    const p = this.find(at);
    this.tape.record(`words ${at}`, () => {
      this.tape.touch(p);
      this.swap(p, a, was.length - b, text.slice(a, text.length - b));
    });
    // Drawn afresh once the words have been read back: refresh() follows.
    if (redraw) this.paint(at);
    else this.tell();
    // The thumbnails and the counts follow the typing, a moment behind.
    clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.refresh().catch(() => undefined), 350);
    return true;
  }
  private swap(p: Element, from: number, to: number, put: string) {
    const [first = '', ...rest] = put.split('\n');
    const list = atoms(p, this.word);
    // Words typed over a word look like it; words typed between two look like the one before.
    const home = (to > from ? list.find((x) => x.words && x.from <= from && from < x.to) : undefined) ?? list.find((x) => x.words && x.from <= from && from <= x.to);
    for (const x of list) {
      const [s, e] = [Math.max(0, from - x.from), Math.max(0, Math.min(x.text.length, to - x.from))];
      if (x === home) setText(x.el, x.text.slice(0, s) + first + x.text.slice(Math.max(s, e)));
      else if (x.from < to && x.to > from) {
        if (x.words) setText(x.el, x.text.slice(0, s) + x.text.slice(e));
        else x.el.remove();
      }
    }
    if (!home && first) this.insertRun(p, from, first);
    let at = from + first.length;
    for (const line of rest) {
      this.insertBreak(p, at++);
      if (line) this.swap(p, at, at, line);
      at += line.length;
    }
  }
  /** A run to write in, looking like its neighbour. */
  private newRun(p: Element, like: Element | null, text = ''): Element {
    const r = make(p, 'r');
    const look = kid(like, 'rPr') ?? (this.word ? kid(p, 'pPr/rPr') : kid(p, 'endParaRPr'));
    if (look) {
      const own = make(p, 'rPr');
      if (!this.word) for (const a of Array.from(look.attributes)) own.setAttributeNS(a.namespaceURI, a.name, a.value);
      for (const c of kids(look)) if (!['ins', 'del', 'moveFrom', 'moveTo', 'rPrChange'].includes(c.localName)) own.append(clone(c));
      r.append(own);
    }
    const t = make(p, 't');
    setText(t, text);
    r.append(t);
    return r;
  }
  /** Where something new goes at this letter: before `next`, or at the end of `box`. */
  private gap(p: Element, at: number): { box: Node; next: Node | null; like: Element | null } {
    const right = this.cut(p, at);
    const list = atoms(p, this.word);
    const before = [...list].reverse().find((x) => x.to <= at && (!right || (x.run ?? x.el) !== right));
    const like = before?.run ?? [...list].reverse().find((x) => x.run && x.to <= at)?.run ?? list.find((x) => x.run)?.run ?? null;
    if (right) return { box: right.parentNode!, next: right, like };
    const last = before?.run ?? before?.el;
    return last ? { box: last.parentNode!, next: last.nextSibling, like } : { box: p, next: this.word ? null : kid(p, 'endParaRPr'), like };
  }
  private insertRun(p: Element, at: number, text: string) {
    const { box, next, like } = this.gap(p, at);
    box.insertBefore(this.newRun(p, like, text), next);
  }
  private insertBreak(p: Element, at: number) {
    const { box, next, like } = this.gap(p, at);
    let el: Element;
    if (this.word) {
      el = this.newRun(p, like);
      kid(el, 't')!.replaceWith(make(p, 'br'));
    } else {
      el = make(p, 'br');
      if (kid(like, 'rPr')) el.append(clone(kid(like, 'rPr')!));
    }
    box.insertBefore(el, next);
    // Somewhere to type on the new line.
    if (!atoms(p, this.word).some((x) => x.words && x.from === at + 1)) box.insertBefore(this.newRun(p, like), next);
  }
  /** Cut the run at this letter in two. What starts there, or null at the very end. */
  private cut(p: Element, at: number): Element | null {
    const list = atoms(p, this.word);
    const x = list.find((y) => y.words && y.from < at && at < y.to);
    if (!x) {
      const next = list.find((y) => y.from >= at && y.to > y.from);
      if (!next) return null;
      if (!next.run) return next.el;
      return list.find((y) => y.run === next.run) === next ? next.run : this.cutBefore(next.run, next.el);
    }
    const right = clone(x.el);
    setText(right, x.text.slice(at - x.from));
    setText(x.el, x.text.slice(0, at - x.from));
    x.el.after(right);
    return this.cutBefore(x.run!, right);
  }
  private cutBefore(run: Element, child: Element): Element {
    const right = run.cloneNode(false) as Element;
    if (kid(run, 'rPr')) right.append(clone(kid(run, 'rPr')!));
    moveOn(child, right);
    run.after(right);
    return right;
  }

  /** Enter: what is after the caret starts a paragraph of its own, with the same bullet. */
  async split(at: string, offset: number): Promise<void> {
    const p = this.find(at);
    const end = offset >= this.textOf(at).length;
    // A form field holds one piece of text: a new line goes inside it.
    const here = atoms(p, this.word).find((x) => x.run && x.from <= offset && offset <= x.to)?.run;
    for (let up = here?.parentElement; up && up !== p; up = up.parentElement) if (['sdtContent', 'fldSimple'].includes(up.localName)) return this.breakLine(at, offset);
    const heading = this.heading(at);
    const next = p.cloneNode(false) as Element;
    this.tape.record(undefined, () => {
      this.tape.touch(p);
      for (const a of Array.from(next.attributes)) if (/paraId|textId/.test(a.localName)) next.removeAttributeNode(a);
      const look = kid(p, 'pPr');
      if (look) next.append(clone(look));
      if (this.word) {
        // The section ends with the second of them now, and after a heading come ordinary words.
        kid(look, 'sectPr')?.remove();
        if (end && heading) kid(next, 'pPr/pStyle')?.remove();
        kid(next, 'pPr/pageBreakBefore')?.remove();
      }
      const tail = kid(p, 'endParaRPr');
      let from: Element | null = end ? null : this.cut(p, offset);
      // Out through any link it is inside, cutting that too.
      while (from?.parentElement && from.parentElement !== p) {
        const box: Element = from.parentElement;
        const other = box.cloneNode(false) as Element;
        moveOn(from, other);
        box.after(other);
        from = other;
      }
      if (from) moveOn(from, next);
      else next.append(this.newRun(p, heading ? null : atoms(p, this.word).filter((x) => x.run).pop()?.run ?? null));
      if (tail) (tail.parentElement === p ? next : p).append(clone(tail));
      this.tape.add(next, p.parentNode!, p.nextSibling);
    });
    const id = this.live.mark(next);
    this.paint(at);
    this.paint(id);
    this.caret = { at: id, offset: 0 };
    await this.refresh();
  }
  /** Enter over a selection: it goes, and the line is split there. */
  enter(at: string, from: number, to: number): Promise<void> {
    return this.tape.group(async () => {
      if (to > from) {
        const was = this.textOf(at);
        this.setWords(at, was.slice(0, from) + was.slice(to), true);
      }
      await this.split(at, from);
    });
  }
  /** Words from somewhere else, in place of the selection. Each line is a paragraph, and one Undo takes them all back. */
  paste(at: string, from: number, to: number, text: string): Promise<void> {
    return this.tape.group(async () => {
      const was = this.textOf(at);
      const [first = '', ...rest] = text.split('\n');
      this.setWords(at, was.slice(0, from) + first + was.slice(to), true);
      let offset = from + first.length;
      for (const line of rest) {
        await this.split(at, offset);
        const here = this.caret!;
        at = here.at;
        offset = (here.offset || 0) + line.length;
        const has = this.textOf(at);
        if (line) this.setWords(at, has.slice(0, here.offset) + line + has.slice(here.offset), true);
      }
      this.caret = { at, offset };
      await this.refresh();
    });
  }
  private heading(at: string): boolean {
    const b = this.view.kind === 'document' ? this.view.blocks.find((x) => x.at === at) : null;
    return b?.type === 'heading' || b?.type === 'subtitle';
  }
  async breakLine(at: string, from: number, to = from): Promise<void> {
    const was = this.textOf(at);
    this.setWords(at, `${was.slice(0, from)}\n${was.slice(to)}`, true);
    this.caret = { at, offset: from + 1 };
    await this.refresh();
  }

  /** Backspace at the start: these words join the line before. False when there is none to join. */
  async join(at: string): Promise<boolean> {
    const p = this.find(at);
    const before = p.previousElementSibling;
    if (before?.localName !== 'p' || kid(p, 'pPr/sectPr') || kid(before, 'pPr/sectPr') || all(before, 'br').some((b) => att(b, 'type') === 'page')) return false;
    const home = this.live.mark(before);
    const offset = this.textOf(home).length;
    this.tape.record(undefined, () => {
      this.tape.touch(before);
      this.tape.touch(p);
      const end = kid(before, 'endParaRPr');
      for (const c of Array.from(p.childNodes)) if (!['pPr', 'endParaRPr'].includes((c as Element).localName)) before.insertBefore(c, end);
      this.tape.drop(p);
    });
    this.paint(home);
    this.caret = { at: home, offset };
    await this.refresh();
    return true;
  }

  /** Bold, italic or underline over some letters; off again if all of them have it. */
  async format(at: string, from: number, to: number, look: Look): Promise<void> {
    if (to <= from) return;
    const p = this.find(at);
    this.tape.record(undefined, () => {
      this.tape.touch(p);
      this.cut(p, from);
      this.cut(p, to);
      const runs = [...new Set(atoms(p, this.word).filter((x) => x.run && x.words && x.from >= from && x.to <= to && x.to > x.from).map((x) => x.run!))];
      const has = (r: Element) => {
        const rp = kid(r, 'rPr');
        if (!this.word) return !['0', 'false', 'none', null].includes(att(rp, look));
        const on = kid(rp, look);
        return !!on && !['0', 'false', 'none'].includes(att(on, 'val') ?? '1');
      };
      const on = !runs.every(has);
      for (const r of runs) {
        let rp = kid(r, 'rPr');
        if (!rp) {
          rp = make(p, 'rPr');
          r.prepend(rp);
        }
        if (!this.word) {
          rp.setAttribute(look, look === 'u' ? (on ? 'sng' : 'none') : on ? '1' : '0');
          continue;
        }
        for (const k of [look, `${look}Cs`]) kid(rp, k)?.remove();
        const el = make(p, look);
        const val = look === 'u' ? (on ? 'single' : 'none') : on ? null : '0';
        if (val) el.setAttributeNS(p.namespaceURI, `${p.prefix ? `${p.prefix}:` : ''}val`, val);
        rp.insertBefore(el, kids(rp).find((x) => !RPR.includes(x.localName) || RPR.indexOf(x.localName) > RPR.indexOf(look)) ?? null);
      }
    });
    this.paint(at);
    this.caret = { at, offset: from, end: to };
    await this.refresh();
  }

  /** Move a slide one place, or with 0 take it out. */
  async slide(at: string, by: -1 | 0 | 1): Promise<void> {
    const id = this.find(at);
    const list = id.parentElement!;
    const here = kids(list, 'sldId');
    if (!by && here.length < 2) throw new Refused('A deck needs at least one slide.');
    const next = by ? here[here.indexOf(id) + by] : null;
    if (by && !next) return;
    this.tape.record(undefined, () => {
      const ref = by > 0 ? next!.nextSibling : next ?? null;
      // PowerPoint's sections name their slides: one that is gone must go from there too.
      if (!by) for (const x of all(id.ownerDocument.documentElement, 'sldId')) if (x !== id && x.getAttribute('id') === id.getAttribute('id')) this.tape.drop(x);
      this.tape.drop(id);
      if (by) this.tape.add(id, list, ref);
    });
    await this.refresh();
  }

  /** Type into cells. Everything that adds them up follows. */
  async setCells(sheet: string, list: CellChange[]): Promise<void> {
    if (!list.length) return;
    await this.inTurn(async () => {
      if (this.csv) this.tape.swap(this.csv.set(list));
      else await this.cells!.set(sheet, list);
      await this.refresh();
    });
  }

  // ── saving ────────────────────────────────────────────────────────────────
  async save(): Promise<Uint8Array> {
    clearTimeout(this.timer);
    await this.line;
    if (this.csv) return csvSave(this.csv);
    const out = new Map<string, string | null>();
    const write = (part: string, root: Element) => out.set(part, HEAD + new XMLSerializer().serializeToString(root));
    if (this.cells) await this.cells.save(write, (part) => out.set(part, null));
    for (const part of this.live.changed) if (!out.has(part)) write(part, this.live.roots.get(part)!);
    return pack(this.zip!, out);
  }
  /** What is there now has been saved. */
  kept() {
    this.tape.kept();
    this.tell();
  }
}
