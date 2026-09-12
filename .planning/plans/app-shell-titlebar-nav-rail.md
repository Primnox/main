# Plan: App Shell — Titlebar + NavigationView Rail

**Spec**: .planning/specs/app-shell-titlebar-nav-rail.md
**Epic**: primnox-fluent-ui-redesign
**Created**: 2026-09-12
**Status**: draft

---

## Stack

Frontend-only (Vite + React 18 + TypeScript + Tauri), same as Feature 1. No backend touched.

**Codebase shape that constrains this plan** (verified, not assumed):
- `TitleBar.tsx` (`frontend/src/components/`) is self-contained: `IN_TAURI` module-scope check, dynamic `@tauri-apps/api/window` import inside handlers, `data-tauri-drag-region` on the bar and the app-name span specifically (not the whole header), `isMaximized()` sync + `onResized` listener, embeds `TaskIndicator`. All of this is being restyled, none of it rewritten.
- The left chat-list panel in `App.tsx` is `<ContextSidebar>` (from `@primnox/ui`) — a generic title/open/onClose/actions/children wrapper — with the actual Recents content (new/incognito chat buttons, search, pinned, folders, day-grouped `ChatRow` list, drag-and-drop) inlined as JSX children directly in `App.tsx`, driven by **~20 interdependent `useState` calls** in that same file (`folders`, `openFolders`, `editingId`, `menuId`, `draggingId`, `dragOverFolder`, `dragOverRecent`, `creatingFolder`, `editingFolderId`, `confirmDeleteFolder`, `chatsOpen`, `chatQuery`, etc.).
- `railOpen`/`narrowRailOpen` and `ContextRail` are an **unrelated right-side panel** (conversation state/health/live-turn context) — not this feature's left nav rail. Confirmed by reading their only usage (`App.tsx:1216-1257`). Do not touch.
- `SettingsPanel` is already wired in via `overlay === 'settings'` state (`App.tsx:148`, `812`), currently triggered from the model switcher (`App.tsx:1141`). This feature only adds a second trigger (the rail's user avatar); the panel and its state machine are untouched.
- `@tauri-apps/api/window`, `lucide-react`, and `TaskIndicator` are all already dependencies/components — nothing new to install for the titlebar.

**Architecture decision — why Recents' JSX stays in `App.tsx`, not extracted to `packages/ui`:** the spec describes Recents as moving into the new Rail component. Given the ~20 tightly-coupled state variables above are read and written across many other parts of `App.tsx` (not just the sidebar block), extracting the *content* JSX into a separate package component right now is a real regression risk for a feature whose entire point is "restyle, don't rewrite." Instead: `FluentRail` (new, in `packages/ui`) is the outer shell — destination nav, user avatar row, and a named slot (`children`) for Recents — and the existing Recents JSX stays physically in `App.tsx`, restyled in place (CRT Tailwind classes swapped for Fluent primitives/tokens) inside that slot. Same state, same logic, same file — only the shell around it and its own markup change. Revisit extraction in a later feature once this shell has proven itself in production.

---

## Architecture

### Components Table

| Component | Type | Purpose |
|-----------|------|---------|
| `FluentTitleBar` | Component | Fluent-styled replacement for `TitleBar.tsx` — same window-control logic, new visuals |
| `FluentRail` | Component | Outer shell: destination nav (Projects/Notes/Calendar/Library), New Chat/Search action row, user avatar footer, and a slot for Recents |
| `ComingSoonPlaceholder` | Component | Shared placeholder shown for the 4 unbuilt destinations |

### File Locations Table

| File | Location | Purpose |
|------|----------|---------|
| `FluentTitleBar.tsx` | `packages/ui/src/components/` | New titlebar |
| `FluentRail.tsx` | `packages/ui/src/components/` | New rail shell |
| `ComingSoonPlaceholder.tsx` | `packages/ui/src/components/` | Placeholder screen |

### Files to Change

| File | What Changes | Why |
|------|-------------|-----|
| `packages/ui/src/index.ts` | Export the 3 new components | Barrel pattern, matches Feature 1 |
| `packages/ui/tests/smoke.test.tsx` | Add mount cases for all 3 new components | Existing "covers every barrel export" counter-test fails otherwise (hit this exact case in Feature 1) |
| `frontend/src/App.tsx` | Replace `<TitleBar />` with `<FluentTitleBar />`; replace `<ContextSidebar>`'s nav role with `<FluentRail>` wrapping the existing (restyled in place) Recents JSX; add `activeView` state; render `<ComingSoonPlaceholder>` for the 4 destinations; wire the rail's avatar to `setOverlay('settings')` | The actual shell swap |
| `frontend/src/components/TitleBar.tsx` | Deleted | Retired once `FluentTitleBar` is wired in — not left dead in the tree, per spec's UI Changes |
| `frontend/src-tauri/tauri.conf.json` | Add `minWidth`/`minHeight` if the rail+titlebar can't fit below some width (verify in Phase 5, only change if needed) | Spec's "no configured minimum window size" edge case |

---

## Phases & Tasks

### Phase 1: Titlebar (independent of Phase 2/3 — can build in parallel)

| # | Task | Files |
|---|------|-------|
| 1 | Build `FluentTitleBar`: port `TitleBar.tsx`'s exact logic (IN_TAURI check, dynamic window import, drag-region placement, isMaximized sync + onResized, TaskIndicator embed) onto Fluent primitives (`Toolbar`/`Button`/icons from `@fluentui/react-icons`) instead of Tailwind/lucide-react | `packages/ui/src/components/FluentTitleBar.tsx` |
| 2 | Export + smoke-test | `packages/ui/src/index.ts`, `packages/ui/tests/smoke.test.tsx` |

### Phase 2: Placeholder (independent — can build in parallel with Phase 1)

| # | Task | Files |
|---|------|-------|
| 3 | Build `ComingSoonPlaceholder` — takes a `title`/`description` prop so the same component serves Projects/Notes/Calendar/Library with different copy | `packages/ui/src/components/ComingSoonPlaceholder.tsx` |
| 4 | Export + smoke-test | `packages/ui/src/index.ts`, `packages/ui/tests/smoke.test.tsx` |

### Phase 3: Rail shell (depends on nothing, but is the biggest task — build after 1/2 to keep early feedback fast)

| # | Task | Files |
|---|------|-------|
| 5 | Build `FluentRail`: brand mark, New Chat/Search action row (calls back via props, doesn't own the logic), 4 destination `NavItem`s with selection state, user avatar footer (calls back via an `onAvatarClick` prop), and a `children` slot for Recents | `packages/ui/src/components/FluentRail.tsx` |
| 6 | Export + smoke-test (mount with a minimal children stub, matching the existing pattern for other slot-taking components like `ContextSidebar`) | `packages/ui/src/index.ts`, `packages/ui/tests/smoke.test.tsx` |

### Phase 4: Wire into `App.tsx` (depends on Phases 1–3)

| # | Task | Files |
|---|------|-------|
| 7 | Add `activeView` state (`'chats' \| 'projects' \| 'notes' \| 'calendar' \| 'library'`, default `'chats'`); swap `<TitleBar />` → `<FluentTitleBar />`; delete `frontend/src/components/TitleBar.tsx` | `frontend/src/App.tsx`, delete `frontend/src/components/TitleBar.tsx` |
| 8 | Swap `<ContextSidebar>` for `<FluentRail activeView={activeView} onNavigate={setActiveView} onAvatarClick={() => setOverlay('settings')}>`, keeping the existing Recents JSX as its children — restyle that JSX's own markup/classNames to Fluent primitives in place (no state/logic changes) | `frontend/src/App.tsx` |
| 9 | Render `<ComingSoonPlaceholder>` in the main content area when `activeView !== 'chats'`, existing chat content otherwise | `frontend/src/App.tsx` |

### Phase 5: Verification (depends on Phase 4)

| # | Task | Files |
|---|------|-------|
| 10 | Run the spec's full Testing Criteria (below); if the rail+titlebar genuinely can't fit at a small window width, add `minWidth`/`minHeight` to `tauri.conf.json` | `frontend/src-tauri/tauri.conf.json` (only if needed) |

---

## Parallel vs Sequential

| Parallel Group | Tasks | Why |
|---------------|-------|-----|
| Group A | 1–2, 3–4 | `FluentTitleBar` and `ComingSoonPlaceholder` share no files and no logic |

| Sequential | Depends On | Why |
|-----------|-----------|-----|
| Task 5 | — | Independent of 1–4, but built after them so early smoke-test feedback (Phase 1/2) surfaces any Fluent-primitive issues before tackling the largest task |
| Task 7 | Task 1 | Needs `FluentTitleBar` to exist before swapping it in |
| Task 8 | Task 5 | Needs `FluentRail` to exist |
| Task 9 | Task 3, Task 7 | Needs `ComingSoonPlaceholder` and `activeView` state |
| Task 10 | Task 7, 8, 9 | Verifies the finished feature end-to-end |

---

## Testing Plan

No data layer, business logic, or API/integration tests apply — pure frontend, no backend (per spec). Mapped to the spec's Testing Criteria:

**Happy path:**
- `npm run typecheck` and `npm run build` pass clean
- Window controls (minimize/maximize-restore/close) work identically to today, in both dev-browser (hidden) and a Tauri context (present, functional)
- Recents (default view) shows existing chat content unchanged
- Each of the 4 destinations shows `ComingSoonPlaceholder`, not a blank/broken screen
- User avatar opens the existing `SettingsPanel`

**Edge cases** (maps to spec's 6 edge cases):
- Maximize via Windows snap gesture (not the app's own button) — restore icon updates
- Resize to a small window width — no rail/content overlap
- Toggle Recents closed, click a destination — rail stays visible, placeholder still shows
- Drag-reorder a conversation, rename a folder — both still work
- Tab through the rail with keyboard only — every destination reachable with a visible focus ring
- Incognito conversation — its visual marker (if any exists today) is still visible after the restyle; identify what that marker actually is by reading the current `ChatRow`/`ContextSidebar` rendering before starting Task 8, since the spec flags this but doesn't name the exact mechanism

---

## Gate 2 Checklist

**Architecture:**
- [x] Follows the project's existing architecture patterns — shared components in `packages/ui`, consumed via the existing alias; slot/children pattern matches `ContextSidebar`'s own existing shape
- [x] Each layer only calls the layer below — `frontend` depends on `@primnox/ui`, never the reverse
- [x] Components are in the right directories — `packages/ui/src/components/`

**Task Breakdown:**
- [x] All files to change are listed
- [x] All new files are listed with their locations
- [x] Each task is small — one component per task pair (build + export/test), except Task 8 (the App.tsx restyle) which is necessarily larger given it's touching ~20 interdependent state variables' rendering — flagged explicitly rather than falsely split into artificial sub-tasks that would each be incomplete on their own
- [x] Dependencies between tasks are clear
- [x] Parallel vs sequential tasks are marked

**Testing:**
- [x] Data layer tests — N/A, no data layer
- [x] Business logic tests — N/A, no business logic; existing state/logic in `App.tsx` is untouched, only its rendering changes
- [x] API/integration tests — N/A, no backend
- [x] UI tests — smoke-test mounts for all 3 new components, plus the manual/visual Testing Criteria above
- [x] Edge cases from spec are covered in test plan — all 6 mapped, including a new "identify the incognito marker before restyling" step since the spec flagged the risk without naming the mechanism

---

## Next

10 tasks across 5 phases. Task 8 (restyling the Recents JSX in place) is the highest-risk task in this plan — it's the one place real, working, stateful behavior gets touched. Build it carefully and verify against the edge cases before moving on, not just at the end.
