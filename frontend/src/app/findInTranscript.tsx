import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';
import { Button, Caption1, Input, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxChevronDown16, PnxChevronUp16, PnxDismiss16, PnxSearch16 } from '@primnox/ui';
import { keyHint } from './shortcuts';
import { isComposing } from '../lib/keys';
import { reveal } from './useFold';

/* Find in the conversation (tracker 1.18): Ctrl+F over the Chat or Code
 * transcript, in the app itself, so it works the same in the desktop window
 * as in a browser and never finds text in the sidebar or the composer.
 *
 * Matches are painted with the CSS Custom Highlight API, which marks ranges
 * without touching the transcript's DOM: a reply still streaming in, or React
 * re-rendering a turn, is never disturbed. Where that API is missing, the
 * current match is still scrolled to and selected.
 *
 * Text is matched across inline marks ("hello **world**" is found by
 * "hello world"), never across separate paragraphs or blocks. Only what is
 * shown is searched: folded code and hidden panes are not.
 */

/* Room kept clear above (the find bar) and below (the jump button) a match. */
const FIND_TOP = 56;
const FIND_BOTTOM = 88;

/** Past this many, the count says "1000+" and no more are marked. */
export const MAX_MATCHES = 1000;

const BLOCK = 'p,li,pre,div,h1,h2,h3,h4,h5,h6,td,th,blockquote,section,article,table,tr,ul,ol,details,summary,figure';
const SKIP = 'script,style,textarea,input,select,button,[contenteditable="true"],[data-find-skip]';

/* Hidden by the page (not by being scrolled away). */
function shown(el: Element): boolean {
  const ce = el as Element & { checkVisibility?: (o?: object) => boolean };
  if (typeof ce.checkVisibility === 'function') return ce.checkVisibility({ visibilityProperty: true });
  return !el.closest('[hidden],[aria-hidden="true"],[style*="display: none"],[style*="display:none"]');
}

/** Lowercase that keeps every index where it was (some letters, like "İ",
 *  grow when lowercased; those stay as they are). */
export function foldCase(s: string): string {
  let out = '';
  for (const ch of s) {
    const l = ch.toLocaleLowerCase();
    out += l.length === ch.length ? l : ch;
  }
  return out;
}

/** Every place `query` appears under `root`, as Ranges, in reading order. */
export function findRanges(root: Node, query: string, limit = MAX_MATCHES + 1): Range[] {
  const q = foldCase(query);
  if (!q.trim()) return [];
  const doc = root.ownerDocument ?? (root as Document);
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(n) {
      const el = n.parentElement;
      if (!el || !n.nodeValue) return NodeFilter.FILTER_REJECT;
      if (el.closest(SKIP) || !shown(el)) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    },
  });
  /* One string per block; each piece remembers which text node it came from. */
  const out: Range[] = [];
  let text = '';
  let pieces: { node: Text; at: number }[] = [];
  let block: Element | null = null;
  const flush = () => {
    if (!text) return;
    const hay = foldCase(text);
    let i = hay.indexOf(q);
    while (i >= 0 && out.length < limit) {
      const r = doc.createRange();
      const where = (pos: number, end: boolean) => {
        let k = pieces.length - 1;
        while (k > 0 && (end ? pieces[k].at >= pos : pieces[k].at > pos)) k--;
        return { node: pieces[k].node, off: pos - pieces[k].at };
      };
      const a = where(i, false);
      const b = where(i + q.length, true);
      r.setStart(a.node, a.off);
      r.setEnd(b.node, b.off);
      out.push(r);
      i = hay.indexOf(q, i + Math.max(1, q.length));
    }
    text = '';
    pieces = [];
  };
  for (let n = walker.nextNode() as Text | null; n && out.length < limit; n = walker.nextNode() as Text | null) {
    const b = n.parentElement?.closest(BLOCK) ?? null;
    if (b !== block) {
      flush();
      block = b;
    }
    pieces.push({ node: n, at: text.length });
    text += n.nodeValue ?? '';
  }
  flush();
  return out;
}

type HighlightRegistry = { set: (name: string, h: unknown) => void; delete: (name: string) => void };
const registry = (): HighlightRegistry | null =>
  typeof CSS !== 'undefined' && (CSS as unknown as { highlights?: HighlightRegistry }).highlights && typeof (window as unknown as { Highlight?: unknown }).Highlight === 'function'
    ? (CSS as unknown as { highlights: HighlightRegistry }).highlights
    : null;

