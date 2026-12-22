/* A picture of what a chat is about, for its tile: a plane for a trip, a moon for sleep, coins for a
 * bill. In the hand of the desk's other drawings (DeskArt.tsx, Scene.tsx): ink on the tile's colour,
 * faint lines behind, one heavy line that draws itself in, a few solid marks. Each does one small
 * thing its subject does when you point at it (ink.tsx): the plane climbs, steam rises, the moon tips. Set at the tile's foot,
 * to the right, where the words aren't.
 *
 * The model, which has read the chat, picks the one for its topic when it designs the tile (backend
 * chat/tiles.py MOTIFS). Nothing here guesses a topic from words. */
import type { ReactNode } from 'react';
import { give, inked } from './ink';

const faint = { strokeWidth: 3, opacity: 0.3 };
const bold = { className: 'pnx-draw', pathLength: 1, strokeWidth: 9, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
const mid = { strokeWidth: 6, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
const solid = { fill: 'currentColor', stroke: 'none' };

/* Each drawn in a 400 × 300 box. */
const MOTIFS = {
  /* A plane leaving a dotted way behind it. */
  travel: <>
    <path d="M30 250c60-10 90-60 150-80s110 10 150-40" {...faint} strokeDasharray="4 16" />
    <path d="M206 160l130-62c18-8 34 6 24 20l-70 52 14 76-18 8-40-62-52 26 2 30-14 6-14-40-38-22 8-12 30 6z" {...give({ by: '12px -9px' }, bold)} />
    <circle cx="60" cy="70" r="20" {...faint} /><circle cx="98" cy="60" r="28" {...faint} />
  </>,
  /* A moon among stars. */
  sleep: <>
    <path d="M250 40a110 110 0 1 0 100 150a90 90 0 1 1-100-150z" {...give({ turn: '-9deg', from: '250px 150px' }, bold)} />
    <path d="M90 70v28M76 84h28M120 190v20M110 200h20M330 60v22M319 71h22" {...mid} opacity="0.6" />
    <path d="M60 250h280" {...faint} />
  </>,
  /* A pile of coins and one standing. */
  money: <>
    <ellipse cx="150" cy="236" rx="90" ry="24" {...faint} /><ellipse cx="150" cy="206" rx="90" ry="24" {...faint} /><ellipse cx="150" cy="176" rx="90" ry="24" {...faint} />
    <g {...give({ turn: '14deg', by: '0 -7px', from: '290px 150px' })}>
      <circle cx="290" cy="150" r="76" {...bold} />
      <path d="M262 114h56M262 138h56M276 114c34 0 34 48 0 48h-12l46 48" {...mid} />
    </g>
  </>,
  /* Brackets round a cursor. */
  code: <>
    <path d="M60 70h280M60 110h200M60 230h240" {...faint} {...give({ by: '14px 0' })} />
    <path d="M140 110l-60 50 60 50M260 110l60 50-60 50M222 96l-44 128" {...bold} />
  </>,
  /* An open book. */
  study: <>
    <path d="M200 80c-40-26-100-30-150-18v170c50-12 110-8 150 18c40-26 100-30 150-18V62c-50-12-110-8-150 18z" {...bold} />
    <path d="M200 80v170" {...mid} />
    <path d="M80 104c30-6 60-4 90 8M80 140c30-6 60-4 90 8M230 112c30-12 60-14 90-8M230 148c30-12 60-14 90-8" {...faint} {...give({ by: '0 -8px' })} />
  </>,
  /* A bowl with steam rising. */
  food: <>
    <path d="M60 160h280c0 70-60 110-140 110S60 230 60 160z" {...bold} />
    <path d="M150 130c-20-24 20-38 0-62M200 130c-20-24 20-38 0-62M250 130c-20-24 20-38 0-62" {...mid} opacity="0.55" {...give({ by: '0 -14px', grow: '1 1.12', from: '200px 130px' })} />
    <path d="M40 160h320" {...faint} />
  </>,
  /* Two notes on a stave. */
  music: <>
    <path d="M40 100h320M40 130h320M40 160h320M40 190h320M40 220h320" {...faint} />
    <g {...give({ by: '0 -10px', turn: '3deg', from: '146px 222px' })}>
      <path d="M170 220V80l130-30v140" {...bold} />
      <ellipse cx="146" cy="222" rx="30" ry="22" {...solid} /><ellipse cx="276" cy="192" rx="30" ry="22" {...solid} />
    </g>
  </>,
  /* A heart and its beat. */
  health: <>
    <path d="M200 260c-90-60-140-100-140-150a60 60 0 0 1 140-30a60 60 0 0 1 140 30c0 50-50 90-140 150z" {...faint} {...give({ grow: '1.07', from: '200px 160px' })} />
    <path d="M30 170h110l26-60 36 120 30-90 18 30h120" {...bold} />
  </>,
  /* A dumbbell. */
  fitness: <>
    <g {...give({ by: '0 -14px' })}>
      <path d="M110 150h180" {...bold} />
      <rect x="60" y="90" width="44" height="120" rx="14" {...solid} /><rect x="296" y="90" width="44" height="120" rx="14" {...solid} />
      <rect x="30" y="112" width="24" height="76" rx="10" {...mid} /><rect x="346" y="112" width="24" height="76" rx="10" {...mid} />
    </g>
    <path d="M40 250h320" {...faint} />
  </>,
  /* A shopping bag. */
  shopping: <>
    <path d="M90 110h220l20 160H70z" {...bold} />
    <path d="M150 130V90a50 50 0 0 1 100 0v40" {...mid} {...give({ by: '0 -10px' })} />
    <circle cx="150" cy="140" r="9" {...solid} /><circle cx="250" cy="140" r="9" {...solid} />
  </>,
  /* The sun behind a cloud. */
  weather: <>
    <g {...give({ by: '8px -10px', turn: '20deg', from: '250px 110px' })}>
      <circle cx="250" cy="110" r="58" {...faint} />
      <path d="M250 22v24M330 110h24M312 48l18-18M188 48l-18-18" {...mid} opacity="0.55" />
    </g>
    <path d="M110 250h200a50 50 0 0 0 0-100a80 80 0 0 0-150 10a46 46 0 0 0-50 90z" {...bold} />
  </>,
  /* A pen at the end of its line. */
  writing: <>
    <path d="M40 110h300M40 160h300M40 210h300" {...faint} />
    <path d="M40 250c40-30 70 20 110-10s60-30 90 0" {...bold} />
    <g {...give({ by: '6px -4px', turn: '5deg', from: '240px 274px' })}>
      <path d="M250 236l96-140 28 20-96 140-38 18z" {...mid} />
      <path d="M346 96l12-18 28 20-12 18z" {...solid} />
    </g>
  </>,
  /* Slides on an easel, a chart on the front one. */
  slides: <>
    <rect x="96" y="40" width="250" height="160" rx="16" {...faint} {...give({ by: '14px -10px' })} />
    <rect x="66" y="64" width="250" height="160" rx="16" {...bold} />
    <path d="M110 190v-40M150 190v-70M190 190v-56M230 190v-96" {...mid} />
    <path d="M190 224l-40 60M190 224l40 60" {...mid} opacity="0.6" />
  </>,
  /* Two speech bubbles. */
  chat: <>
    <path d="M60 70h170a30 30 0 0 1 30 30v70a30 30 0 0 1-30 30H120l-40 36v-36H60a30 30 0 0 1-30-30v-70a30 30 0 0 1 30-30z" {...bold} />
    <path d="M290 130h40a30 30 0 0 1 30 30v60a30 30 0 0 1-30 30h-10v32l-34-32h-66a30 30 0 0 1-30-30v-10" {...faint} />
    {[100, 145, 190].map((x, i) => <circle key={x} cx={x} cy="135" r="11" {...solid} {...give({ by: '0 -9px', after: i * 70 })} />)}
  </>,
  /* A bulb, lit. */
  idea: <>
    <path d="M200 40a90 90 0 0 0-54 162c12 10 18 22 18 36h72c0-14 6-26 18-36A90 90 0 0 0 200 40z" {...bold} />
    <path d="M170 262h60M180 286h40" {...mid} />
    <path d="M200 0v14M80 60l-14-10M320 60l14-10M60 140H40M340 140h20" {...faint} {...give({ grow: '1.08', from: '200px 130px' })} />
  </>,
  /* A house with its door. */
  home: <>
    <path d="M60 150L200 40l140 110" {...bold} />
    <path d="M96 130v140h208V130" {...mid} />
    <rect x="176" y="190" width="48" height="80" rx="8" {...solid} {...give({ grow: '0.62 1', from: '176px 270px' })} />
    <path d="M30 270h340" {...faint} />
  </>,
  /* A game controller. */
  games: <>
    <path d="M110 100h180c50 0 80 50 80 110 0 40-40 56-70 20l-30-34H130l-30 34c-30 36-70 20-70-20 0-60 30-110 80-110z" {...bold} />
    <path d="M120 150v50M95 175h50" {...mid} />
    <circle cx="270" cy="160" r="12" {...solid} {...give({ grow: '1.35', from: '270px 160px' })} /><circle cx="300" cy="190" r="12" {...solid} {...give({ grow: '1.35', from: '300px 190px', after: 110 })} />
  </>,
  /* A briefcase. */
  work: <>
    <rect x="60" y="100" width="280" height="170" rx="22" {...bold} />
    <path d="M160 100V76a16 16 0 0 1 16-16h48a16 16 0 0 1 16 16v24" {...mid} {...give({ by: '0 -9px' })} />
    <path d="M60 170h280" {...faint} />
    <rect x="180" y="156" width="40" height="30" rx="6" {...solid} />
  </>,
  /* Two people, close. */
  people: <>
    <circle cx="150" cy="100" r="40" {...bold} />
    <path d="M70 260c0-60 36-100 80-100s80 40 80 100" {...bold} />
    <g {...give({ by: '-12px 0' })}>
      <circle cx="268" cy="116" r="32" {...faint} />
      <path d="M212 260c4-46 26-80 56-80s56 34 60 80" {...faint} />
    </g>
  </>,
} satisfies Record<string, ReactNode>;

export type MotifName = keyof typeof MOTIFS;
export const MOTIF_NAMES = Object.keys(MOTIFS) as MotifName[];

export function Motif({ name, className }: { name: MotifName; className?: string }) {
  return (
    <svg className={className} viewBox="0 0 400 300" fill="none" stroke="currentColor" aria-hidden="true">
      {inked(MOTIFS[name])}
    </svg>
  );
}
