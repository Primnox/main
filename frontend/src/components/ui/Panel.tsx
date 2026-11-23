import { forwardRef } from 'react';
import type { ReactNode } from 'react';

/* The surface everything else sits on.
 *
 * Three treatments, all already defined in styles/tailwind.css and all derived
 * from theme tokens rather than a literal rgba(255,255,255,…):
 *
 *   glass  — .px-glass: a ~14% fill over blur(28px) saturate(180%), a hairline
 *            border, real elevation and a lit top edge. For anything that
 *            genuinely floats over content: popovers, overlays, the composer.
 *   solid  — .px-panel: a flat field with a hairline border and its own real
 *            elevation. For anything that IS the content: settings sections,
 *            list rows.
 *   bare   — border and radius only.
 *
 * Deriving from tokens is what lets glass survive a theme switch: a hardcoded
 * translucent white assumes a dark ground and would wash out to an invisible
 * rectangle on a light one.
 *
 * forwardRef because callers measure it — RowMenu reads its height after render
 * to decide whether to open the menu upward or downward.
 */
export const Panel = forwardRef<any, {
  as?: any;
  variant?: 'glass' | 'solid' | 'bare';
  className?: string;
  children?: ReactNode;
  [key: string]: any;
}>(function Panel(
  { as: Tag = 'div', variant = 'solid', className = '', children, ...rest }, ref,
) {
  const base =
    variant === 'glass' ? 'px-glass'
    : variant === 'solid' ? 'px-panel'
    : 'rounded-[var(--radius-panel)] border border-on-surface/[0.09]';
  return <Tag ref={ref} className={`${base} ${className}`} {...rest}>{children}</Tag>;
});
