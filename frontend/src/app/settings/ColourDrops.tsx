/* Settings > Appearance > Colour, where the app is poured or liquid: each palette is a drop, and the one that is picked is
 * the large one, with its light on what is round it. The same ten as the cards there are when it is flat
 * (views/SettingsView.tsx), and picking one does the same. They are painted on one canvas for all of them, behind ten
 * ordinary buttons, which keep their places: a drop grows inside its own room, so nothing under a finger moves. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from 'react';
import { getPalette, PALETTES, PnxCheck, pressedAt, usePalette, type PaletteName } from '@primnox/ui';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { Painted } from '../liquid/Painted';
import { towards } from '../liquid/shapes';

type Pen = CanvasRenderingContext2D;
const DROPS: { name: PaletteName; label: string }[] = [...PALETTES.map(({ name, label }) => ({ name, label })), { name: 'own', label: 'Your own' }];
/** What "Your own" is until it is the one in use: any colour at all. The same as on its card. */
const ANY = ['#e07faf', '#e0a85c', '#6cc183', '#3fb8ae', '#5ea2eb', '#b08af0', '#e07faf'];

/* How large a drop is, as a share of the room it has; and how much one that is pointed at rises to meet it. */
const LARGE: number = 0.44;
const SMALL: number = 0.215;
const POINTED: number = 0.245;
/** It goes past its size and back once, as liquid does, and is still after this long. */
const SETTLES = 1150;
/* The app's new colour spreads from where it was pressed (packages/ui pour.ts) and starts slowly: a drop that grew at once
   had finished before there was anything to see it by. */
const BEHIND = 170;
const HELD = 160;

const sizesOf = (picked: PaletteName, pointed: PaletteName | null) => DROPS.map((d) => (d.name === picked ? LARGE : d.name === pointed ? POINTED : SMALL));

/** An uneven round, each in its own way: `stir` is how much it is being moved, 0 at rest. */
function drop(pen: Pen, x: number, y: number, r: number, seed: number, stir: number, t: number) {
  pen.beginPath();
  for (let i = 0; i <= 72; i++) {
    const a = (i / 72) * Math.PI * 2;
    const far = r * (1 + 0.03 * Math.sin(2 * a + seed) + 0.022 * Math.sin(3 * a - seed * 1.7) + stir * Math.sin(2 * a + t * 15 + seed));
    pen.lineTo(x + Math.cos(a) * far, y + Math.sin(a) * far);
  }
  pen.closePath();
}

/** Light from above and to the left, as on the drop everywhere else. Liquid has it too, under its gloss (engine.ts polish()):
 *  the gloss alone rises only at an edge, and made a button of anything this small. */
function shade(pen: Pen, x: number, y: number, r: number, light: string, deep: string) {
  const lit = pen.createRadialGradient(x - r * 0.3, y - r * 0.4, 0, x - r * 0.3, y - r * 0.4, r * 1.05);
  lit.addColorStop(0, `${towards(light, '#FFFFFF', 0.75)}FA`);
  lit.addColorStop(0.16, `${light}E0`);
  lit.addColorStop(1, `${light}00`);
  pen.fillStyle = lit;
  pen.fill();
  const under = pen.createRadialGradient(x - r * 0.3, y - r * 0.4, r * 0.75, x - r * 0.3, y - r * 0.4, r * 1.6);
  under.addColorStop(0, `${deep}00`);
  under.addColorStop(1, `${deep}B8`);
  pen.fillStyle = under;
  pen.fill();
}

