import { createContext, useContext, useLayoutEffect, useRef, type CSSProperties } from 'react';
import type { OfficeEdit } from '../../web/office/edit';

/** The file open for editing, for the paragraphs the viewers draw. Null while a file is only read. */
export const Editing = createContext<OfficeEdit | null>(null);

type Piece = { t?: string };
/** The selection in a paragraph, as letters from its start. */
export type Picked = { at: string; from: number; to: number };

/* The browser types into the page and the file follows, letter by letter. A <br> of ours says
   which kind it is: data-n is a line break in the words, data-end only holds an empty line open. */
function words(n: Node): string {
  if (n.nodeType === Node.TEXT_NODE) return (n as Text).data;
  if (n instanceof HTMLBRElement) return n.dataset.n === undefined ? '' : '\n';
  return Array.from(n.childNodes).map(words).join('');
}

function offsetOf(el: HTMLElement, node: Node, at: number): number {
  const r = document.createRange();
  r.setStart(el, 0);
  r.setEnd(node, at);
  return words(r.cloneContents()).length;
}

/** Where the selection is, if it is in a paragraph being edited. */
export function pickedIn(root: HTMLElement | null): Picked | null {
  const s = window.getSelection();
  if (!s?.rangeCount) return null;
  const r = s.getRangeAt(0);
  const el = (r.startContainer instanceof Element ? r.startContainer : r.startContainer.parentElement)?.closest<HTMLElement>('[data-edit]');
  if (!el || !root?.contains(el) || !el.contains(r.endContainer)) return null;
  return { at: el.dataset.edit!, from: offsetOf(el, r.startContainer, r.startOffset), to: offsetOf(el, r.endContainer, r.endOffset) };
}

function placeCaret(el: HTMLElement, from: number, to = from) {
  const spot = (want: number): [Node, number] => {
    let left = want;
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let last: [Node, number] = [el, 0];
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (n instanceof Text) {
        if (left <= n.data.length) return [n, left];
        left -= n.data.length;
        last = [n, n.data.length];
      } else if (n instanceof HTMLBRElement) {
        const i = Array.from(n.parentNode!.childNodes).indexOf(n);
        if (left === 0) return [n.parentNode!, i];
        if (n.dataset.n !== undefined) left--;
        last = [n.parentNode!, i + 1];
      }
    }
    return last;
  };
  const r = document.createRange();
  r.setStart(...spot(from));
  r.setEnd(...spot(to));
  const s = window.getSelection();
  s?.removeAllRanges();
  s?.addRange(r);
}

function draw(el: HTMLElement, runs: Piece[], look: (r: never) => CSSProperties) {
  const out: Node[] = [];
  let all = '';
  for (const r of runs) {
    const span = document.createElement('span');
    Object.assign(span.style, Object.fromEntries(Object.entries(look(r as never)).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)])));
    (r.t ?? '').split('\n').forEach((line, i) => {
      if (i) {
        const br = document.createElement('br');
        br.dataset.n = '';
        span.append(br);
      }
      if (line) span.append(line);
    });
    all += r.t ?? '';
    if (span.childNodes.length) out.push(span);
  }
  if (!all || all.endsWith('\n')) {
    const br = document.createElement('br');
    br.dataset.end = '';
    out.push(br);
  }
  el.replaceChildren(...out);
}

const nextTo = (el: HTMLElement, by: -1 | 1): HTMLElement | undefined => {
  const all = Array.from(el.closest('[data-editing]')?.querySelectorAll<HTMLElement>('[data-edit]') ?? []);
  return all[all.indexOf(el) + by];
};

