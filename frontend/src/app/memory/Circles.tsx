/* What Primnox knows, as circles round you, in Poured and Liquid: one for each person, place and thing in your life, as
 * large as there is known about it, and in the middle what is only about you. The one that is picked is joined to you,
 * and what is in it stands beside it, large. The picture is only drawn; every circle is a button over it, and they are
 * tabs: arrows go from one to the next. */
import { useCallback, useEffect, useId, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react';
import { Button } from '@fluentui/react-components';
import { getPalette, usePalette, useThemeMode } from '@primnox/ui';
import type { MemoryRow as Row } from '../../lib/crs';
import { prefersReducedMotion, scrollBehavior } from '../../lib/motionPrefs';
import { INK } from '../desk/colours';
import { lightness } from '../cardColours';
import { Painted, type Paint } from '../liquid/Painted';
import { TileSkin } from '../liquid/Skin';
import { ball, neck, type Ball } from '../liquid/shapes';
import { TEXT_SCALE, useTextSize } from '../textSize';
import { useElementWidth } from '../useWidth';
import { around, coloursOf, inOrder, kindsOf, roomFor, YOU } from './around';
import { MemoryRow, type RowDeeds } from './MemoryRow';

/** So many are read at a glance; a press brings more. */
const FIRST = 6;
const MORE = 30;
/** A skin is one picture, and one taller than this can't be drawn: the panel is then its plain colour. */
const TALLEST = 2000;
/** How long the liquid takes to reach a circle, in ms. */
const REACHES = 460;

const things = (n: number) => `${n} ${n === 1 ? 'thing' : 'things'}`;

export function Circles({ rows, total, deeds, paused }: { rows: Row[]; /** How many there are in all: only the newest 500 are sent. */ total?: number; deeds: RowDeeds; paused: boolean }) {
  const id = useId();
  const stage = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const wide = useElementWidth(stage);
  const w = Number.isFinite(wide) ? Math.floor(wide) : 540;
  const scale = TEXT_SCALE[useTextSize()[0]];
  const { palette } = usePalette();
  const brand = getPalette(palette).main;
  const day = useThemeMode().effectiveMode === 'light';
  const [picked, setPicked] = useState<string | null>(null);
  const [limit, setLimit] = useState(FIRST);
  const [tall, setTall] = useState(false);
  const was = useRef<string[]>([]);
  const { you, rest } = useMemo(() => kindsOf(rows), [rows]);
  const kinds = useMemo(() => inOrder(rest, roomFor(w), was.current), [rest, w]);
  useEffect(() => { was.current = kinds.flatMap((k) => (k.parts ?? [k]).map((p) => p.key)); }, [kinds]);
  const colours = useMemo(() => coloursOf(kinds.map((k) => k.label), brand), [kinds, brand]);
  const at = useMemo(() => around(kinds, w, scale), [kinds, w, scale]);
  // One that has gone in with the small ones is found there; one with nothing left in it stays open, and says so.
  const all = [you, ...kinds];
  const found = picked === null ? (kinds.length ? 1 : 0) : all.findIndex((k) => k.key === picked || k.parts?.some((p) => p.key === picked));
  const kind = all[found];
  const last = useRef({ colour: brand, label: '' });
  if (kind) last.current = { colour: found ? colours[found - 1] : brand, label: kind.label };
  const { colour, label } = last.current;

  // The liquid goes out to the one that is picked, and comes back from the one that was.
  const [moving, setMoving] = useState(false);
  const since = useRef({ at: -REACHES, from: 0 });
  const paint = useCallback<Paint>((pen) => {
    const k = Math.min(1, Math.max(0, (performance.now() - since.current.at) / REACHES));
    const out = 1 - (1 - k) ** 3;
    const thin = Math.min(34, at.you.r * 0.7);
    const arm = (i: number, far: number) => {
      const to = at.balls[i];
      if (!to || far <= 0.02) return;
      const tip: Ball = { x: at.you.x + (to.x - at.you.x) * far, y: at.you.y + (to.y - at.you.y) * far, r: at.you.r * 0.34 + (to.r - at.you.r * 0.34) * far ** 4 };
      neck(pen, at.you, tip, [brand, colours[i]], thin * (0.35 + 0.65 * far));
      if (far < 1) ball(pen, tip, colours[i]);
    };
    if (k < 1 && since.current.from !== found) arm(since.current.from - 1, 1 - out);
    arm(found - 1, out);
    at.balls.forEach((b, i) => ball(pen, b, colours[i]));
    ball(pen, at.you, brand);
  }, [at, brand, colours, found]);
  useEffect(() => {
    if (!moving) return undefined;
    const t = window.setTimeout(() => setMoving(false), REACHES + 40);
    return () => window.clearTimeout(t);
  }, [moving, found]);

  useEffect(() => {
    const el = panel.current;
    if (!el) return undefined;
    const sized = new ResizeObserver(() => setTall(el.offsetHeight > TALLEST));
    sized.observe(el);
    return () => sized.disconnect();
  }, []);

  const pick = (i: number) => {
    if (i !== found && !prefersReducedMotion()) {
      since.current = { at: performance.now(), from: Math.max(0, found) };
      setMoving(true);
    }
    setPicked(all[i].key);
    setLimit(FIRST);
  };
  /** With the words under the circles, a press seemed to do nothing. */
  const pressed = (i: number) => {
    pick(i);
    requestAnimationFrame(() => {
      const head = panel.current?.querySelector('h2');
      if (head && head.getBoundingClientRect().bottom > window.innerHeight - 90) head.scrollIntoView({ block: 'center', behavior: scrollBehavior() });
    });
  };
  const keys = (e: KeyboardEvent<HTMLDivElement>) => {
    const from = Math.max(0, found);
    const to = { ArrowRight: from + 1, ArrowDown: from + 1, ArrowLeft: from - 1, ArrowUp: from - 1, Home: 0, End: all.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const next = (to + all.length) % all.length;
    pick(next);
    stage.current?.querySelectorAll<HTMLElement>('[role="tab"]')[next]?.focus();
  };

  const parts = kind ? (kind.parts ?? [kind]) : [];
  const here = parts.reduce((n, p) => n + p.rows.length, 0);
  const more = here - limit;
  let left = limit;
  const says = () => {
    if (!kind) return 'Nothing is kept here now. Press a circle to see the rest.';
    if (!kind.count) return 'Nothing is kept about only you yet. What you tell me about yourself goes here.';
    const n = `${things(kind.count)} I know`;
    if (kind.key === YOU) return `${n} about you`;
    // The organiser writes it as the person would: "my sister".
    const tie = kind.link?.replace(/^my\s+/i, 'your ');
    return tie ? `${tie[0].toUpperCase()}${tie.slice(1)} · ${n}` : n;
  };
  return (
    <div className="pnx-known" data-paused={paused || undefined}>
      <div ref={stage} className="pnx-known-stage" style={{ height: at.h, '--x': `${at.you.x}px`, '--y': `${at.you.y}px` } as CSSProperties} role="tablist" aria-label="What Primnox knows" onKeyDown={keys}>
        <svg className="pnx-known-rings" aria-hidden="true">
          {[1.9, 3.1, 4.4, 5.8].map((k) => <circle key={k} cx={at.you.x} cy={at.you.y} r={at.you.r * k} />)}
        </svg>
        <Painted paint={paint} live={moving} depth={18} />
        {all.map((k, i) => {
          const b = i ? at.balls[i - 1] : { ...at.you, size: Math.max(17, at.you.r * 0.4) };
          const own = i ? colours[i - 1] : brand;
          return (
            <button
              key={k.key}
              type="button"
              role="tab"
              id={`${id}-${k.key}`}
              aria-selected={i === found}
              aria-controls={`${id}-panel`}
              aria-label={`${k.label}, ${things(k.count)}`}
              tabIndex={i === Math.max(0, found) ? 0 : -1}
              className="pnx-known-ball"
              data-you={!i || undefined}
              data-pale={(day && lightness(own) > 0.6) || undefined}
              style={{ left: b.x - b.r, top: b.y - b.r, width: b.r * 2, height: b.r * 2, color: lightness(own) > 0.18 ? INK : '#fff' }}
              onClick={() => pressed(i)}
            >
              <b dir="auto" style={{ fontSize: b.size }}>{k.label}</b>
              <span>{k.count}</span>
            </button>
          );
        })}
      </div>
      <div ref={panel} id={`${id}-panel`} role="tabpanel" aria-label={label} className="pnx-known-panel" style={{ backgroundColor: colour, color: INK }}>
        {!tall && <TileSkin colour={colour} seed={3} />}
        <h2 dir="auto">{label}</h2>
        <p>{says()}</p>
        {parts.map((p) => {
          const show = p.rows.slice(0, Math.max(0, left));
          left -= show.length;
          return show.length > 0 && (
            <section key={p.key}>
              {kind?.parts && <h3 dir="auto">{p.label}</h3>}
              {show.map((m) => <MemoryRow key={m.id} m={m} deeds={deeds} inPanel />)}
            </section>
          );
        })}
        {more > 0 && <Button onClick={() => setLimit((n) => (more <= MORE ? here : n + MORE))}>{more <= MORE ? `Show the other ${more}` : `Show ${MORE} more`}</Button>}
        {(total ?? 0) > rows.length && <p>{`These are from the newest ${rows.length}. Search finds the older ones.`}</p>}
      </div>
    </div>
  );
}