function paint(all: Range[], current: Range | null) {
  const reg = registry();
  if (!reg) return;
  const H = (window as unknown as { Highlight: new (...r: Range[]) => unknown }).Highlight;
  reg.set('pnx-find', new H(...all));
  if (current) reg.set('pnx-find-current', new H(current));
  else reg.delete('pnx-find-current');
}

function unpaint() {
  const reg = registry();
  reg?.delete('pnx-find');
  reg?.delete('pnx-find-current');
}

const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/** Is this Ctrl+F (⌘F) for us? Not inside a terminal, not under a dialog. */
export function isFindKey(e: { key: string; code?: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; shiftKey: boolean; target: EventTarget | null }, mac = /Mac/.test(navigator.platform)): boolean {
  const mod = mac ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey;
  if (!mod || e.altKey || e.shiftKey) return false;
  if (!(e.code === 'KeyF' || e.key.toLowerCase() === 'f')) return false;
  const t = e.target as HTMLElement | null;
  if (t?.closest?.('.xterm')) return false; // the shell's own Ctrl+F
  return true;
}

const useStyles = makeStyles({
  dock: { position: 'relative', height: 0, zIndex: 3 },
  bar: {
    position: 'absolute',
    top: tokens.spacingVerticalS,
    right: tokens.spacingHorizontalL,
    display: 'flex',
    alignItems: 'center',
    gap: '2px',
    padding: `2px ${tokens.spacingHorizontalXS} 2px ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    boxShadow: tokens.shadow16,
  },
  input: { width: '200px' },
  count: { minWidth: '64px', textAlign: 'center', color: tokens.colorNeutralForeground3, whiteSpace: 'nowrap' },
  none: { color: tokens.colorPaletteRedForeground1 },
});

const OPEN_FIND = 'primnox:find';
/** Open the find bar of the transcript on screen: a phone has no Ctrl+F. With `words`, it
 *  looks for them straight away. False when no transcript was there to answer. */
export const openFind = (words?: string) => !window.dispatchEvent(new CustomEvent(OPEN_FIND, { detail: words, cancelable: true }));

/** Open it once the chat being opened has arrived (a search result's words). */
export function findWhenShown(words: string, waitMs = 4000) {
  const until = Date.now() + waitMs;
  const go = () => {
    if (!openFind(words) && Date.now() < until) window.setTimeout(go, 80);
  };
  window.setTimeout(go, 0);
}

/** The find bar for one transcript. Render it just before the scroller. */
export function FindBar({ scroller, onMove }: { scroller: RefObject<HTMLElement>; /** About to scroll to a match. */ onMove?: () => void }) {
  const moving = useRef(onMove);
  moving.current = onMove;
  const s = useStyles();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [count, setCount] = useState(0);
  const [index, setIndex] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const ranges = useRef<Range[]>([]);
  const back = useRef<HTMLElement | null>(null);
  const indexRef = useRef(0);
  const aim = useRef<{ top: number; at: number } | null>(null);
  indexRef.current = index;

  const show = useCallback((i: number, scroll: boolean) => {
    const all = ranges.current;
    const cur = all[i] ?? null;
    paint(all.slice(0, MAX_MATCHES), cur);
    if (!cur || !scroll) return;
    reveal(cur.startContainer);
    const box = scroller.current;
    const rect = cur.getBoundingClientRect?.();
    if (box && rect && (rect.width || rect.height)) {
      /* Judged from where a smooth scroll still under way will stop, not from
         where it is this frame: otherwise a match that is on screen mid-scroll
         is left behind once it ends (typing scrolls, then Enter). */
      const now = box.scrollTop;
      const rest = aim.current && Date.now() - aim.current.at < 900 ? aim.current.top : now;
      const y = rect.top - box.getBoundingClientRect().top + now - rest;
      if (y < FIND_TOP || y > box.clientHeight - FIND_BOTTOM) {
        const max = Math.max(0, box.scrollHeight - box.clientHeight);
        const goal = Math.max(0, Math.min(max, rest + y - box.clientHeight / 3));
        aim.current = { top: goal, at: Date.now() };
        moving.current?.();
        box.scrollTo({ top: goal, behavior: reduced() ? 'auto' : 'smooth' });
      }
    }
    if (!registry()) {
      /* No highlights: select the match so it shows. */
      const sel = window.getSelection();
      sel?.removeAllRanges();
      sel?.addRange(cur);
    }
  }, [scroller]);

  /* Search again: on typing, and when the transcript changes under us. */
  const run = useCallback((keepNear: boolean) => {
    const box = scroller.current;
    const found = box && query ? findRanges(box, query) : [];
    // The first match turned up late (a long chat's older messages arrive after it opens).
    const late = keepNear && !ranges.current.length && found.length > 0;
    ranges.current = found;
    setCount(found.length);
    const i = keepNear ? Math.min(indexRef.current, Math.max(0, found.length - 1)) : 0;
    setIndex(i);
    show(i, !keepNear || late);
  }, [query, scroller, show]);

  useEffect(() => {
    if (open) run(false);
  }, [open, query, run]);

  useEffect(() => {
    const box = scroller.current;
    if (!open || !box || typeof MutationObserver === 'undefined') return undefined;
    let t: number | undefined;
    const mo = new MutationObserver(() => {
      window.clearTimeout(t);
      t = window.setTimeout(() => run(true), 150);
    });
    mo.observe(box, { childList: true, subtree: true, characterData: true });
    return () => {
      window.clearTimeout(t);
      mo.disconnect();
    };
  }, [open, run, scroller]);

  useEffect(() => {
    const openIt = (e: Event) => {
      if (!scroller.current?.getClientRects().length) return;
      e.preventDefault(); // taken
      const words = (e as CustomEvent<string | undefined>).detail;
      if (words) setQuery(words);
      setOpen(true);
      // After the menu that asked has closed and given focus back.
      window.setTimeout(() => input.current?.focus(), 60);
    };
    window.addEventListener(OPEN_FIND, openIt);
    return () => window.removeEventListener(OPEN_FIND, openIt);
  }, [scroller]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const box = scroller.current;
      if (!box || !box.getClientRects().length || e.defaultPrevented) return;
      if (document.querySelector('[role="dialog"][aria-modal="true"], [role="alertdialog"]')) return;
      if (!isFindKey(e)) return;
      e.preventDefault(); // and the webview's own find bar stays shut
      if (!open) back.current = document.activeElement as HTMLElement | null;
      setOpen(true);
      requestAnimationFrame(() => {
        input.current?.focus();
        input.current?.select();
      });
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, scroller]);

  useEffect(() => () => unpaint(), []);

  const close = () => {
    setOpen(false);
    unpaint();
    ranges.current = [];
    const to = back.current;
    back.current = null;
    if (to && to.isConnected) to.focus();
  };

  const step = (dir: 1 | -1) => {
    const n = ranges.current.length;
    if (!n) return;
    const i = (index + dir + n) % n;
    setIndex(i);
    show(i, true);
  };

  if (!open) return null;
  const many = count > MAX_MATCHES;
  const label = !query ? '' : count === 0 ? 'No matches' : `${index + 1} of ${many ? `${MAX_MATCHES}+` : count}`;
  return (
    <div className={s.dock} data-find-skip>
      <div className={mergeClasses(s.bar, 'pnx-pop')} role="search" aria-label="Find in this conversation">
        <Input
          ref={input}
          size="small"
          appearance="underline"
          className={s.input}
          contentBefore={<PnxSearch16 />}
          placeholder="Find in this conversation"
          aria-label="Find in this conversation"
          value={query}
          onChange={(_, d) => setQuery(d.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !isComposing(e)) {
              e.preventDefault();
              step(e.shiftKey ? -1 : 1);
            } else if (e.key === 'Escape') {
              e.preventDefault();
              e.stopPropagation();
              close();
            }
          }}
        />
        <Caption1 className={mergeClasses(s.count, query && count === 0 && s.none)} role="status">
          {label}
        </Caption1>
        <Tooltip content={`Previous (${keyHint(['Shift', 'Enter'])})`} relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxChevronUp16 />} disabled={count === 0} onClick={() => step(-1)} />
        </Tooltip>
        <Tooltip content="Next (Enter)" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxChevronDown16 />} disabled={count === 0} onClick={() => step(1)} />
        </Tooltip>
        <Tooltip content="Close (Esc)" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxDismiss16 />} onClick={close} />
        </Tooltip>
      </div>
    </div>
  );
}
