# Design: Fluent Foundation Smoke View

**Feature**: fluent-v9-foundation-theme
**Screen type**: Dev-only verification harness (reached via `proto.html`'s gallery), not a shipped user-facing screen
**Status**: draft

> **Note (2026-09-12):** The "Primnox Adaptive UI" reference cited throughout was superseded by a navy/blue product board after this feature shipped. The accent/palette values below are historical.

---

## Purpose

Prove that `PrimnoxFluentProvider` + the custom Primnox Fluent theme render real `@fluentui/react-components` correctly — color, radius, shadow, focus, and both theme modes — before Feature 2 (app shell) starts depending on it. This is the only UI surface in Feature 1; every other screen in the epic gets full design treatment (research/define/prototype) when it's actually built.

## Reference

Visual target is the "Primnox Adaptive UI" artifact's Fluent-coded language: Mica-tinted dark backdrop, Fluent 2 radius scale (4/8/12px), the `shadow-1/2/3` soft layered shadow pairing, Reveal-style hover glow, brand accent `#6b78d8`/`#838fe6`.

## Layout

Single centered column on the theme's `colorNeutralBackground1`, max-width ~520px, generous vertical spacing (`tokens.spacingVerticalXL` between sections) — this is a diagnostic panel, not a page, so it doesn't need a header/nav/chrome.

1. **Mode toggle** — positioned first, above everything else — a `Switch` (or a plain `Button` if `Switch` adds friction) that flips the whole view between `primnoxDarkTheme` and `primnoxLightTheme` live, so both modes are checked before reading anything below it.
2. **Color swatch row** — a `Card` containing small labeled swatches for: brand (a few ramp steps, including the two reference accents), background/surface/surface-2, border, text/text-2. Each swatch shows its Fluent token name (`colorBrandBackground`, `colorNeutralBackground1`, etc.) as a caption — this is what makes the view a *proof*, not just a pretty panel.
3. **Radius/shadow swatch row** — a second, equally-labeled row: three boxes at small/medium/large radius (the 4/8/12px scale) and, separately, `Card` rendered at a couple of `appearance` values to expose different shadow levels — same labeled-proof pattern as the color row, not left to "whatever a `Button`/`Avatar` happens to default to."
4. **Button row** — `Button` in `primary`/`secondary`/`outline`/`subtle` appearances, side by side, so hover/pressed/focus states can be checked by hand against Fluent's default hover/pressed feedback (a token-driven background/border shift — not a custom Reveal cursor-glow, which isn't built in this feature).
5. **Avatar** — one `Avatar` with `shape="square"`, to confirm the radius scale flows through a component that isn't a `Card`/button (not a shadow check — `Avatar` carries no elevation by default; shadow is already covered by item 3).
6. **Type sample** — one line of body text and one heading-weight line, both in the self-hosted Inter, to confirm the font actually loaded (not silently falling back).

## States

- **Default** — dark theme, as it will be for the real app (no user-facing light-mode toggle exists yet elsewhere in the app; this view's toggle is diagnostic only).
- **Hover / focus / pressed** — exercised by hand on each button; no code needed beyond what Fluent's components already provide, since the point is confirming *their* built-in states render with *our* tokens, not building new interaction states.
- **Light mode** — via the toggle in item 1.

No empty/loading/error states apply — this view has no data fetching.

## Accessibility

Rely on Fluent v9's built-in focus-visible ring and component-level a11y (it ships this by default); verify two things the *custom* token overrides could actually break:
- Contrast: text-on-background and text-2-on-surface against the values called out in the spec (`#e9eaed` on `#0a0b0e`, `#979ca5` on `#12151b`)
- The primary button's label color against `colorBrandBackground` — the one place in this view where the auto-generated brand ramp meets text, and the spec's own edge cases already flag ramp-generation drift as a real risk

## Explicitly not in scope for this design

This doc is exempted from the full anti-AI-generic / brand-personality checklist in `DESIGN_PROCESS.md` (no landing-page copy, no illustration, no marketing layout) — its only job is to be an honest, legible proof of the theme, not a piece of product design. What it must not get wrong is the actual token/radius/shadow fidelity, since that's the entire point.
