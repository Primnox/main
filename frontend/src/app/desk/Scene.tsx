/* What a place looks like before anything is in it. One drawing a place, in the hand of the desk's
 * tiles (DeskArt.tsx): ink on solid colour, faint lines behind, and one heavy line that draws itself.
 * Pointed at, each does one small thing its place is for (ink.tsx): the pen writes on, a day is picked. */
import type { ReactNode } from 'react';
import { COLOURS } from './colours';
import { give, inked } from './ink';

const [TEAL, PERI, BONE, AMBER, CLAY] = COLOURS;
const faint = { strokeWidth: 2, opacity: 0.28 };
const bold = { className: 'pnx-draw', pathLength: 1, strokeWidth: 8, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
const solid = { fill: 'currentColor', stroke: 'none' };

const SCENES = {
  /* Sheets settling on a pile. */
  files: [BONE, <>
    <rect x="96" y="70" width="170" height="210" rx="18" transform="rotate(-12 181 175)" {...faint} {...give({ by: '-12px 5px' })} />
    <rect x="132" y="62" width="170" height="210" rx="18" transform="rotate(-4 217 167)" {...faint} {...give({ by: '-6px 2px' })} />
    <path d="M186 56h104l52 52v140a20 20 0 0 1-20 20H186a20 20 0 0 1-20-20V76a20 20 0 0 1 20-20z" {...bold} />
    <path d="M290 56v32a20 20 0 0 0 20 20h32z" {...solid} />
    <path d="M200 152h104M200 186h104M200 220h62" strokeWidth="5" strokeLinecap="round" opacity="0.5" />
  </>],
  /* A page, a chart and a shape: the things a chat can make. */
  made: [CLAY, <>
    <rect x="70" y="70" width="180" height="130" rx="20" {...faint} />
    <rect x="100" y="96" width="180" height="130" rx="20" {...faint} />
    <rect x="130" y="122" width="190" height="136" rx="22" {...bold} />
    <circle cx="180" cy="176" r="22" {...solid} {...give({ by: '0 -8px' })} />
    <path d="M216 226l34-44 24 26 18-16" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
    <path d="M348 66v52M322 92h52" strokeWidth="8" strokeLinecap="round" {...give({ turn: '90deg', from: '348px 92px' })} />
  </>],
  /* A pen at the end of the line it is writing. */
  notes: [AMBER, <>
    <path d="M60 120h280M60 164h280M60 208h280M60 252h280" {...faint} />
    <path d="M64 208c26-60 46-60 44-18s24 34 40 2 32-34 34-4 22 26 36 4 22-18 36-12" {...bold} />
    <path d="M254 180l8-34 78-96a15 15 0 0 1 23 19l-78 96z" {...solid} {...give({ by: '12px -3px', turn: '4deg', from: '254px 180px' })} />
  </>],
  /* Three folders, one open. */
  projects: [TEAL, <>
    <path d="M86 104h64l20 24h130a16 16 0 0 1 16 16" {...faint} />
    <path d="M70 130h64l20 24h150" {...faint} />
    <path d="M92 250V118a18 18 0 0 1 18-18h52a18 18 0 0 1 14 7l14 19h106a18 18 0 0 1 18 18v12" {...bold} />
    <path d="M100 262a12 12 0 0 1-11-16l30-80a16 16 0 0 1 15-10h209a12 12 0 0 1 11 16l-30 80a16 16 0 0 1-15 10z" {...solid} {...give({ by: '5px 9px' })} />
  </>],
  /* The month, with one day that matters. */
  calendar: [AMBER, <>
    {[0, 1, 2, 3].map((r) => [0, 1, 2, 3, 4].map((c) => (r === 2 && c === 3 ? null : <rect key={`${r}${c}`} x={92 + c * 46} y={96 + r * 44} width="34" height="32" rx="9" {...faint} />)))}
    <rect x="224" y="178" width="46" height="44" rx="13" {...solid} {...give({ grow: '1.16', from: '247px 200px' })} />
    <path d="M247 244a44 44 0 1 1 44-44" transform="rotate(-20 247 200)" {...bold} />
  </>],
  /* A drop, and what it leaves on the water (memory is the drop: icons/FAMILY.md). */
  memory: [PERI, <>
    <ellipse cx="200" cy="238" rx="150" ry="34" {...faint} {...give({ grow: '1.09', from: '200px 238px', after: 160 })} />
    <ellipse cx="200" cy="238" rx="104" ry="23" {...faint} {...give({ grow: '1.12', from: '200px 238px', after: 80 })} />
    <ellipse cx="200" cy="238" rx="58" ry="13" strokeWidth="2" opacity="0.5" {...give({ grow: '1.2', from: '200px 238px' })} />
    <path d="M200 44c34 46 54 74 54 102a54 54 0 0 1-108 0c0-28 20-56 54-102z" {...bold} />
    <path d="M176 146a26 26 0 0 0 22 28" strokeWidth="7" strokeLinecap="round" />
  </>],
  /* A path with its steps. */
  lessons: [TEAL, <>
    <path d="M52 264h296M52 222h296M52 180h296M52 138h296" {...faint} />
    <path d="M60 256c60 0 40-58 96-58s40-60 92-60 34-58 80-66" {...bold} />
    <circle cx="60" cy="256" r="13" {...solid} /><circle cx="156" cy="198" r="13" {...solid} /><circle cx="248" cy="138" r="13" {...solid} />
    <path d="M328 78V28l44 15-44 17" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" fill="currentColor" {...give({ turn: '7deg', from: '328px 78px' })} />
  </>],
  /* A magnifier over rows that do not match. */
  nothing: [BONE, <>
    <path d="M60 92h120M60 132h86M60 172h104M60 212h70M60 252h130" strokeWidth="10" strokeLinecap="round" opacity="0.16" />
    <g {...give({ by: '-16px 8px' })}>
      <circle cx="236" cy="140" r="74" {...bold} />
      <path d="M290 196l54 56" strokeWidth="18" strokeLinecap="round" />
      <circle cx="214" cy="132" r="7" {...solid} /><circle cx="258" cy="132" r="7" {...solid} />
      <path d="M214 168q22-14 44 0" strokeWidth="6" strokeLinecap="round" />
    </g>
  </>],
  /* Things joined to the things they are about. */
  graph: [PERI, <>
    <path d="M200 156L92 88M200 156l108-74M200 156l-78 92M200 156l104 78M92 88l30 160M308 82l-4 152" {...faint} />
    <path d="M92 88l108 68 104 78" {...bold} />
    <circle cx="200" cy="156" r="27" {...solid} {...give({ grow: '1.18', from: '200px 156px' })} /><circle cx="92" cy="88" r="15" {...solid} /><circle cx="308" cy="82" r="12" {...solid} /><circle cx="122" cy="248" r="12" {...solid} /><circle cx="304" cy="234" r="17" {...solid} />
  </>],
  /* A plug short of its socket. */
  offline: [CLAY, <>
    <path d="M30 206c40 0 30-60 72-60h40" {...bold} />
    {/* Towards the socket, and still short of it: nothing has connected. */}
    <g {...give({ by: '16px 0' })}>
      <path d="M142 112h30a34 34 0 0 1 0 68h-30z" {...solid} />
      <path d="M208 132h26M208 160h26" strokeWidth="9" strokeLinecap="round" />
    </g>
    <path d="M300 112h-14a34 34 0 0 0 0 68h14zM300 146h70" strokeWidth="8" strokeLinejoin="round" strokeLinecap="round" />
    <path d="M244 84l10-28M262 92l24-20M240 208l-2 30M258 200l20 22" {...faint} />
  </>],
} satisfies Record<string, [string, ReactNode]>;

export type SceneName = keyof typeof SCENES;
export const SCENE_NAMES = Object.keys(SCENES) as SceneName[];
export const sceneColour = (name: SceneName): string => SCENES[name][0];

export function Scene({ name, className }: { name: SceneName; className?: string }) {
  return (
    <svg className={className} viewBox="20 10 370 290" fill="none" stroke="currentColor" aria-hidden="true">
      {inked(SCENES[name][1])}
    </svg>
  );
}
