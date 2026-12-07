import { useId } from 'react';

/* The brand mark: a "P" in two pieces. A tall stem, cut at the foot like a pen
 * nib, and a round bowl beside it.
 *
 * The stem is ink: it takes the surrounding text colour, so it is near-white
 * on the dark theme and near-black on the light one. The bowl is the
 * palette's colour (--pnx-mark, set by PrimnoxFluentProvider), lit from its
 * top-left with the palette's light tone, so the mark follows the palette.
 *
 * Drawn on a 48-unit grid with whole-unit edges, so it stays a clear "P" down
 * to 16px (the old two-flag mark read as two loose bars at that size). The
 * same shapes are the app icon and the favicon (frontend/src-tauri/icons/icon.svg,
 * frontend/public/favicon.svg). The 48×56 box is kept so every place that sizes
 * the mark by width keeps its layout.
 */
export const MARK_STEM =
  'M11 9.5a3.5 3.5 0 0 1 3.5-3.5h4a3.5 3.5 0 0 1 3.5 3.5v28.3a2.5 2.5 0 0 1-.73 1.77l-6.6 6.6C13.4 47.4 11 46.4 11 44.6Z';
export const MARK_BOWL = 'M26 6h3.5C35.85 6 41 11.15 41 17.5S35.85 29 29.5 29H26Z';

export function PrimnoxMark({ size = 20 }: { size?: number }) {
  const id = useId().replace(/:/g, '');
  return (
    <svg className="pnx-mark" width={size} height={size * 1.17} viewBox="0 0 48 56" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id={`pnx-bowl-${id}`} x1="26" y1="6" x2="41" y2="29" gradientUnits="userSpaceOnUse">
          <stop offset="0" style={{ stopColor: 'var(--pnx-light, #C2C4EF)' }} />
          <stop offset="1" style={{ stopColor: 'var(--pnx-mark, #8E95E1)' }} />
        </linearGradient>
      </defs>
      <g transform="translate(-2 2.5)">
        <path className="pnx-mark-stem" d={MARK_STEM} fill="currentColor" />
        <path className="pnx-mark-flag" d={MARK_BOWL} fill={`url(#pnx-bowl-${id})`} />
      </g>
    </svg>
  );
}
