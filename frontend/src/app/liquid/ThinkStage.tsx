/* The drop while a reply is being made, large, reaching out to what it is using: the web, your files, what it
 * remembers. Only what is really happening: with no tool at work it floats, and a thread goes out when one starts.
 * What it says is on the line below (WorkLine.tsx), which is all there is where things are flat. */
import { useEffect, useRef, useState } from 'react';
import { getPalette, usePalette, useThemeMode } from '@primnox/ui';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { useElementWidth } from '../useWidth';
import { useAppStyle } from '../appStyle';
import { COLOURS } from '../desk/colours';
import { canPour, thinking, type Reach } from './engine';

export type Used = { key: string; words: string; done: boolean };

const HEIGHT = 236;
/* To the left, then up and down on the right: how far from the middle, as a share of the width, and in pixels. */
const PLACES = [{ x: -0.32, y: -14, r: 27 }, { x: 0.3, y: -56, r: 24 }, { x: 0.33, y: 54, r: 21 }];
const HUES = [COLOURS[3], COLOURS[4], COLOURS[0]];
/** A reply that starts at once needs no stage. */
const SOON = 500;
const FRAME = 1000 / 40;

/** "Searching the web for “rust async”" as a name and what for. */
export const twoLines = (words: string): [string, string] => {
  const at = words.search(/ for “|: | “/);
  return at < 0 ? [words, ''] : [words.slice(0, at).replace(/:$/, ''), words.slice(at).replace(/^ for |^: |^ /, '')];
};

export function ThinkStage({ used }: { used: Used[] }) {
  const style = useAppStyle();
  const [ready, setReady] = useState(false);
  const [able, setAble] = useState(true);
  useEffect(() => {
    const t = window.setTimeout(() => setReady(true), SOON);
    return () => window.clearTimeout(t);
  }, []);
  if (style === 'flat' || !ready || !able || prefersReducedMotion() || !canPour()) return null;
  return <Stage lit={style === 'liquid'} used={used.slice(-3)} from={Math.max(0, used.length - 3)} onUnable={() => setAble(false)} />;
}

function Stage({ lit, used, from, onUnable }: { lit: boolean; used: Used[]; from: number; onUnable: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  const wide = useElementWidth(box);
  const width = Number.isFinite(wide) ? Math.round(wide) : 0;
  const canvas = useRef<HTMLCanvasElement>(null);
  const day = useThemeMode().effectiveMode === 'light';
  const { palette } = usePalette();
  const brand = getPalette(palette).main;
  // Each keeps its place and its colour for as long as it is there: the fourth takes the first one's.
  const at = used.map((u, i) => ({ ...u, slot: (from + i) % 3 }));
  const latest = useRef(at);
  latest.current = at;
  const reached = useRef([0, 0, 0]);
  const unable = useRef(onUnable);
  unable.current = onUnable;
  useEffect(() => {
    const to = canvas.current;
    if (!to || width < 120) return undefined;
    let frame = 0;
    let last = 0;
    let late = 0;
    const began = performance.now();
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (now - last < FRAME - 2) return;
      const dt = Math.min(0.1, (now - (last || now)) / 1000);
      last = now;
      const reaches: Reach[] = PLACES.map((p, i) => {
        const on = latest.current.some((u) => u.slot === i);
        reached.current[i] = Math.max(0, Math.min(1, reached.current[i] + (on ? dt : -dt) * 1.9));
        return { x: p.x * width, y: p.y, r: width < 480 ? p.r * 0.8 : p.r, k: reached.current[i], colour: HUES[i] };
      });
      const drew = performance.now();
      const ok = thinking(to, { w: width, h: HEIGHT, r: (width < 480 ? 50 : 62) * Math.min(1, 0.4 + (now - began) / 700), t: now / 1000, brand, lit, day, reaches });
      // Three frames in a row that a person would see come late: this computer has better things to do.
      late = performance.now() - drew > 90 ? late + 1 : 0;
      if (!ok || late > 2) unable.current();
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [width, brand, lit, day]);
  return (
    <div ref={box} className="pnx-think" style={{ height: HEIGHT }} aria-hidden="true">
      <canvas ref={canvas} />
      {at.map((u) => {
        const p = PLACES[u.slot];
        const [name, what] = twoLines(u.words);
        const left = p.x < 0;
        const near = width < 620;
        return (
          <span
            key={u.key}
            data-side={near ? 'under' : left ? 'left' : 'right'}
            style={near
              ? { left: `calc(50% + ${p.x * width}px)`, top: HEIGHT / 2 + p.y + p.r + 6 }
              : left
                ? { right: `calc(50% + ${-p.x * width + p.r + 12}px)`, top: HEIGHT / 2 + p.y }
                : { left: `calc(50% + ${p.x * width + p.r + 12}px)`, top: HEIGHT / 2 + p.y }}
          >
            <b>{name}</b>
            {what && !near && <i>{what}</i>}
          </span>
        );
      })}
    </div>
  );
}
