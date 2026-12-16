import { useEffect, useId, useRef, useState, useSyncExternalStore, type RefObject } from 'react';
import { mergeClasses } from '@fluentui/react-components';
import { prefersReducedMotion } from '../lib/motionPrefs';
import { DropBody, tappedOut } from './dropBody';
import { momentNow, onMoment, type Mood } from './dropMood';

/* The Primnox drop: the app's presence, on Home and where you sign in. It is soft (dropBody.ts):
 * it bulges towards you, dents when pressed, stretches when pulled until a piece comes off in
 * your hand, ripples when tapped, bursts when tapped too much, and drinks while you type
 * anywhere inside `root` (the whole window without one). Its mood is what Primnox is doing
 * (dropMood.ts). The same drop gathers and ripples in the loaders.
 *
 * Decorative: nothing is done by it, so it is hidden from screen readers and from Tab. With
 * reduced motion it is a still drop. */
const SIZE = 104;
const ROOM = 300;
const BEADS = 15;

export function Drop({
  root,
  mood = 'home',
  size = SIZE,
  body: shared,
  className,
}: {
  root?: RefObject<HTMLElement>;
  mood?: Mood;
  /** Its box, in pixels; it is drawn to fit. */
  size?: number;
  /** One body in two places, so it carries on when it moves between them. */
  body?: DropBody;
  className?: string;
}) {
  const [body] = useState(() => shared ?? new DropBody());
  const moment = useSyncExternalStore(onMoment, momentNow);
  const feeling = moment ?? mood;
  useEffect(() => body.feel(feeling), [body, feeling]);
  const wrap = useRef<HTMLDivElement>(null);
  const skin = useRef<SVGPathElement>(null);
  const shine = useRef<SVGRadialGradientElement>(null);
  const glow = useRef<HTMLSpanElement>(null);
  const drops = useRef<SVGGElement>(null);
  const goo = useRef<SVGGElement>(null);
  // useId gives ":r1:"; a colon in url(#…) is read as part of a URL scheme.
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, '');

  useEffect(() => {
    const area: HTMLElement | Document | null = root ? root.current : document;
    const el = wrap.current;
    const path = skin.current;
    if (!area || !el || !path) return undefined;
    const light = { x: -0.32, y: -0.44 };
    const circles = Array.from(drops.current?.children ?? []) as SVGCircleElement[];

    let melting: boolean | null = null;
    const draw = () => {
      path.setAttribute('d', body.path());
      // The melting is the dear part, and one drop alone has nothing to melt into.
      const melts = body.beads.length > 0 || body.moons.some((m) => m.r > 0.5);
      if (melts !== melting) {
        melting = melts;
        if (melts) goo.current?.setAttribute('filter', `url(#pnx-drop-goo-${id})`);
        else goo.current?.removeAttribute('filter');
      }
      circles.forEach((c, i) => {
        const b = i < 3 ? body.moons[i] : body.beads[i - 3];
        c.setAttribute('r', b ? b.r.toFixed(1) : '0');
        if (b) {
          c.setAttribute('cx', b.x.toFixed(1));
          c.setAttribute('cy', b.y.toFixed(1));
        }
      });
      shine.current?.setAttribute('cx', (body.at.x + light.x * 35).toFixed(1));
      shine.current?.setAttribute('cy', (body.at.y + light.y * 35).toFixed(1));
      if (glow.current && size === SIZE) {
        glow.current.style.translate = `${body.at.x.toFixed(1)}px ${body.at.y.toFixed(1)}px`;
        glow.current.style.opacity = (0.82 + 0.5 * body.heat).toFixed(2);
      }
    };
    if (prefersReducedMotion()) {
      draw();
      return undefined;
    }

    let frame = 0;
    let last = 0;
    let seen = true;
    const tick = (now: number) => {
      // Half the frames when it rests, and beside words, where it is small and the words need the time.
      if (last && now - last < 28 && (body.calm || (size < SIZE && !body.held))) {
        frame = requestAnimationFrame(tick);
        return;
      }
      const dt = last ? Math.min(0.05, (now - last) / 1000) : 0.016;
      last = now;
      body.step(dt);
      // The shine is the lamp above, drawn a little towards you.
      const p = body.pointer;
      const far = p ? Math.hypot(p.x, p.y) : 0;
      const k = 1 - Math.exp(-dt * 6);
      const reach = p && far ? Math.min(1, far / 90) * 0.3 : 0;
      light.x += (-0.32 + (p && far ? (p.x / far) * reach : 0) - light.x) * k;
      light.y += (-0.44 + (p && far ? (p.y / far) * reach : 0) - light.y) * k;
      draw();
      frame = requestAnimationFrame(tick);
    };
    const run = () => {
      cancelAnimationFrame(frame);
      last = 0;
      if (!document.hidden && seen) frame = requestAnimationFrame(tick);
    };

    /* From its resting middle, in its own units: it can be shown larger than it is (the sign-in). */
    const local = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      const s = r.width / SIZE || 1;
      return { x: (e.clientX - r.left - r.width / 2) / s, y: (e.clientY - r.top - r.height / 2) / s };
    };
    const taps: number[] = [];
    let from = { x: 0, y: 0 };
    const down = (e: PointerEvent) => {
      const p = local(e);
      if (e.button !== 0 || !body.has(p)) return;
      e.preventDefault(); // no text selected by a pull, and the message box keeps the keyboard
      path.setPointerCapture?.(e.pointerId);
      from = p;
      body.press(p);
      el.dataset.held = '';
    };
    const move = (e: PointerEvent) => {
      if (e.pointerType === 'touch' && !body.held) return;
      body.move(local(e));
    };
    const up = (e: PointerEvent) => {
      if (!body.held) return;
      delete el.dataset.held;
      const p = local(e);
      const tap = Math.hypot(p.x - from.x, p.y - from.y) < 6;
      body.release();
      if (e.pointerType === 'touch') body.move(null);
      if (!tap || e.type === 'pointercancel') return;
      body.ripple(p);
      if (tappedOut(taps, performance.now())) {
        taps.length = 0;
        body.burst();
      }
    };
    const away = () => !body.held && body.move(null);
    let typed = 0;
    const type = () => {
      const now = performance.now();
      if (now - typed < 130) return;
      typed = now;
      body.sip();
    };

    // Scrolled out of sight, it isn't drawn.
    const watch =
      typeof IntersectionObserver === 'undefined'
        ? null
        : new IntersectionObserver((all) => {
            const now = all[all.length - 1].isIntersecting;
            if (now === seen) return;
            seen = now;
            run();
          });
    watch?.observe(el);
    path.addEventListener('pointerdown', down);
    area.addEventListener('pointermove', move as EventListener, { passive: true });
    area.addEventListener('pointerleave', away);
    area.addEventListener('input', type);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', up);
    document.addEventListener('visibilitychange', run);
    run();
    return () => {
      cancelAnimationFrame(frame);
      watch?.disconnect();
      body.release();
      body.move(null);
      path.removeEventListener('pointerdown', down);
      area.removeEventListener('pointermove', move as EventListener);
      area.removeEventListener('pointerleave', away);
      area.removeEventListener('input', type);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', up);
      document.removeEventListener('visibilitychange', run);
    };
  }, [root, body, id, size]);

  const half = ROOM / 2;
  const wide = (ROOM * size) / SIZE;
  return (
    <div ref={wrap} className={mergeClasses('pnx-pdrop-wrap', className)} data-mood={feeling} style={size === SIZE ? undefined : { width: size, height: size, margin: 0 }} aria-hidden="true">
      <span ref={glow} className="pnx-pdrop-glow" />
      <svg className="pnx-pdrop" width={wide} height={wide} viewBox={`${-half} ${-half} ${ROOM} ${ROOM}`} focusable="false">
        <defs>
          <radialGradient ref={shine} id={`pnx-drop-skin-${id}`} gradientUnits="userSpaceOnUse" cx="-11" cy="-15" r="58">
            <stop offset="0" stopColor="#fff" />
            <stop offset="0.16" style={{ stopColor: 'var(--pnx-light, #c2c4ef)' }} />
            <stop offset="0.5" style={{ stopColor: 'var(--pnx-main, #8e95e1)' }} />
            <stop offset="1" style={{ stopColor: 'var(--pnx-deep, #676ca3)' }} />
          </radialGradient>
          <radialGradient id={`pnx-drop-bead-${id}`} cx="0.36" cy="0.28" r="0.85">
            <stop offset="0" style={{ stopColor: 'var(--pnx-light, #c2c4ef)' }} />
            <stop offset="0.45" style={{ stopColor: 'var(--pnx-main, #8e95e1)' }} />
            <stop offset="1" style={{ stopColor: 'var(--pnx-deep, #676ca3)' }} />
          </radialGradient>
          {/* Two drops that come close run together. The blur stays under the smallest drop's
              radius: any wider and it swallowed the small ones whole. */}
          <filter id={`pnx-drop-goo-${id}`} filterUnits="userSpaceOnUse" x={-half} y={-half} width={ROOM} height={ROOM} colorInterpolationFilters="sRGB">
            <feGaussianBlur in="SourceGraphic" stdDeviation="3.6" result="b" />
            <feColorMatrix in="b" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 22 -9" result="m" />
            <feComposite in="SourceGraphic" in2="m" operator="atop" />
          </filter>
        </defs>
        <g ref={goo} fill={`url(#pnx-drop-skin-${id})`}>
          {/* Under it, so one coming home sinks in. */}
          <g ref={drops} fill={`url(#pnx-drop-bead-${id})`}>
            {Array.from({ length: BEADS }, (_, i) => <circle key={i} r="0" />)}
          </g>
          <path ref={skin} className="skin" />
        </g>
      </svg>
    </div>
  );
}
