/** @type {import('tailwindcss').Config} */

/* Every themed colour is a CSS custom property whose value is a full colour
   (often built with color-mix in themes.css), not an "R G B" channel triplet.
   Tailwind can only inject an alpha modifier into the triplet form, so a plain
   `var(--color-x)` string silently loses `/opacity`:

     text-on-surface/30  ->  rendered fully opaque
     bg-on-surface/5     ->  rendered fully transparent
     border-on-surface/10 -> fell back to Tailwind's default grey

   Declaring each colour as a function lets us mix the alpha in ourselves.
   `opacityValue` arrives either as a literal (`0.3`, from `/30`) or as a
   `var(--tw-*-opacity)` reference (when no modifier is present), and calc()
   handles both.

   WHY THE ALPHA IS RESCALED PER SUBSTRATE. Alpha does not carry the same
   contrast on a light ground as on a dark one, and the asymmetry is in the
   sRGB gamma curve rather than in any colour we chose. `text-on-surface/50`
   measures 4.61:1 on #0A0A0A and 3.21:1 on #F5F5F5 — and no --text value
   rescues it, because pure black at 50% tops out at 3.94:1 on ANY light
   ground. The opacity floor in DESIGN.md was calibrated on the dark substrate
   only, so every one of the 237 `/50` call sites silently failed AA the
   moment a light theme became reachable. The alpha itself has to scale.

   Two knobs, and the shape matters:

     --ink-gain    multiplies the alpha. Fixes the middle of the range, where
                   AA actually breaks. Alone it would push /85 past 100%,
                   collapsing the top of the hierarchy into flat ink.
     --ink-shrink  scales the DEFICIT from opaque instead. Alone it would drag
                   a 10% hairline to 37% and turn every rule into a border.

   min() of the two takes whichever is gentler at each end: the gain governs
   low alphas, the shrink caps high ones, and they cross in the middle where
   the fix is needed. At the dark default both are 1, which reduces to
   min(a, a) = a — the dark substrate is arithmetically untouched. */
const themed = (name) => ({ opacityValue }) =>
  opacityValue === undefined
    ? `var(${name})`
    : `color-mix(in srgb, var(${name}) calc(min(` +
      `${opacityValue} * 100% * var(--ink-gain, 1), ` +
      `100% - (100% - ${opacityValue} * 100%) * var(--ink-shrink, 1)` +
      `)), transparent)`;

export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
    /* The shared components live outside this app now, and Tailwind only
       generates a class it has literally seen in a scanned file. Leaving this
       line out does not fail a build or a typecheck — it silently ships a
       transcript with no colour, spacing or type on it. */
    "../packages/ui/src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        surface: themed('--color-surface'),
        'surface-dim': themed('--color-surface-dim'),
        'surface-bright': themed('--color-surface-bright'),
        'surface-container-lowest': themed('--color-surface-container-lowest'),
        'surface-container-low': themed('--color-surface-container-low'),
        'surface-container': themed('--color-surface-container'),
        'surface-container-high': themed('--color-surface-container-high'),
        'surface-container-highest': themed('--color-surface-container-highest'),
        'on-surface': themed('--color-on-surface'),
        'on-surface-variant': themed('--color-on-surface-variant'),
        'inverse-surface': themed('--color-inverse-surface'),
        'inverse-on-surface': themed('--color-inverse-on-surface'),
        outline: themed('--color-outline'),
        'outline-variant': themed('--color-outline-variant'),
        'surface-tint': themed('--color-surface-tint'),
        primary: themed('--color-primary'),
        'on-primary': themed('--color-on-primary'),
        'primary-container': themed('--color-primary-container'),
        'on-primary-container': themed('--color-on-primary-container'),
        'inverse-primary': themed('--color-inverse-primary'),
        secondary: themed('--color-secondary'),
        'on-secondary': themed('--color-on-secondary'),
        'secondary-container': themed('--color-secondary-container'),
        'on-secondary-container': themed('--color-on-secondary-container'),
        tertiary: themed('--color-tertiary'),
        'on-tertiary': themed('--color-on-tertiary'),
        'tertiary-container': themed('--color-tertiary-container'),
        'on-tertiary-container': themed('--color-on-tertiary-container'),
        /* Semantic accents, so views stop reaching for literal emerald/amber. */
        success: themed('--color-success'),
        warn: themed('--color-warn'),
        error: themed('--color-error'),
        'on-error': themed('--color-on-error'),
        'error-container': themed('--color-error-container'),
        'on-error-container': themed('--color-on-error-container'),

        /* Dead Reckoning world (seed f80a4f36). The chart-table materials and
           the three rationed signal inks. Every one of these resolves per
           theme, so the world holds in all ten palettes. */
        'dr-plate': themed('--dr-plate'),
        'dr-plate-lip': themed('--dr-plate-lip'),
        'dr-rule': themed('--dr-rule'),
        'dr-rule-firm': themed('--dr-rule-firm'),
        'dr-track': themed('--dr-track'),
        'dr-tick': themed('--dr-tick'),
        'dr-tick-open': themed('--dr-tick-open'),
        'dr-fix': themed('--dr-fix'),
        'dr-reckoning': themed('--dr-reckoning'),
        'dr-refusal': themed('--dr-refusal'),
      },
      width: {
        rail: 'var(--dr-rail-w)',
        'rail-wide': 'var(--dr-rail-w-wide)',
      },
      maxWidth: {
        plate: 'var(--dr-plate-measure)',
      },
      transitionTimingFunction: {
        settle: 'cubic-bezier(0.16, 1, 0.3, 1)',
      },
      fontFamily: {
        sans: 'var(--font-sans)',
        mono: 'var(--font-mono)',
        display: 'var(--font-display)',
        /* The documented exception to mono dominance: long-form reading.
           A 900-word guide set in a terminal face is archetype compliance
           bought with the thing the guide exists to do. */
        prose: 'var(--body-prose)',
      },
      /* Ninety degrees, enforced rather than requested.
         The archetype's one non-negotiable is the absolute rejection of
         border-radius, and a token nobody is obliged to use does not enforce
         anything: 300-odd `rounded-lg` and `rounded-full` calls across the
         components would have kept their curves out of habit. Overriding the
         SCALE means every one of them resolves to a right angle, including
         the ones written next week by someone who never read this file. */
      borderRadius: {
        none: '0', sm: '0', DEFAULT: '0', md: '0', lg: '0',
        xl: '0', '2xl': '0', '3xl': '0', full: '0',
        panel: 'var(--radius-panel)',
        control: 'var(--radius-control)',
        pill: '0',
      },
      boxShadow: {
        panel: 'var(--shadow-panel)',
        'panel-hover': 'var(--shadow-panel-hover)',
        focus: 'var(--shadow-focus)',
      },
      transitionTimingFunction: {
        'out-expo': 'cubic-bezier(0.16, 1, 0.3, 1)',
      },
    },
  },
  plugins: [],
}
