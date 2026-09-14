# Spec: App Shell — Titlebar + NavigationView Rail

**Created**: 2026-09-12
**Status**: draft
**Author**: Aniketh Pani
**Epic**: primnox-fluent-ui-redesign

> **Note (2026-09-12):** Rewritten against the "complete product experience" board (30 screens, navy/blue), which superseded the purple "Adaptive UI" artifact this spec originally cited — before this spec was ever built from, so there's no stale-version history here, only the rewrite itself. The rail structure below (screens 13, 19–22, 26–28 of the board) is simpler than the original draft assumed: 4 destinations, not 7, plus two actions and a settings entry point that turns out to already exist.

---

## Problem

`TitleBar.tsx` and the chat-list portion of `App.tsx`'s left panel (`ContextSidebar`) are CRT-styled and are the last things standing between a working Fluent theme (Feature 1) and an actual Fluent screen in the shipped app. Today the left panel is *only* a chat-history list — there's no destination navigation (Projects, Notes, Calendar, Library) anywhere in the app, even though those four screens are already planned later in this epic (Feature 6). Building the rail now, with placeholders for what isn't built yet, means every later feature has a real nav destination to attach its screen to instead of inventing one at the last minute.

Two things already exist that the original draft of this spec assumed didn't: `SettingsPanel.tsx` is already imported and wired into `App.tsx` (via an `overlay === 'settings'` state, currently triggered from the model switcher), and the board doesn't show "Settings" as a rail destination at all — it's reached however the user menu works (avatar/account row, matching the board's chat screens). So Settings isn't a gap this feature needs to fill with a placeholder; it's an existing, working, still-CRT-styled screen that needs a new entry point, not new content.

## Goal

A Fluent-styled titlebar (window controls, task indicator) and a NavigationView-style rail (destination icons + a "Recents" chat-list section) wired into the real, shipped `App.tsx` — replacing `TitleBar.tsx` and the nav role of `ContextSidebar` — with zero loss of existing chat-list functionality and zero dead-end clicks.

## User Stories

- As a Primnox user, I want the window controls and left rail to look and feel like the rest of the Fluent redesign, without losing my ability to search, pin, organize into folders, or reorder my conversations.
- As the engineer building Feature 3 (chat thread), I want a stable Fluent shell already wired into `App.tsx`, so the content area is the only thing left to replace — not the shell around it too.
- As a user who clicks "Notes" or "Calendar" before those features ship, I want to see something that tells me it's coming, not a blank screen or a dead button.
- As a user who wants Settings, I want to find it in the same natural place (the account/avatar row) as the board shows, even though Settings itself still looks like the rest of the CRT app for now.

## Requirements

