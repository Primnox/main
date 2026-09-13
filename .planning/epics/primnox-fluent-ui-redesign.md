# Epic: Primnox Fluent UI Redesign

**Created**: 2026-09-12
**Status**: superseded — see note below
**Owner**: Aniketh Pani

> **Superseded 2026-09-12.** The incremental Features 2–8 plan below (restyle each screen in place inside `App.tsx`, migrate one at a time) was replaced mid-Feature-2 by an explicit user decision to do a full UI rewrite instead: a new, isolated build (`feature/new-ui-full-rewrite`, `frontend/newapp.html`) covering the shell plus Chat/Projects/Notes/Calendar/Library/Settings in one pass, built against mock data first and then wired to the real backend as a deliberate second step — rather than restyling `App.tsx`'s ~20-state-variable chat-list logic in place, which is what Feature 2 had been doing. This consolidates what was Features 2, 3, 6, and 7 below into one effort. Feature 1 (theme foundation) is unaffected and still the real foundation this rewrite builds on. Response surfaces (Feature 4), study guide (Feature 5), and the `DESIGN.md` rewrite (Feature 8) were not reached and remain open. See the rewrite's own commits on `feature/new-ui-full-rewrite` for what actually shipped: shell, 6 screens, chat wired live to the real backend (verified against a running server with real conversation history) — Projects/Notes/Calendar/Library/Memory intentionally still on mock data, since the backend has no endpoints for them at all.

---

## Why

Move Primnox off the current "Tactical Telemetry" CRT design system (documented in `DESIGN.md`) onto a real `@fluentui/react-components` v9 foundation, re-themed to Primnox's own brand rather than stock Windows. Target look is the "Primnox Adaptive UI" reference design: Mica-tinted dark backdrop, Segoe UI, a custom titlebar (Tauri runs with `decorations: false`), a NavigationView-style left rail, and Fluent's radius/shadow/Reveal-hover language throughout.

This is a direction reversal, not a refinement — `DESIGN.md` currently forbids radius, soft shadow, gradients, and glass; Fluent is built from all four. `DESIGN.md` will be rewritten once the new system's details are locked (Feature 8).

---

## Success Criteria

- [ ] App runs on Fluent v9 with a custom Primnox theme (not stock Windows blue/gray) — `FluentProvider` wraps the app root, and every new component sources color/spacing/radius/shadow from theme tokens (zero hardcoded hex/px)
- [ ] Core shell (custom titlebar, left rail, chat thread, composer) is fully rebuilt on Fluent v9 and visually matches the Adaptive UI reference, replacing the current CRT `App.tsx` shell
- [ ] All existing chat functionality (streaming, attachments, model switcher, regenerate, tool calls, memory) keeps working through the migration — no functional regression

---

## Features

| # | Feature | Status | Spec | Plan | Depends On |
|---|---------|--------|------|------|------------|
| 1 | Fluent v9 foundation & custom theme | done | [spec](../specs/fluent-v9-foundation-theme.md) | [plan](../plans/fluent-v9-foundation-theme.md) | — |
| 2 | App shell: titlebar + NavigationView rail | superseded | [spec](../specs/app-shell-titlebar-nav-rail.md) | [plan](../plans/app-shell-titlebar-nav-rail.md) | #1 |
| 3 | Chat thread + composer | superseded | — | — | #1, #2 |
| 4 | Response surfaces (diagram/doc/code/data/research/image cards) | todo | — | — | #3 |
| 5 | Study guide surface | todo | — | — | #3 |
| 6 | Secondary screens: Notes, Calendar, Library, Memory, Projects | superseded | — | — | #2 |
| 7 | Settings + Search (Ctrl+K) | superseded | — | — | #2 |
| 8 | `DESIGN.md` rewrite for the new system | todo | — | — | #1 (finalized after #2–#7) |

---

## Feature Briefs

### Feature 1: Fluent v9 foundation & custom theme
Install `@fluentui/react-components` and `@fluentui/react-icons`. Define Primnox's custom Fluent theme (dark-first, custom brand ramp/accent — not the stock Fluent blue) via `createDarkTheme`/`createLightTheme` overrides, matching the Adaptive UI reference's Mica-tinted palette. Wire `FluentProvider` at the app root. Decide how the existing CRT Tailwind theme (`src/styles/themes.css`) is retired or made to coexist during migration.

