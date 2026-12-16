import { useEffect, useRef, useState, type RefObject } from 'react';
import { Button, Caption1, SearchBox, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { PnxChevronDown, PnxChevronUp } from '@primnox/ui';

const useStyles = makeStyles({
  // With no room left beside the other buttons it goes to a line of its own.
  root: { display: 'flex', alignItems: 'center', gap: '2px', flex: '0 0 auto', marginLeft: 'auto', maxWidth: '100%' },
  box: { width: 'clamp(124px, 34vw, 190px)', minWidth: 0 },
  count: { minWidth: '44px', textAlign: 'center', color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' },
});

/** Find, the same in every viewer: how many, which one this is, Enter for the next and Shift+Enter back. */
export function FindBox({ label, value, onChange, count, at, onStep, inputRef }: { label: string; value: string; onChange: (v: string) => void; count: number; at: number; onStep: (by: 1 | -1) => void; inputRef?: RefObject<HTMLInputElement> }) {
  const s = useStyles();
  const on = !!value.trim();
  return (
    <div className={s.root}>
      <SearchBox
        size="small"
        className={s.box}
        placeholder="Find"
        aria-label={label}
        value={value}
        onChange={(_, d) => onChange(d.value)}
        input={{ ref: inputRef }}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' || !count) return;
          e.preventDefault();
          onStep(e.shiftKey ? -1 : 1);
        }}
      />
      {on && <Caption1 role="status" className={s.count}>{count ? `${at + 1} of ${count}` : 'None'}</Caption1>}
      {on && count > 1 && (
        <>
          <Tooltip content="Previous match" relationship="label"><Button appearance="subtle" size="small" icon={<PnxChevronUp />} onClick={() => onStep(-1)} /></Tooltip>
          <Tooltip content="Next match" relationship="label"><Button appearance="subtle" size="small" icon={<PnxChevronDown />} onClick={() => onStep(1)} /></Tooltip>
        </>
      )}
    </div>
  );
}

/** Ctrl+F inside a viewer goes to its own box: the browser's can't see what isn't drawn yet. */
export const findKey = (e: React.KeyboardEvent, box: RefObject<HTMLInputElement>) => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.key.toLowerCase() !== 'f' || !box.current) return;
  e.preventDefault();
  e.stopPropagation();
  box.current.focus();
  box.current.select();
};

/** Every place `needle` is in `root`, as ranges, also where its letters are split between styles. */
export function rangesOf(root: Node, needle: string, most = 2000): Range[] {
  const want = needle.trim().toLowerCase();
  const out: Range[] = [];
  if (!want) return out;
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes: { n: Text; from: number }[] = [];
  let all = '';
  let block: Element | null = null;
  for (let n = walk.nextNode() as Text | null; n; n = walk.nextNode() as Text | null) {
    const own = n.parentElement?.closest('p,h1,h2,h3,h4,h5,td,th,li,blockquote,[role="listitem"],[data-block]') ?? null;
    // Words in two paragraphs are never one match.
    if (own !== block) all += '\n';
    block = own;
    nodes.push({ n, from: all.length });
    // Some capitals grow when lowered; a letter that does is left as it is so places still line up.
    all += n.data.replace(/[^]/g, (c) => (c.toLowerCase().length === 1 ? c.toLowerCase() : c));
  }
  let k = 0;
  for (let i = all.indexOf(want); i >= 0 && out.length < most; i = all.indexOf(want, i + want.length)) {
    while (k + 1 < nodes.length && nodes[k + 1]!.from <= i) k++;
    let e = k;
    while (e + 1 < nodes.length && nodes[e + 1]!.from < i + want.length) e++;
    const r = document.createRange();
    r.setStart(nodes[k]!.n, i - nodes[k]!.from);
    r.setEnd(nodes[e]!.n, i + want.length - nodes[e]!.from);
    out.push(r);
  }
  return out;
}

type Marks = { set: (name: string, h: unknown) => void; delete: (name: string) => void };
const marks = (): { make: new (...r: Range[]) => unknown; all: Marks } | null => {
  const w = window as unknown as { Highlight?: new (...r: Range[]) => unknown; CSS?: { highlights?: Marks } };
  return w.Highlight && w.CSS?.highlights ? { make: w.Highlight, all: w.CSS.highlights } : null;
};

/** Colour ranges without touching the page they are in (viewer.css). Older browsers only scroll to them. */
export function mark(ranges: Range[], now?: Range): void {
  const m = marks();
  if (!m) return;
  m.all.set('pnx-found', new m.make(...ranges));
  if (now) m.all.set('pnx-found-now', new m.make(now));
  else m.all.delete('pnx-found-now');
}
export function unmark(): void {
  marks()?.all.delete('pnx-found');
  marks()?.all.delete('pnx-found-now');
}

/** Find in a page that is all there: marks every match and brings the current one into view. */
export function useFind(root: RefObject<HTMLElement>, ready: unknown) {
  const [find, setFind] = useState('');
  const [at, setAt] = useState(0);
  const [count, setCount] = useState(0);
  const found = useRef<Range[]>([]);
  useEffect(() => {
    found.current = root.current ? rangesOf(root.current, find) : [];
    setCount(found.current.length);
    setAt(0);
    return unmark;
  }, [find, ready, root]);
  useEffect(() => {
    const now = found.current[at];
    mark(found.current, now);
    if (now) now.startContainer.parentElement?.scrollIntoView?.({ block: 'center', inline: 'nearest' });
  }, [at, count, find]);
  const step = (by: 1 | -1) => count && setAt((n) => (n + by + count) % count);
  return { find, setFind, at, count, step };
}