export function ColourDrops({ onOwn }: { /** A colour from the system's picker. */ onOwn: (hex: string) => void }) {
  const { palette, setPalette, own } = usePalette();
  // As the app has it, and not as it was picked: black would be a hole in the page, and is not what anything turns.
  const mine = palette === 'own' ? getPalette('own').main : null;
  const [pointed, setPointed] = useState<PaletteName | null>(null);
  const [moving, setMoving] = useState(false);
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const picker = useRef<HTMLInputElement>(null);
  const held = useRef(0);

  /* Each goes from the size it has now, wherever the last change had got to, so one picked half way through another
     turns round and nothing jumps. */
  const sizes = useRef({ from: sizesOf(palette, null), to: sizesOf(palette, null), since: -Infinity });
  const sizeNow = (i: number, now: number) => {
    const { from, to, since } = sizes.current;
    const t = Math.max(0, now - since) / 1000;
    if (t * 1000 > SETTLES) return to[i];
    return to[i] + (from[i] - to[i]) * Math.exp(-5.5 * t) * Math.cos(7 * t);
  };
  useLayoutEffect(() => {
    const to = sizesOf(palette, pointed);
    if (to.every((v, i) => v === sizes.current.to[i])) return;
    const now = performance.now();
    if (prefersReducedMotion()) {
      sizes.current = { from: to, to, since: -Infinity };
      return;
    }
    const from = to.map((_, i) => sizeNow(i, now));
    sizes.current = { from, to, since: now + (document.documentElement.dataset.pnxPour === undefined ? 0 : BEHIND) };
    setMoving(true);
  }, [palette, pointed]);
  // By the clock, and not when it has come to rest: Painted gives up part of the way on a computer that draws it slowly.
  useEffect(() => {
    if (!moving) return undefined;
    const t = window.setTimeout(() => {
      sizes.current = { ...sizes.current, from: sizes.current.to };
      setMoving(false);
    }, SETTLES + BEHIND);
    return () => window.clearTimeout(t);
  }, [moving, palette, pointed]);
  useEffect(() => () => window.clearTimeout(held.current), []);

  const paint = useCallback((pen: Pen) => {
    const now = performance.now();
    buttons.current.forEach((b, i) => {
      const room = b?.firstElementChild as HTMLElement | null | undefined;
      if (!b || !room?.offsetHeight) return;
      const name = DROPS[i].name;
      const r = room.offsetHeight * sizeNow(i, now);
      const [x, y] = [b.offsetLeft + b.offsetWidth / 2, b.offsetTop + room.offsetTop + room.offsetHeight / 2];
      const t = Math.max(0, now - sizes.current.since) / 1000;
      const { from, to } = sizes.current;
      drop(pen, x, y, r, i * 1.9 + 0.6, from[i] === to[i] || t * 1000 > SETTLES ? 0 : 0.05 * Math.min(1, t * 8) * Math.exp(-4 * t), Math.min(t, 9));
      if (name === 'own' && !mine) {
        // Where a canvas has no such thing, it is one colour after another across it.
        const all = typeof pen.createConicGradient === 'function' ? pen.createConicGradient(0, x, y) : pen.createLinearGradient(x - r, y, x + r, y);
        ANY.forEach((c, k) => all.addColorStop(k / (ANY.length - 1), c));
        pen.fillStyle = all;
        pen.fill();
        shade(pen, x, y, r, '#FFFFFF', '#0c0c14');
        return;
      }
      const p = getPalette(name);
      pen.fillStyle = p.main;
      pen.fill();
      shade(pen, x, y, r, p.light, p.deep);
    });
  }, [palette, mine, pointed]); // eslint-disable-line react-hooks/exhaustive-deps -- another palette, or another size of one, is another drawing

  const press = (name: PaletteName) => (e: MouseEvent<HTMLButtonElement>) => {
    setPalette(name, pressedAt(e));
    // Chosen before: a press goes back to it, and the picker opens to change it.
    if (name === 'own') picker.current?.click();
  };
  /* A group of choices is one stop for Tab, and the arrows go through them, picking as they go. */
  const keys = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const last = DROPS.length - 1;
    const next = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: last }[e.key];
    if (next === undefined || e.ctrlKey || e.metaKey || e.altKey) return;
    e.preventDefault();
    const at = (next + DROPS.length) % DROPS.length;
    const to = buttons.current[at];
    to?.focus();
    const pick = () => to && setPalette(DROPS[at].name, pressedAt({ clientX: 0, clientY: 0, detail: 0, currentTarget: to }));
    window.clearTimeout(held.current);
    // Held down, only the one it stops at: the whole app changes colour each time.
    if (e.repeat) held.current = window.setTimeout(pick, HELD);
    else pick();
  };

  return (
    <div className="pnx-swatches-room">
      <div className="pnx-swatches" role="radiogroup" aria-label="Colour">
        <Painted paint={paint} live={moving} depth={14} />
        {DROPS.map(({ name, label }, i) => (
          <button
            key={name}
            ref={(el) => { buttons.current[i] = el; }}
            type="button"
            role="radio"
            aria-checked={palette === name}
            aria-label={name === 'own' ? `${label}. Opens a colour picker.` : undefined}
            tabIndex={palette === name ? 0 : -1}
            className="pnx-swatch"
            style={{ '--drop': getPalette(name).main } as CSSProperties}
            onClick={press(name)}
            onKeyDown={(e) => keys(e, i)}
            onPointerEnter={(e) => e.pointerType === 'mouse' && setPointed(name)}
            onPointerLeave={() => setPointed((p) => (p === name ? null : p))}
          >
            <span className="pnx-swatch-room" />
            <span className="pnx-swatch-name">
              {label}
              {palette === name && <PnxCheck fontSize={16} className="pnx-pop" />}
            </span>
          </button>
        ))}
        {/* The system's own picker opens beside what it belongs to, so it is laid over its drop; the drop is what is pressed. */}
        <input ref={picker} type="color" className="pnx-swatch-picker" tabIndex={-1} aria-hidden="true" value={own.toLowerCase()} onChange={(e) => onOwn(e.target.value)} />
      </div>
    </div>
  );
}
