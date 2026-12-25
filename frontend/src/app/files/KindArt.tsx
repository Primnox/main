/* What kind of file it is, drawn: for one with no picture of its own. In the hand of the desk's other drawings
 * (desk/Motif.tsx): ink on the tile's colour, faint lines behind, one heavy line that draws itself in. */
import type { ReactNode } from 'react';
import { give, inked } from '../desk/ink';
import { Motif } from '../desk/Motif';
import type { ArtName } from './shelfItems';

const faint = { strokeWidth: 3, opacity: 0.3 };
const bold = { className: 'pnx-draw', pathLength: 1, strokeWidth: 9, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
const mid = { strokeWidth: 6, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
const solid = { fill: 'currentColor', stroke: 'none' };
const leaf = 'M130 24h110l56 56v176a22 22 0 0 1-22 22H130a22 22 0 0 1-22-22V46a22 22 0 0 1 22-22z';

/* Each in a 400 × 300 box. */
const ART: Partial<Record<ArtName, ReactNode>> = {
  page: <>
    <rect x="70" y="44" width="180" height="230" rx="22" transform="rotate(-9 160 160)" {...faint} />
    <path d={leaf} {...bold} />
    <path d="M240 24v34a22 22 0 0 0 22 22h34z" {...solid} />
    <path d="M146 130h112M146 168h112M146 206h70" {...mid} opacity="0.55" {...give({ by: '6px 0' })} />
  </>,
  sheet: <>
    <path d="M150 50v210M220 50v210M290 50v210M60 104h290M60 156h290M60 208h290" {...faint} />
    <rect x="60" y="50" width="290" height="210" rx="24" {...bold} />
    {[[172, 46], [242, 88], [312, 128]].map(([x, h], i) => <rect key={x} x={x - 14} y={246 - h} width="28" height={h} rx="7" {...solid} {...give({ grow: '1 1.12', from: '0 246px', after: i * 70 })} />)}
  </>,
  image: <>
    <rect x="60" y="44" width="280" height="212" rx="26" {...faint} />
    <circle cx="262" cy="108" r="34" {...bold} />
    <path d="M40 256c40-84 84-128 122-104s46 70 74 72 40-34 66-32 42 28 62 64" {...bold} />
    <path d="M84 256c30-44 58-62 84-52" {...faint} {...give({ by: '10px 0' })} />
  </>,
  web: <>
    <rect x="50" y="46" width="300" height="212" rx="24" {...bold} />
    <path d="M50 104h300" {...mid} />
    <circle cx="84" cy="76" r="9" {...solid} /><circle cx="114" cy="76" r="9" {...solid} /><circle cx="144" cy="76" r="9" {...solid} />
    <path d="M84 146h120M84 180h90M84 214h104" {...faint} />
    <rect x="236" y="136" width="82" height="88" rx="12" {...solid} opacity="0.85" {...give({ by: '0 -8px' })} />
  </>,
  film: <>
    <rect x="50" y="56" width="300" height="190" rx="28" {...bold} />
    <path d="M92 56v190M308 56v190M50 104h42M50 151h42M50 198h42M308 104h42M308 151h42M308 198h42" {...faint} />
    <path d="M176 114l62 37-62 37z" {...solid} {...give({ grow: '1.16', from: '200px 151px' })} />
  </>,
  box: <>
    <path d="M70 116h260v128a22 22 0 0 1-22 22H92a22 22 0 0 1-22-22z" {...bold} />
    <rect x="52" y="60" width="296" height="56" rx="16" {...mid} {...give({ by: '0 -9px' })} />
    <path d="M164 160h72" {...bold} />
  </>,
  board: <>
    <rect x="44" y="40" width="312" height="196" rx="24" {...faint} />
    <path d="M84 176c34-70 62-70 70-20s34 40 54 4 40-60 62-30" {...bold} />
    <rect x="84" y="70" width="54" height="42" rx="9" {...solid} {...give({ by: '0 -7px' })} />
    <circle cx="306" cy="88" r="22" {...mid} />
    <path d="M130 236l-26 44M270 236l26 44" {...mid} opacity="0.55" />
  </>,
  branches: <>
    <path d="M200 92v46M200 138H96v40M200 138h104v40M200 138v40" {...bold} />
    <rect x="150" y="36" width="100" height="56" rx="16" {...solid} />
    {[96, 200, 304].map((x, i) => <rect key={x} x={x - 38} y="180" width="76" height="56" rx="16" {...mid} {...give({ by: '0 8px', after: i * 70 })} />)}
  </>,
  file: <>
    <path d={leaf} {...bold} />
    <path d="M240 24v34a22 22 0 0 0 22 22h34z" {...solid} {...give({ by: '-6px 6px' })} />
    <path d="M52 276h300" {...faint} />
  </>,
};

export function KindArt({ name, className }: { name: ArtName; className?: string }) {
  if (name === 'slides' || name === 'code') return <Motif name={name} className={className} />;
  if (name === 'sound') return <Motif name="music" className={className} />;
  return (
    <svg className={className} viewBox="0 0 400 300" fill="none" stroke="currentColor" aria-hidden="true">
      {inked(ART[name] ?? ART.file)}
    </svg>
  );
}