### Feature 2: App shell: titlebar + NavigationView rail
Custom window chrome (min/max/close — required since `tauri.conf.json` sets `decorations: false`) plus the left rail: nav items, recents list, user footer. Built on real Fluent primitives (`Toolbar`, `NavDrawer`/`NavItem`, `Avatar`, `Menu`) styled to the Adaptive UI reference's NavigationView selection-pill pattern and Reveal hover glow.

### Feature 3: Chat thread + composer
Rebuild the message list, streaming message rendering, attachments, and composer (textarea, tool chips, model picker, send button) on Fluent primitives (`Textarea`, `Button`, `Menu`, `Badge`), while preserving the existing chat logic/hooks currently in `App.tsx`. Highest regression risk in the epic — this is a re-skin of substantial working logic, not a fresh build.

### Feature 4: Response surfaces
The specialized inline "surface" cards shown in chat replies: diagram explainer, editable document canvas, code runner, data/chart panel, research sources/comparison, image variants. Each becomes its own Fluent-based component, following the pattern demonstrated in the Adaptive UI reference's scenario surfaces.

### Feature 5: Study guide surface
The tabbed, 3-pane study-guide card from the reference: concept list / detail pane (with code + diagram) / plan, quiz, and summary tabs.

### Feature 6: Secondary screens — Notes, Calendar, Library, Memory, Projects
The persistent full-page views: notes editor (folder list / note list / editor pane), calendar grid, library and memory list rows, project cards grid. Built on Fluent `DataGrid`/`Card`/`Tree` as appropriate.

### Feature 7: Settings + Search
Settings screen (general/appearance/models/integrations tabs) and the global search overlay (Ctrl+K), on Fluent `TabList`/`Field`/`RadioGroup`/`Dialog`.

### Feature 8: `DESIGN.md` rewrite
Document the new Fluent-based design system (theme values, token conventions, component patterns) once the shell and core screens have landed, replacing the "Tactical Telemetry" document.

---

## Risks

- **Stock-Windows default look.** Fluent v9's default theme reads as generic Office/Windows. A real custom theme (brand ramp, radius, shadow — not just an accent-color swap) is required to keep this feeling like Primnox.
- **Bundle size / cold-start.** Adding the full v9 package to a Tauri desktop app needs subpath import discipline to avoid bloating startup.
- **Chat migration regression risk (Feature 3).** Streaming, tool calls, model switching, and memory all currently work in the CRT `App.tsx` — the rebuild has to preserve behavior, not just look, while swapping every visual primitive underneath it.
- **Interim doc/reality mismatch.** `DESIGN.md` and the root `CLAUDE.md` assert the CRT system as canonical until Feature 8 lands — real risk of confusing a future contributor or agent who reads `DESIGN.md` before this epic finishes.

React 18.2 (already pinned in `frontend/package.json`) is compatible with Fluent v9 — no version blocker.

---

## Notes

- ~~Reference design: "Primnox Adaptive UI" artifact...~~ **Superseded 2026-09-12.** The reference is now the "complete product experience" board — a 30-screen navy/blue design (marketing site, auth flow, and every app screen) the user provided directly, replacing the purple Fluent-Mica "Adaptive UI" artifact this epic was originally scoped against. Fluent v9 (`@fluentui/react-components`) stays the implementation library — only the color/visual direction changed, not the library choice. Feature 1's brand ramp was re-seeded accordingly (see below); Feature 2's spec was rewritten against the new board's actual rail before planning started, so it never shipped against the old reference.
- Frontend stack: Vite + React 18 + Tailwind + Tauri, at `frontend/`. Zero `fluentui` dependency currently present.
- Tauri window: `decorations: false`, `transparent: false` (`frontend/src-tauri/tauri.conf.json`) — confirms the app already draws its own titlebar, which Feature 2 depends on.
- Feature 1 built on `feature/fluent-v9-foundation-theme`, merged into `feature/primnox-new-ui` locally (not pushed — `feature/primnox-new-ui` isn't on `origin`, kept local per the user's choice). A follow-up fix on `feature/fluent-theme-recolor-navy-blue` (also merged locally) re-seeded the brand ramp from the new board's blue (`#3868e0`, a visual estimate — not pixel-sampled like the original purple seed was, since this board is a screenshot, not a source with exact hex values) once the reference changed. Single-round review PASS (scoped fix, architecture already accepted). `.planning/specs/fluent-v9-foundation-theme.md`, `.planning/plans/fluent-v9-foundation-theme.md`, and `.planning/design/screens/fluent-foundation/design.md` still cite the original purple hex values — left as the historical record of what Feature 1's build was actually reviewed against, not updated in place; the code (`packages/ui/src/lib/fluent-theme.ts`) is the current source of truth.