/** One paragraph of a Word file or a slide, to type in. */
export function EditText<R extends Piece>({ at, runs, look, inline = false, label }: { at: string; runs: R[]; look: (r: R) => CSSProperties; inline?: boolean; label: string }) {
  const edit = useContext(Editing)!;
  const ref = useRef<HTMLSpanElement>(null);
  const drawn = useRef(-1);
  const composing = useRef(false);

  // Every time: the page is only drawn over when the file says something it doesn't.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || composing.current) return;
    const stamp = edit.paints.get(at) ?? 0;
    if (stamp !== drawn.current) {
      draw(el, runs, look as (r: never) => CSSProperties);
      drawn.current = stamp;
    }
    if (edit.caret?.at === at) {
      const { offset, end } = edit.caret;
      edit.caret = null;
      el.focus({ preventScroll: true });
      placeCaret(el, offset, end);
      el.scrollIntoView?.({ block: 'nearest' });
    }
  });

  // The browser's own events: React's stand-in for beforeinput doesn't say what kind it is.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const sel = (): [number, number] => {
      const p = pickedIn(el.parentElement);
      const n = words(el).length;
      return p ? [p.from, p.to] : [n, n];
    };
    const before = (e: InputEvent) => {
      if (composing.current) return;
      const [from, to] = sel();
      const kind = e.inputType;
      const take = (go: () => unknown) => {
        e.preventDefault();
        void go();
      };
      if (kind === 'insertParagraph') take(() => edit.enter(at, from, to));
      else if (kind === 'insertLineBreak') take(() => edit.breakLine(at, from, to));
      else if (/^history/.test(kind)) take(() => (kind === 'historyUndo' ? edit.undo() : edit.redo()));
      else if (/^format/.test(kind)) {
        const l = ({ formatBold: 'b', formatItalic: 'i', formatUnderline: 'u' } as const)[kind as 'formatBold'];
        take(() => l && edit.format(at, from, to, l));
      } else if (/^delete.*Backward$/.test(kind) && from === 0 && to === 0) take(() => edit.join(at));
      else if (/^delete.*Forward$/.test(kind) && from === to && from === words(el).length) {
        const next = nextTo(el, 1)?.dataset.edit;
        take(() => next && edit.join(next));
      } else if (kind === 'insertFromDrop') e.preventDefault();
    };
    const commit = () => {
      if (!composing.current) edit.setWords(at, words(el));
    };
    // Letters built up in steps (Hindi, Japanese, a phone's keyboard) are left alone until they are whole.
    const begin = () => { composing.current = true; };
    const end = () => {
      composing.current = false;
      commit();
    };
    const paste = (e: ClipboardEvent) => {
      e.preventDefault();
      const text = e.clipboardData?.getData('text/plain').replace(/\r\n?/g, '\n').replace(/\n$/, '') ?? '';
      if (text) void edit.paste(at, ...sel(), text);
    };
    const keys = (e: KeyboardEvent) => {
      if (e.isComposing) return;
      if (e.key === 'Escape') {
        el.blur();
        e.stopPropagation();
        return;
      }
      // Safari says nothing of a Backspace with nothing before it in the box.
      if (e.key === 'Backspace' || e.key === 'Delete') {
        const [from, to] = sel();
        const back = e.key === 'Backspace';
        if (from !== to || from !== (back ? 0 : words(el).length)) return;
        const which = back ? at : nextTo(el, 1)?.dataset.edit;
        e.preventDefault();
        if (which) void edit.join(which);
        return;
      }
      // Each paragraph is its own box to the browser; the arrows go on into the next one.
      const by = ({ ArrowUp: -1, ArrowDown: 1, ArrowLeft: -1, ArrowRight: 1 } as Record<string, -1 | 1>)[e.key];
      if (!by || e.shiftKey || e.ctrlKey || e.metaKey || e.altKey) return;
      const [from, to] = sel();
      const n = words(el).length;
      const s = window.getSelection();
      const here = s?.rangeCount ? s.getRangeAt(0).getClientRects()[0] : undefined;
      const box = el.getBoundingClientRect();
      const edge = /Left|Right/.test(e.key)
        ? from === to && (by < 0 ? from === 0 : to === n)
        : !here || (by < 0 ? here.top - box.top < here.height * 0.7 : box.bottom - here.bottom < here.height * 0.7);
      const next = edge ? nextTo(el, by) : undefined;
      if (!next) return;
      e.preventDefault();
      next.focus();
      const len = words(next).length;
      placeCaret(next, /Left|Right/.test(e.key) ? (by < 0 ? len : 0) : Math.min(from, len));
    };
    el.addEventListener('beforeinput', before);
    el.addEventListener('input', commit);
    el.addEventListener('compositionstart', begin);
    el.addEventListener('compositionend', end);
    el.addEventListener('paste', paste);
    el.addEventListener('keydown', keys);
    return () => {
      el.removeEventListener('beforeinput', before);
      el.removeEventListener('input', commit);
      el.removeEventListener('compositionstart', begin);
      el.removeEventListener('compositionend', end);
      el.removeEventListener('paste', paste);
      el.removeEventListener('keydown', keys);
    };
  }, [at, edit]);

  return (
    <span
      ref={ref}
      data-edit={at}
      className="pnx-edit-text"
      contentEditable
      suppressContentEditableWarning
      role="textbox"
      aria-multiline="true"
      aria-label={label}
      tabIndex={0}
      spellCheck
      style={{ display: inline ? 'inline' : 'block', whiteSpace: 'pre-wrap' }}
    />
  );
}
