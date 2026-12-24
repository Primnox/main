/* Files in Poured and Liquid: they stand on a shelf as pictures of what is in them, and you flip through. The one in the
 * middle faces you, with its name large under it and what can be done with it. The list (views/LibraryView.tsx) is one
 * press away, and is what a flat app has.
 *
 * It is one list box: Tab gets to it, the arrows, Home, End and Page Up and Down go through it, Enter opens. A press on
 * one at the side brings it to the middle, a press on the middle one opens it, and it can be pushed along by hand. */
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react';
import { PnxAdd } from '@primnox/ui';
import { useElementWidth, useWindowWidth } from '../useWidth';
import { FilePicture } from './FilePicture';
import { Flip, inPage, spot } from './flip';
import type { ShelfItem } from './shelfItems';

/** From here on there is a slider under it as well: sixty files are a long way by hand. */
const MANY = 9;
/** A press that moves less than this is a press. */
const STILL = 6;

/** The place before the first: not one of the files, and moved along with them. */
const ADD = '+';

export function FilesShelf({ items, onOpen, onAdd, actions }: { onAdd: () => void; items: ShelfItem[]; onOpen: (item: ShelfItem) => void; /** What can be done with the one in the middle, beside opening it. */ actions: (item: ShelfItem) => ReactNode }) {
  const id = useId();
  const stage = useRef<HTMLDivElement>(null);
  const measured = useElementWidth(stage);
  const wide = Number.isFinite(measured) ? measured : 900;
  useWindowWidth(); // The height is the window's: asked again when that changes.
  const w = Math.round(Math.max(150, Math.min(300, wide * 0.58, (window.innerHeight * 0.42) / 1.2)));
  const h = Math.round(w * 1.2);
  const reach = Math.max(1, Math.min(5, Math.floor((wide / 2 - w * 1.04) / (w * 0.27)) + 1));

  const [mid, setMid] = useState(0);
  const [resting, setResting] = useState(true);
  const els = useRef(new Map<string, HTMLElement>());
  const size = useRef({ w, reach });
  size.current = { w, reach };
  const latest = useRef({ items, mid });
  latest.current = { items, mid };

  const draw = useCallback((f: Flip) => {
    const { items: all } = latest.current;
    for (const [key, el] of els.current) {
      const i = Number(el.dataset.at);
      if (key !== ADD && all[i]?.key !== key) continue;
      const gap = f.hole > 0 && i >= f.to ? f.hole : f.hole < 0 && i <= f.to ? f.hole : 0;
      const s = spot(i - f.pos + gap, size.current.w, size.current.reach);
      el.style.transform = `translate3d(${s.x.toFixed(1)}px, 0, ${s.z.toFixed(1)}px) rotateY(${s.turn.toFixed(2)}deg)`;
      el.style.opacity = s.seen.toFixed(3);
      el.style.visibility = s.seen ? 'visible' : 'hidden';
      el.style.zIndex = String(s.over);
      if (key !== ADD) (el.lastElementChild as HTMLElement).style.opacity = s.shade.toFixed(3);
    }
    const now = Math.max(0, Math.min(all.length - 1, Math.round(f.pos)));
    if (now !== latest.current.mid) setMid(now);
  }, []);
  const [flip] = useState(() => new Flip(draw, () => setResting(true)));
  flip.count = items.length;
  useEffect(() => () => flip.stop(), [flip]);

  /* What is in the middle stays there when others come and go: searched for, uploaded, deleted. */
  const was = useRef<{ keys: string[]; key: string | undefined }>({ keys: items.map((i) => i.key), key: items[0]?.key });
  useLayoutEffect(() => {
    const keys = items.map((i) => i.key);
    const before = was.current;
    if (keys.length !== before.keys.length || keys.some((k, i) => k !== before.keys[i])) {
      const at = before.key === undefined ? -1 : keys.indexOf(before.key);
      const old = before.keys.indexOf(before.key ?? '');
      const last = keys.length - 1;
      if (at >= 0) {
        if (at !== old) flip.shift(at - old);
        // Something new in front: it is what the person just put there.
        if (keys.length === before.keys.length + 1 && at === old + 1 && old === 0) flip.go(0);
      } else if (keys.length === before.keys.length - 1 && old >= 0) {
        // The middle one was taken out: the next one comes into its place.
        flip.jump(Math.min(old, last));
        flip.close(old > last ? -1 : 1);
      } else flip.jump(Math.max(0, Math.min(last, 0)));
    }
    was.current = { keys, key: items[Math.min(items.length - 1, Math.max(0, Math.round(flip.to)))]?.key };
    draw(flip);
  });

  const go = (to: number) => {
    const at = Math.max(0, Math.min(items.length - 1, to));
    if (at === flip.to) return;
    setResting(false);
    flip.go(at);
    was.current.key = items[at]?.key;
  };
  const open = (i = Math.round(flip.to)) => items[i] && onOpen(items[i]);

  const keys = (e: KeyboardEvent) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const at = Math.round(flip.to);
    const to = { ArrowRight: at + 1, ArrowDown: at + 1, ArrowLeft: at - 1, ArrowUp: at - 1, PageDown: at + 5, PageUp: at - 5, Home: 0, End: items.length - 1 }[e.key];
    if (to !== undefined) { e.preventDefault(); go(to); }
    else if ((e.key === 'Enter' || e.key === ' ') && !e.repeat) { e.preventDefault(); open(); }
  };

  /* Pushed along by hand. */
  const hand = useRef<{ id: number; x: number; y: number; on: boolean; marks: [number, number][] } | null>(null);
  const pushed = useRef(false);
  const down = (e: PointerEvent) => {
    pushed.current = false;
    if (e.button !== 0 || items.length < 2) return;
    hand.current = { id: e.pointerId, x: e.clientX, y: e.clientY, on: false, marks: [[e.timeStamp, e.clientX]] };
  };
  const move = (e: PointerEvent) => {
    const it = hand.current;
    if (!it || it.id !== e.pointerId) return;
    const by = e.clientX - it.x;
    if (!it.on) {
      if (Math.abs(by) < STILL || Math.abs(by) < Math.abs(e.clientY - it.y)) return;
      it.on = pushed.current = true;
      stage.current?.setPointerCapture?.(e.pointerId);
      setResting(false);
      flip.take();
    }
    it.marks = [...it.marks.filter(([t]) => e.timeStamp - t < 90), [e.timeStamp, e.clientX]];
    flip.follow(-by / (size.current.w * 0.5));
  };
  const up = (e: PointerEvent) => {
    const it = hand.current;
    hand.current = null;
    if (!it?.on) return;
    const [t, x] = it.marks[0];
    const speed = e.timeStamp - t > 8 ? (e.clientX - x) / (e.timeStamp - t) * 1000 : 0;
    was.current.key = items[flip.let(-speed / (size.current.w * 0.5))]?.key;
  };
  /* Two fingers sideways on a touchpad. Not passive, or the window went back a page as well. */
  useEffect(() => {
    const el = stage.current;
    if (!el) return undefined;
    let sum = 0;
    let last = 0;
    const wheel = (e: WheelEvent) => {
      const by = e.shiftKey && !e.deltaX ? e.deltaY : e.deltaX;
      if (Math.abs(by) <= Math.abs(e.shiftKey ? 0 : e.deltaY)) return;
      e.preventDefault();
      if (e.timeStamp - last > 200) sum = 0;
      last = e.timeStamp;
      sum += by;
      const steps = Math.trunc(sum / 60);
      if (steps) { sum -= steps * 60; goNow.current(Math.round(flip.to) + steps); }
    };
    el.addEventListener('wheel', wheel, { passive: false });
    return () => el.removeEventListener('wheel', wheel);
  }, [flip]);
  const goNow = useRef(go);
  goNow.current = go;

  const at = Math.min(items.length - 1, mid);
  const one = items[at];
  const [from, to] = inPage(at, Math.round(flip.to), reach, items.length);
  const shown = useMemo(() => items.slice(from, to + 1), [items, from, to]);
  if (!one) return null;
  const nameOf = (i: number) => `${id}-${items[i].key}`;
  return (
    <div className="pnx-files-shelf" style={{ '--w': `${w}px`, '--h': `${h}px`, '--by': w / 400 } as CSSProperties}>
      <div
        ref={stage}
        className="pnx-files-stage"
        role="listbox"
        aria-label="Files"
        aria-orientation="horizontal"
        aria-activedescendant={nameOf(at)}
        tabIndex={0}
        onKeyDown={keys}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
      >
        {from < reach && (
          // Upload, above, is the one that is read out and got to with Tab.
          <div ref={(el) => { if (el) els.current.set(ADD, el); else els.current.delete(ADD); }} data-at={-1} className="pnx-files-at pnx-files-add" aria-hidden="true" onClick={() => { if (!pushed.current) onAdd(); }}>
            <PnxAdd />Add a file
          </div>
        )}
        {shown.map((item, n) => {
          const i = from + n;
          return (
            <div
              key={item.key}
              ref={(el) => { if (el) els.current.set(item.key, el); else els.current.delete(item.key); }}
              id={nameOf(i)}
              data-at={i}
              className="pnx-files-at"
              role="option"
              aria-selected={i === at}
              aria-label={`${item.name}, ${item.about}`}
              aria-setsize={items.length}
              aria-posinset={i + 1}
              onClick={() => { if (!pushed.current) (i === Math.round(flip.to) ? open(i) : go(i)); }}
            >
              <FilePicture item={item} ready={resting || Math.abs(i - at) < 1} turn={0} w={w} h={h} />
              <div className="pnx-files-shade" aria-hidden="true" />
            </div>
          );
        })}
      </div>
      <div className="pnx-files-about">
        <h2 dir="auto" title={one.name}>{one.title}</h2>
        <p>{one.about}</p>
        <div className="pnx-files-do">
          <button type="button" className="pnx-files-open" onClick={() => open(at)}>Open</button>
          {actions(one)}
        </div>
        {items.length >= MANY && (
          <label className="pnx-files-far">
            <input type="range" min={0} max={items.length - 1} value={at} aria-label="Go through your files" aria-valuetext={`${at + 1} of ${items.length}, ${one.name}`} onChange={(e) => go(Number(e.target.value))} />
            <span aria-hidden="true">{`${(at + 1).toLocaleString()} of ${items.length.toLocaleString()}`}</span>
          </label>
        )}
      </div>
    </div>
  );
}