**Must-have:**
- New Fluent titlebar component (`packages/ui`, following Feature 1's "shared component lives in packages/ui" pattern) that preserves every piece of existing behavior in `TitleBar.tsx`, restyled only:
  - Renders in both dev-browser and Tauri (buttons only under `IN_TAURI`), same as today
  - `data-tauri-drag-region` on the same elements it's on today (the bar itself and the app-name text) — not container-level, matching the existing "the part the pointer actually lands on" pattern
  - Dynamic `@tauri-apps/api/window` import inside handlers (not a static import), `minimize()`/`toggleMaximize()`/`close()`, `isMaximized()` sync on mount plus `onResized` listener so external maximize (double-click, Windows snap, Win+Up) is reflected, not just this component's own clicks
  - `TaskIndicator` (existing component) still rendered in the titlebar
- New Rail component (`packages/ui`) matching the board's actual structure (screens 13, 19–22, 26–28 — the rail is identical across all of them):
  - **Two actions at the top**: New Chat, Search — these operate on the Recents list below them, not separate destinations. Already functionally exist in `ContextSidebar` today (`newChat()`, `chatQuery`/search).
  - **Four destinations** (always visible, narrow icon rail): Projects, Notes, Calendar, Library — using Fluent `NavDrawer`/`NavItem` with the board's selection indicator. None have real content yet; all four show the shared placeholder. There is no separate "Chats" destination — Recents (below) fills that role, and it's the default view.
  - **Recents** (the existing `ContextSidebar` chat-list functionality, re-skinned on Fluent primitives, not reimplemented): incognito chat, pinned section, folders (create/rename/open/close), day-grouped list, drag-to-reorder, and the existing open/close toggle (`chatsOpen`/`setChats`) — all currently-working behavior carries over unchanged in function, only restyled.
  - **User avatar/account row at the bottom** — the board's entry point for account-level actions. Wires to the *existing* `setOverlay('settings')` mechanism already in `App.tsx`, just from this new location instead of wherever it's triggered from today. `SettingsPanel` itself stays CRT-styled (Feature 7's job to restyle) — this feature only moves its entry point, doesn't touch its content.
- View switching in `App.tsx`: a local `activeView` state (no new router dependency) that swaps the main content area between the existing (still-CRT-styled) chat content and a placeholder screen per unbuilt destination. This is local UI state, matching how the app already manages panel visibility (`chatsOpen`, `overlay` et al.) — not a routing library.
- A single shared `ComingSoonPlaceholder`-style component (Fluent-styled) shown for Projects/Notes/Calendar/Library until Feature 6 ships. One component, not four bespoke ones.
- The destination rail stays visible even when the Recents/chat-list panel is toggled closed (`chatsOpen === false`) — collapsing the list must never hide navigation entirely.
- Keyboard/focus: every rail item (including placeholder destinations) is reachable and operable by keyboard, with a visible focus ring — placeholders aren't excluded from tab order just because they're not "real" yet.

**Nice-to-have:**
- Reveal-style cursor-tracking hover glow on rail items, matching the reference's Fluent chrome (pure polish, not required for the feature to be complete)

**Out of scope:**
- Real screens for Projects/Notes/Calendar/Library — Feature 6
- Restyling `SettingsPanel`'s actual content — Feature 7's job; this feature only relocates its entry point
- The chat thread/composer/content area itself — stays exactly as it is today (CRT-styled) inside the new shell; Feature 3's job
- Any router library addition
- Rail width customization/resize (the board's rail is a fixed width; not introducing user-resizable panels here)

## Data Model

N/A — pure frontend, no backend or database touched.

## API Changes

N/A — no backend endpoints touched.

## UI Changes

- `frontend/src/App.tsx`: replace `<TitleBar />` and `<ContextSidebar>`'s nav role with the new shell; add `activeView` state; render the shared placeholder for the 4 unbuilt destinations; move the account row's `setOverlay('settings')` trigger to the new rail's user avatar.
- New shared components in `packages/ui/src/components/`: the Fluent titlebar, the Fluent rail, and the `ComingSoonPlaceholder`.
- `frontend/src/components/TitleBar.tsx` retired once the new one is wired in (CRT version deleted, not left dead in the tree).
- The Recents/chat-list logic currently inlined in `App.tsx` (search, folders, pinned, day groups, drag) moves into the new Rail component's Recents section — restyled, not rewritten from scratch.
- `SettingsPanel.tsx` itself: unchanged. Only its trigger moves.

## Edge Cases

- **Maximize/restore state drift.** The window can be maximized by a double-click, the Windows snap gesture, or Win+Up — not just this component's own button. The `onResized` listener that keeps the icon in sync must carry over exactly; a stale "maximize" icon on an already-maximized window is a regression this spec explicitly guards against.
- **No configured minimum window size.** `tauri.conf.json` sets an initial `1280x800` but no `minWidth`/`minHeight` — the window can be resized arbitrarily small. The rail and titlebar must not overlap or clip at small widths; if the destination icons genuinely can't fit, that's a signal this feature should also add a `minWidth`/`minHeight` to `tauri.conf.json` rather than let the shell break silently.
- **Recents panel toggled closed while a placeholder destination is active.** The rail's destination icons must stay reachable and functional regardless of the Recents panel's open/closed state — the two are independent, not nested.
- **Drag-to-reorder and folder rename mid-interaction during the restyle.** `draggingId`, `editingFolderId`, and the inline rename/create input in the current `ContextSidebar` are real, working interactions — the re-skin must not silently drop the state wiring for these while changing the visual layer.
- **Long conversation titles / many folders overflowing the Recents list.** Existing truncation/overflow handling in the current chat list must carry over unchanged — this is a restyle, not a rewrite, and overflow bugs are the classic way a "just visual" change turns out not to be.
- **Incognito indicator.** If any part of the current shell visually distinguishes an incognito conversation from a normal one, that distinction must still be visible after the restyle — private conversations losing their visual marker is a privacy-relevant regression, not just a cosmetic one.

## Testing Criteria

**Happy path:**
- App boots with the new Fluent titlebar and rail; window controls work identically to today (minimize, maximize/restore with correct icon, close) both in dev-browser (buttons hidden) and in a Tauri build (buttons present and functional)
- Recents (the default view) shows the existing (CRT-styled) chat content, exactly as today
- Clicking any of the 4 destinations (Projects/Notes/Calendar/Library) shows the shared placeholder, not a blank screen or a broken link
- Clicking the user avatar/account row opens the existing `SettingsPanel` via `setOverlay('settings')`, same as today, just from the new location
- New chat, incognito chat, search, pin, folder create/rename, and day-grouped list all work exactly as before, just restyled
- `npm run typecheck` and `npm run build` both pass clean

**Edge cases:**
- Manually maximize the window via the Windows snap gesture (not the app's own button) — confirm the restore icon updates
- Resize the window to a small width — confirm no overlap/clipping between rail and content
- Toggle the Recents panel closed, then click a placeholder destination — confirm the rail stays visible and the placeholder still shows
- Drag-reorder a conversation and rename a folder — confirm both still work post-restyle
- Tab through the rail with keyboard only — confirm every destination (including placeholders) is reachable with a visible focus ring

## Dependencies

- Feature 1 (`fluent-theme.ts`, `PrimnoxFluentProvider`) — merged into `feature/primnox-new-ui`, including the navy/blue re-seed fix
- `@tauri-apps/api/window` (already a dependency, used today by `TitleBar.tsx`)
- Existing `ContextSidebar` component and chat-list state/logic in `App.tsx` — being restyled and relocated, not replaced
- Existing `TaskIndicator` component — carried into the new titlebar unchanged
- Existing `SettingsPanel` component and its `overlay`/`setOverlay` state — entry point relocated, content untouched
