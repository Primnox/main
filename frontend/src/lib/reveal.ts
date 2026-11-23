import type { PointerEvent as ReactPointerEvent } from 'react';

/* Fluent's "Reveal" pointer-follow highlight (see .pmx-reveal in
 * tailwind.css). One handler shared by every opted-in control — Button,
 * IconButton, Chip, AppRail's nav items — rather than four copies of the
 * same three lines: it just sets --rx/--ry from the pointer position
 * relative to the element's own box. */
export function onReveal(e: ReactPointerEvent<HTMLElement>) {
  const r = e.currentTarget.getBoundingClientRect();
  e.currentTarget.style.setProperty('--rx', `${e.clientX - r.left}px`);
  e.currentTarget.style.setProperty('--ry', `${e.clientY - r.top}px`);
}
