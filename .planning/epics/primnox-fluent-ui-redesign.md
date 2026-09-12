# Epic: Primnox Fluent UI Redesign

**Created**: 2026-09-12
**Status**: planning
**Owner**: Aniketh Pani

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
| 2 | App shell: titlebar + NavigationView rail | todo | — | — | #1 |
| 3 | Chat thread + composer | todo | — | — | #1, #2 |
| 4 | Response surfaces (diagram/doc/code/data/research/image cards) | todo | — | — | #3 |
| 5 | Study guide surface | todo | — | — | #3 |
| 6 | Secondary screens: Notes, Calendar, Library, Memory, Projects | todo | — | — | #2 |
| 7 | Settings + Search (Ctrl+K) | todo | — | — | #2 |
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

- Reference design: "Primnox Adaptive UI" artifact (`https://claude.ai/code/artifact/51439973-a6a8-447c-acdf-2f4da72d9651`) — the Fluent-coded one. The companion "Primnox Home" artifact (Jost/Public Sans, generic dark dashboard) was reviewed and rejected as off-brief for this direction.
- Frontend stack: Vite + React 18 + Tailwind + Tauri, at `frontend/`. Zero `fluentui` dependency currently present.
- Tauri window: `decorations: false`, `transparent: false` (`frontend/src-tauri/tauri.conf.json`) — confirms the app already draws its own titlebar, which Feature 2 depends on.
- Feature 1 built on `feature/fluent-v9-foundation-theme` (worktree at `.worktrees/fluent-v9-foundation-theme`, branched from `feature/primnox-new-ui`), 6 commits, dual-round code review PASS. Not merged or pushed — `feature/primnox-new-ui` itself isn't on `origin` yet, and the user chose to keep both local for now rather than push. Feature 2 branches from the same local `feature/primnox-new-ui` tip and will need `packages/ui`'s `fluent-theme.ts`/`PrimnoxFluentProvider` from Feature 1's branch, not yet available on the shared base — worth resolving (merge Feature 1 in locally, or branch Feature 2 off Feature 1 directly) before Feature 2's build stage.
