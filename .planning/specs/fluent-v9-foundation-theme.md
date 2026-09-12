# Spec: Fluent v9 Foundation & Custom Theme

**Created**: 2026-09-12
**Status**: draft
**Author**: Aniketh Pani
**Epic**: primnox-fluent-ui-redesign

> **Note (2026-09-12):** The reference design cited throughout this spec (the purple "Adaptive UI" artifact, `#6b78d8`/`#838fe6`) was superseded by a navy/blue product board after this feature shipped. The hex values below are historical — what this feature was actually built and reviewed against — not current. Current values live in `packages/ui/src/lib/fluent-theme.ts`; see the epic's Notes section for the re-seed fix.

---

## Problem

None of the remaining 7 features in the Fluent redesign epic can start until there's an actual `FluentProvider` and a real Primnox-branded theme to build against. Right now the frontend has zero `fluentui` dependency — every screen still styles itself through the CRT Tailwind system in `themes.css`. Without this foundation, whoever builds the rail, the chat surface, or any other screen would either invent their own one-off Fluent-flavored CSS (exactly the hand-rolled-vs-real-library trade-off already rejected for this epic) or block on a theme that doesn't exist yet.

## Goal

A working, importable Fluent v9 setup: the package installed, a custom dark-first Primnox theme (brand ramp derived from the accent in the Adaptive UI reference, not Fluent's stock blue), `FluentProvider` wired at the app root, and one small dev-only proof that real Fluent components render correctly with it — before any real screen gets rebuilt.

## User Stories

- As the engineer building Feature 2 (app shell), I need `FluentProvider` and theme tokens already in place so the rail and titlebar can consume `tokens.colorBrand*`/`tokens.spacing*`/etc. instead of guessing at values or hardcoding hex.
- As a future contributor reading the codebase, I need one place (`fluent-theme.ts` or similar) that defines Primnox's Fluent theme, so nobody re-derives the brand ramp differently in a later feature.

## Requirements

**Must-have:**
- Add `@fluentui/react-components` and `@fluentui/react-icons` to `frontend/package.json`
- Define a custom `BrandVariants` ramp (16 steps) generated from the Adaptive UI reference's accent (`#6b78d8` / `#838fe6`), not the stock Fluent brand ramp
- Build a dark theme via `createDarkTheme(brand)` with overrides so background/surface/border/text tokens match the reference's Mica-tinted palette (`--bg:#0a0b0e`, `--rail:#0e1015`, `--surface:#12151b`, `--surface-2:#171b22`, `--border:#242932`, `--text:#e9eaed`, `--text-2:#979ca5`) — plus a `createLightTheme(brand)` counterpart for completeness, even though dark is the default
- Wire `FluentProvider` at the app root (`main.tsx`), wrapping the existing CRT-styled `App.tsx` without changing its behavior
- Self-host a cross-platform UI typeface (Inter — open-licensed, already the pre-CRT default named in `design-system/primnox/MASTER.md`, and visually close to Segoe UI's humanist-sans character) via the existing `scripts/vendor-fonts.mjs` pattern in `public/fonts`, rather than requesting Segoe UI or any remote `@import`. This preserves the project's existing no-network-fonts privacy rule.
- One dev-only smoke view (e.g. a hidden route or a temporary panel in the proto-gallery) rendering a handful of real Fluent components (`Button`, `Card`, `Avatar`) against the new theme, so the theme's correctness is visible before Feature 2 depends on it
- Zero changes to any existing CRT-styled screen's visual output — this feature only adds a parallel system

**Nice-to-have:**
- A short `frontend/src/styles/fluent-theme.md` (or code comment block) documenting where each reference-design token landed in the Fluent token system, so Feature 8's `DESIGN.md` rewrite has a head start

**Out of scope:**
- Rebuilding, restyling, or touching any actual screen (rail, chat, titlebar, etc.) — that's Features 2–7
- Removing or deprecating the CRT Tailwind theme, `themes.css`, or the zero-radius override — stays exactly as-is until each screen migrates
- Pixel-final brand ramp tuning — this lands a first working ramp derived directly from the reference's accent; small hue/lightness adjustments are fair game later once real screens are up and the color is judged in context
- Icon set decisions beyond installing `@fluentui/react-icons` (which icons get used where is a per-screen decision in later features)

## Data Model

N/A — pure frontend/build-config change, no backend or database involved.

## API Changes

N/A — no backend endpoints touched.

## UI Changes

- No visible change to any shipped screen.
- New: a dev-only smoke view proving `FluentProvider` + the custom theme render real Fluent components correctly (buttons, cards, avatar, focus rings, hover states) in both the app's default dark mode and — if trivial to wire — a light-mode toggle for the theme itself (not necessarily exposed as a real user-facing setting yet).

## Edge Cases

- **Griffel/Tailwind CSS collision.** Fluent v9's Griffel runtime injects its own atomic classes at runtime; Tailwind's CRT utility classes and Griffel's output could collide on specificity or ordering if both end up styling the same DOM subtree during the coexistence period. Since this feature doesn't touch any existing screen, the smoke view should render in isolation (not nested inside the current CRT `App.tsx` tree) to catch this early without risking real UI.
- **Font not yet vendored/loading late.** If the self-hosted Inter files aren't generated before `FluentProvider` mounts, Fluent components should still render with the theme's fallback stack (`Inter, system-ui, -apple-system, Roboto, sans-serif`) rather than invisible text — verify no FOIT (flash of invisible text) on cold start.
- **Bundle size regression.** Importing from the `@fluentui/react-components` barrel instead of per-component subpaths can pull in far more than intended. Verify the dev-only smoke view's actual imports use tree-shakeable paths, and spot-check the built bundle size delta before/after this feature.
- **Dark/light theme default mismatch.** The rest of the app currently has no light mode at all (CRT is dark-only). `createLightTheme` must exist per the must-haves, but nothing should default to it or expose a toggle yet — confirm `FluentProvider`'s initial theme prop is the dark theme.
- **Brand ramp generation produces an unexpected hue.** Auto-generating a 16-step `BrandVariants` ramp from a single hex can shift perceptibly from the source color, especially at the extremes. Spot-check the middle-ish steps against the reference's `#6b78d8`/`#838fe6` pair before calling the ramp correct.

## Testing Criteria

**Happy path:**
- `npm run dev` boots with no console errors related to `FluentProvider`, theme creation, or missing fonts
- The dev-only smoke view renders `Button`, `Card`, and `Avatar` with visibly correct dark-theme colors, radius, and shadow matching the reference's Fluent 2 scale (4/8/12px radius; layered soft shadow, not the CRT's flat 1px hairline)
- Existing CRT-styled screens (current `App.tsx` and its children) are pixel-identical to before this feature — no visual diff
- `npm run build` succeeds and produces a Tauri bundle with no new build errors

**Edge cases:**
- Reload the smoke view with network/font loading artificially throttled — confirm text uses the fallback stack rather than staying invisible
- Toggle the (dev-only) light theme variant on the smoke view — confirm it renders using `createLightTheme` without throwing
- Diff the production bundle size before/after adding `@fluentui/react-components` — flag if it's disproportionate to a barrel-import mistake (rough sanity check, not a hard budget in this feature)

## Dependencies

- `@fluentui/react-components` (v9), `@fluentui/react-icons` — new npm packages
- Existing `scripts/vendor-fonts.mjs` pattern for self-hosting Inter
- Reference design values from the "Primnox Adaptive UI" artifact (accent, background/surface palette, radius/shadow scale) — already extracted above
- Nothing in this feature blocks on any other epic feature; everything else in the epic blocks on this one
