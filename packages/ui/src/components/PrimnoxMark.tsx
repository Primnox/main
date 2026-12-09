import { useEffect, useState } from 'react';

/* The brand mark: two flag-like panels forming a "P" (the same drawing as
 * website/assets/img/mark.svg). A tall stem, cut at the foot like a pen nib,
 * and a shorter flag beside it.
 *
 * The stem is ink: it takes the surrounding text colour, so it is near-white
 * on the dark theme and near-black on the light one (a fixed off-white
 * vanished on the light theme's white rail). The flag is the palette's main
 * colour (--pnx-mark, set by PrimnoxFluentProvider; periwinkle #8B93E0 with
 * no provider), so the mark follows the palette.
 *
 * The same shapes are the app icon and the favicon
 * (frontend/src-tauri/icons/icon.svg, frontend/public/favicon.svg).
 */
export const MARK_STEM =
  'M22 8 C22 6.3 20.6 5 18.9 5.4 L15.2 6.3 C13.8 6.6 12.8 7.9 12.8 9.3 L12.8 42.5 C12.8 44.6 15.3 45.7 16.8 44.2 L21.4 39.6 C21.8 39.2 22 38.7 22 38.1 Z';
export const MARK_FLAG =
  'M26 3.6 C26 2.1 27.6 1.1 28.9 1.8 L34.3 4.6 C35.3 5.1 36 6.2 36 7.4 L36 24.6 C36 25.8 35.3 26.9 34.3 27.4 L28.9 30.2 C27.6 30.9 26 29.9 26 28.4 Z';

/* `intro` draws the mark in (the splash); every mark nods when a reply lands
 * (the pnx:reply-done event). The motion itself is in the app's motion.css. */
export function PrimnoxMark({ size = 20, intro = false }: { size?: number; intro?: boolean }) {
  const [nod, setNod] = useState(0);
  useEffect(() => {
    let timer: number | undefined;
    const onDone = () => {
      setNod((n) => n + 1);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setNod(0), 1500);
    };
    window.addEventListener('pnx:reply-done', onDone);
    return () => {
      window.removeEventListener('pnx:reply-done', onDone);
      window.clearTimeout(timer);
    };
  }, []);
  return (
    <svg
      key={nod}
      className={`pnx-mark${intro ? ' pnx-mark-intro' : ''}${nod ? ' pnx-mark-nod' : ''}`}
      width={size}
      height={size * 1.17}
      viewBox="0 0 48 56"
      fill="none"
      aria-hidden="true"
    >
      <path className="pnx-mark-stem" d={MARK_STEM} fill="currentColor" />
      <path className="pnx-mark-flag" d={MARK_FLAG} fill="var(--pnx-mark, #8B93E0)" />
    </svg>
  );
}
