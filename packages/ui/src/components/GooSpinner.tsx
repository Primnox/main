import { useId } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';

/* Primnox's loader: three drops that sway through each other and merge, like
 * liquid (Paydrop's "drip" loader, Cyanexani/paydrop src/components/goo.tsx).
 *
 * A drop-in for Fluent's Spinner, same `size` scale and `label`, so every
 * loading state in the app uses it without changing what it says. Fluent's
 * ring stays available as Spinner from @fluentui/react-components.
 *
 * The merging is an SVG filter: blur the drops, then cut the alpha hard, so
 * where two blurs overlap they read as one shape with a neck between them.
 * Each loader carries its own filter (an id per instance), because a filter
 * referenced from elsewhere in the page disappears with whatever drew it. */

export type GooSpinnerSize = 'extra-tiny' | 'tiny' | 'extra-small' | 'small' | 'medium' | 'large' | 'extra-large' | 'huge';

/* The drop's diameter for each of Fluent's spinner sizes (16 to 44px rings),
   so the loader takes about the room the ring did. */
const DOT: Record<GooSpinnerSize, number> = {
  'extra-tiny': 5,
  tiny: 6,
  'extra-small': 7,
  small: 8,
  medium: 9,
  large: 10,
  'extra-large': 11,
  huge: 13,
};

const sway = {
  '0%': { transform: 'translateX(calc(var(--pnx-dot) * -1.2)) scale(0.7)' },
  '50%': { transform: 'translateX(calc(var(--pnx-dot) * 1.2)) scale(1.1)' },
  '100%': { transform: 'translateX(calc(var(--pnx-dot) * -1.2)) scale(0.7)' },
};

const useStyles = makeStyles({
  /* Laid out as Fluent's Spinner is (a centred flex box), so a place that
     held the ring holds this the same way. */
  root: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingHorizontalS,
  },
  below: { flexDirection: 'column', gap: tokens.spacingVerticalS },
  drops: {
    // Sized even when a caller sets the root to display: block (UsagePanel).
    display: 'inline-block',
    verticalAlign: 'middle',
    position: 'relative',
    flexShrink: 0,
    width: 'calc(var(--pnx-dot) * 3.6)',
    height: 'calc(var(--pnx-dot) * 1.6)',
  },
  drop: {
    position: 'absolute',
    top: 'calc(var(--pnx-dot) * 0.3)',
    left: 'calc(var(--pnx-dot) * 1.3)',
    width: 'var(--pnx-dot)',
    height: 'var(--pnx-dot)',
    borderRadius: tokens.borderRadiusCircular,
    animationName: sway,
    animationDuration: '1.4s',
    animationTimingFunction: 'ease-in-out',
    animationIterationCount: 'infinite',
    // Asked for less motion: the drops hold apart, still three, still "working".
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  /* Indigo, periwinkle, lavender: the brand's own range, so where two drops
     merge the colours blend instead of muddying. (The brand *background* and
     a neutral grey read as slate and ash on the dark theme.) */
  first: {
    backgroundColor: tokens.colorBrandForeground1,
    '@media (prefers-reduced-motion: reduce)': { transform: 'translateX(calc(var(--pnx-dot) * -1.1))' },
  },
  second: { animationDelay: '-0.47s', backgroundColor: tokens.colorBrandForeground2 },
  third: {
    animationDelay: '-0.94s',
    // The palette's light colour (see PrimnoxFluentProvider), not Fluent's
    // fixed lavender: the third drop follows the palette like the other two.
    backgroundColor: 'var(--pnx-light, #c2c4ef)',
    '@media (prefers-reduced-motion: reduce)': { transform: 'translateX(calc(var(--pnx-dot) * 1.1))' },
  },
  label: { fontSize: tokens.fontSizeBase300, lineHeight: tokens.lineHeightBase300, color: tokens.colorNeutralForeground1 },
  labelSmall: { fontSize: tokens.fontSizeBase200, lineHeight: tokens.lineHeightBase200 },
  svg: { position: 'absolute', width: 0, height: 0, overflow: 'hidden' },
});

export function GooSpinner({
  size = 'medium',
  label,
  labelPosition = 'after',
  className,
  'aria-label': ariaLabel,
}: {
  size?: GooSpinnerSize;
  label?: React.ReactNode;
  labelPosition?: 'after' | 'below';
  className?: string;
  'aria-label'?: string;
}) {
  const styles = useStyles();
  // useId gives ":r1:"; a colon in url(#…) is read as part of a URL scheme.
  const id = `pnx-goo-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
  const labelId = `${id}-label`;
  const dot = DOT[size] ?? DOT.medium;
  const blur = Math.max(1.2, dot * 0.34);
  const small = dot <= DOT.tiny;

  return (
    <span
      role="progressbar"
      aria-labelledby={label ? labelId : undefined}
      aria-label={label ? undefined : (ariaLabel ?? 'Loading')}
      className={mergeClasses('pnx-GooSpinner', styles.root, labelPosition === 'below' && styles.below, className)}
    >
      <svg className={styles.svg} aria-hidden="true" focusable="false">
        <defs>
          <filter id={id} x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur in="SourceGraphic" stdDeviation={blur} result="blur" />
            <feColorMatrix in="blur" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 20 -8" />
          </filter>
        </defs>
      </svg>
      <span
        className={styles.drops}
        style={{ ['--pnx-dot' as string]: `${dot}px`, filter: `url(#${id})` }}
        aria-hidden="true"
      >
        <i className={mergeClasses(styles.drop, styles.first)} />
        <i className={mergeClasses(styles.drop, styles.second)} />
        <i className={mergeClasses(styles.drop, styles.third)} />
      </span>
      {label && (
        <span id={labelId} className={mergeClasses(styles.label, small && styles.labelSmall)}>
          {label}
        </span>
      )}
    </span>
  );
}
