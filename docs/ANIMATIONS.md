# Animations — every motion in the Primnox app, in one place

Catalogue written 2026-12-01 from the code on `main`. It lists every animation the
live app runs: what it shows, where it lives, where it is used, how long it takes,
and what it does when the system asks for less motion. For the look these belong
to (colours, surfaces, the fluid language), see [DESIGN.md](../DESIGN.md).

**For other sessions:** read this before adding or changing motion. Reuse a piece
from here before inventing a new one. If you add one, add a row here in the same
commit.

## Where motion lives

| File | What is in it |
|---|---|
| `frontend/src/styles/motion.css` | The five shared curves, screen and list arrivals, chat bubbles, button squish and jelly, sidebar nudge, field focus |
| `frontend/src/styles/fluid-surfaces.css` | Aurora, the liquid selection blob, drops and Send, composer focus ring, the thread, the Primnox drop on Home, sheen |
| `packages/ui/src/components/fluid-loaders.css` + `FluidLoaders.tsx` | Every "something is happening" loader (Q2, G1b, T4, W1, R1, Y2, D2+D5, C1–C5, S5, B1–B5, A4, P1–P5, U1/U2) |
| `packages/ui/src/components/GooSpinner.tsx` | The general loader: three drops that merge. A drop-in for Fluent's `Spinner` |
| `packages/ui/src/components/LiquidSelection.tsx` | Measures and moves the selection blob |
| `motion/react` (Motion 12) | Two components only: `TurnBlock.tsx` and `RecoveryBlock.tsx` |
| Griffel `animationName` in a component | Study board drawing (`study/shapes.tsx`, `study/maths.tsx`, `StudyStage.tsx`) and the activity dot in `ControlPanel.tsx` |

`motion.css` and `fluid-surfaces.css` are imported once, in `frontend/src/main.tsx`.
`fluid-loaders.css` comes in with `FluidLoaders.tsx`. The codes in brackets (Q2, T4,
C3…) are the IDs from the loader samples the user picked from. Keep them in
comments so a change can be traced back to the sample.

## The curves

Defined on `:root` in `motion.css`. Borrowed from the Paydrop project. Use these
names, never a fresh `cubic-bezier`.

| Variable | Value | Use it for |
|---|---|---|
| `--pnx-ease-out` | `cubic-bezier(0.23, 1, 0.32, 1)` | Everything that arrives, leaves or answers a press. Most of the way in the first third, then a long soft landing |
| `--pnx-ease-spring`, `-pop`, `-bubble` | the same curve | Older names, kept so their users need no change. Nothing overshoots |
| `--pnx-ease-inout` | `cubic-bezier(0.77, 0, 0.175, 1)` | Something already on screen moving to another place |
| `--pnx-ease-travel` | `cubic-bezier(0.32, 0.72, 0, 1)` | A long way across the screen: the message box, from home to the foot of the chat |

Rules (2026-12-17, from `backend/primnox2/skills/ui-feel`): what is done often stays under 300 ms. Leaving is
quicker than arriving. A shortcut (Ctrl, Alt or Cmd with a key) is not kept waiting: `lib/inputKind.ts`
marks `<html>` for a moment and the motion is left out. Nothing grows from a point.

## 1. Arrivals — things coming onto the screen

| Animation | Class | Duration and curve | What you see | Used in |
|---|---|---|---|---|
| Screen lift | `.pnx-page` | 380 ms, out | The screen blurs up from 14 px below. No overshoot | `App.tsx` (one wrapper for every screen); `SettingsView.tsx` replays it on each tab switch |
| List rise | `.pnx-stagger` on the parent | 320 ms each, out, steps of 40 ms shrinking to 6 | Rows rise one after another, first appearance only; all there in about half a second | Calendar, Code (`CodeParts`, `CodeView`), Library, Memory, Notes, Projects, Start screen, Study home, Settings › Tools and Integrations |
| Your message | `.pnx-bubble-in` | 320 ms, out | Rises out of the composer's corner (origin `--pnx-origin`, default bottom right) | `ChatView.tsx`, new turns only |
| The reply | `.pnx-reply-in` | 340 ms, out, 60 ms delay | Rises under your message | `ChatView`, `CodeView`, `StartScreen` |
| Task steps | `.pnx-flow` on the parent | 280 ms, out, no stagger | Each step of a running Code task rises as it arrives | `CodeView.tsx` |
| Pop | `.pnx-pop` | 220 ms, out | A tick, badge or chip fades in from 80% of its size | Every Copy button's tick, badges, the find bar, names in the viewer |
| Menu, popover, list box | `.fui-MenuPopover`, `.fui-PopoverSurface`, `.fui-Listbox` | 180 ms, out | Grows from 96% out of the corner nearest its button (`data-popper-placement`) | Everywhere |
| Tooltip | `.fui-Tooltip__content` | 125 ms, out | Grows out of its button. The next one along is simply there | Everywhere |
| Dialog | `app/Dialog.tsx` | 220 ms in, 120 ms out; 80 ms fade by shortcut | From 96% of its size, from its centre. Use this `Dialog`, not Fluent's | Every dialog |
| Turn block | `motion.div` in `TurnBlock.tsx` | 200 ms, `[0.23, 1, 0.32, 1]` | A turn fades in from 8 px below | Chat and Code threads, Thinking block, context rail |
| Recovery card | `motion.div` in `RecoveryBlock.tsx` | 200 ms | Fades in from 4 px above. Its details open by growing in height | Error recovery under a failed step |
| Row menu | inline style in `RowMenu.tsx` | 150 ms | Scales 0.96 → 1 and fades in from the corner it opens toward | Chat row, model switcher, account menu, recents |
| Jump to latest | `.pnx-jump` | 420 ms, spring | A glass drop rises 8 px and grows from 0.85 over the composer when you scroll up from the end of a chat. Still under reduced motion | `ChatView.tsx` |
| Drop target | `.pnx-composer[data-dropping]` | 300 ms, the composer's own border and shadow transition | Files held over the composer brighten its ring and tint it | `ChatView.tsx` |
| Ask about this | `.pnx-quote` | 360 ms, spring | Selecting text inside a reply raises a small glass pill above it; clicking quotes the passage into the composer. Still under reduced motion | `ChatView.tsx` |
| Greeting | `.pnx-hello` | 620 ms, out, words 90 ms apart | The greeting's words rise in one after another, once per opening of the app | `ChatHome.tsx` |
| Hidden words | `.pnx-hid` | 460 ms, inout, bars 110 ms apart; off 320 ms, out | An ink bar slides over each part of your message the model never saw, as the backend tells it. Pointing at it or pressing it sinks it to a thin line under the words. Already on in a chat opened again | `HiddenWords.tsx` |
| Chat to tile | `foldInto` in `lib/morph.ts` | 560 ms, out | A chat you leave with New chat goes back to being its tile. Nothing for a shortcut, for one scrolled away, or for one not on the desk | `App.tsx` |
| Changed digit | `.pnx-roll` | 320 ms, out | Only the digits that changed roll up ("48 min" to "47 min") | `desk/Rolling.tsx` |
| Study links | Griffel in `StudyStage.tsx` | 250 ms after a 400 ms delay | Links on a lesson board fade in after a shape moves | Study |

## 2. Feedback — answering what you did

| Animation | Where | Duration and curve | What you see | Used in |
|---|---|---|---|---|
| Button press | every Fluent button (`motion.css`) | press 90 ms, back 150 ms | Scales to 0.97 under the pointer | Everywhere |
| Row and card press | every other `<button>`, and the rail's items | 160 ms back | Scales to 0.985 | Chat rows, cards, tiles |
| Jelly | `.pnx-jelly` | 550 ms | The main action of a screen wobbles on hover: squash, overshoot, settle. Hover devices only. Kept to a few buttons on purpose | Calendar, composer actions, rail, Library, Memory, Notes, Projects, Study home |
| Sidebar nudge | the current `NavItem` icon | 520 ms, spring | The icon of the screen you just chose springs up 22 % with a small tilt | The rail |
| Rail hover | `NavItem` | 200 ms, out | Hover fades in rather than snapping | The rail |
| Liquid selection | `LiquidSelection` + `.pnx-liquid` | stretch 180 ms, then settle 420 ms, spring | One blob under the selected item stretches over the old and new item, then settles on the new one. A resize re-measures without animating | `FluentRail.tsx` |
| Send swell | `.pnx-send` | 500 ms, spring | Send grows to 1.08 and becomes a glossy drop when there is text | `ComposerActions.tsx` |
| Composer focus | `.pnx-composer` | ring 500 ms, out | Focus spreads a soft 4 px brand ring | `ChatView.tsx` |
| Field focus | Fluent inputs, search, dropdowns | 240 ms, out | Focus arrives as a glow that grows | Everywhere |
| Pour | `app/liquid/engine.ts` | 1.25 s | A drop falls, swells and runs out into the card under it; the words come up where it has got to. Only for a card seen being written | Cards in a reply, when the style is Poured or Liquid (Settings › Appearance › Style) |
| Drop thinking | `app/liquid/ThinkStage.tsx` | while a reply has no words yet, after 500 ms | The drop, large, sends a thread to each thing it uses and drinks by it; three at most | Chats, in Poured and Liquid |
| Ripple | `app/liquid/engine.ts` | 1.5 s | A ring runs through the liquid from where it was touched | Cards, and tiles when they are pointed at |
| Sheen | `.pnx-sheen` | 900 ms, out | A highlight passes over a card on hover | Theme and colour cards in Settings › Appearance |
| Code fold | Griffel `pre_motion` in `CodeBlock.tsx` | 420 ms, out | Show all / Show less ease the block's height between measured pixel heights, then release the limit so a streaming block can keep growing. Instant under reduced motion | `CodeBlock.tsx` |
| Shortcut hint | Griffel `hint` in `FluentRail.tsx` | 160 ms, out | The key hint on New chat and Search fades in on hover or keyboard focus and out when the pointer leaves. Instant under reduced motion | `FluentRail.tsx` |
| Reconnecting | `.pnx-flow` rise + `GooSpinner` (extra-tiny) | 380 ms, out | The reconnecting line rises in under the composer after the 2 s grace; the drops keep merging while it waits. Rise off under reduced motion, as for every `.pnx-flow` child | `ChatView.tsx` |
| Incognito home | `.pnx-pop` on the eye-off mark, `.pnx-flow` rise on the note | 460 ms pop / 380 ms out | The mark pops in where the Primnox drop would breathe; the note rises under the heading. Both off under reduced motion | `ChatHome.tsx` |
| Note opens (narrow) | `.pnx-page` | 380 ms, out | At phone width an opened note rises in over where the list was. Off under reduced motion | `NotesView.tsx` |
| Settings tab scroll | native `scrollTo` smooth | browser | The chosen tab glides to the middle of the narrow tab row. Instant under reduced motion | `SettingsView.tsx` |
| Ink on a tile | `.pnx-bead`, `.pnx-give` | bead 1100 ms, inout; the give 700 ms, out | Point at a tile: a bead of its colour runs along the drawing's heavy line and one part gives (a wheel turns, steam rises, the plane climbs). Both go back the way they came. The bead repeats (2 s) only while the tile's chat or session is at work. Empty places do the same (`.pnx-empty`) | `desk/ink.tsx`, `DeskArt`, `Motif`, `Scene` |
| Small tile in the sidebar | `.pnx-mini-tile` | 220 ms, out | A chat's colour, before its name, grows a little as its row is pointed at | `RecentsPanel.tsx` |
| Marker | `.pnx-marker-stroke` | up to 230 ms a line, linear, 700 ms at most | A marker goes over the words you mark, a line at a time; then the browser's own highlight stays. At once under reduced motion | `markers.ts` |
| The mark's states | `[data-pnx-mark]` on `<html>` | working 2.6 s loop; the others 900 ms, out | The flag moves while something is being written, hangs offline, is half furled from eleven to five | `liveMark.ts`, every `PrimnoxMark` |
| The drop catches | `[data-catching]` on `.pnx-desk` | 600 ms, out | The drop on Home takes a little of the colour of the tile pointed at | `Desk.tsx` |
| Remembered | `.pnx-kept-one` | 340 ms, out | A line rises under a reply that put something into memory | `Remembered.tsx` |
| Margin note | `.pnx-note` | 320 ms, out | A note comes out from the words it is about; others move down for it (260 ms). At once under reduced motion | `MarginNotes.tsx` |
| Stamp | `.pnx-stamp` | 1.9 s: down in 190 ms, then dries away | Comes down where you pressed once something has been exported, committed, pushed or sent. Under reduced motion it is there, then gone | `stamp.tsx` |
| Carrying a tile | `[data-lifted]`, `[data-aimed]` | 180 to 220 ms, out | Picked up, a tile comes off the desk (103%, a shadow), leans up to 4° the way it goes and hangs straight when it stops; the one it would trade with makes way (95%, ringed). Let go over nothing, it glides back (320 ms). No lean under reduced motion | `desk/useTileDrag.ts` |
| Tiles trading places | `tradePlaces` in `lib/morph.ts` | 420 ms, out | Both go to each other's place, growing or shrinking to fit, the carried one on top. At once under reduced motion | `Desk.tsx` |
| Pin | `.pnx-tile-pin` | 160 ms, out | An ink pin comes up in the corner of the tile pointed at, and stays, without its disc, while pinned | `Desk.tsx` |
| Paper on a tile | `.pnx-tile-picture` | 420 ms, out | The page on a tile lifts 8 px and straightens | `Desk.tsx` |
| Starter in the box | `useGhost` | 14 ms a letter | Pointing at a starter writes what it would put in the message box, as its placeholder; gone at once when you leave | `SmoothTextarea.tsx` |
| Colours pour | `pour` in `packages/ui/src/lib/pour.ts` | 700 ms, inout | Light, dark, a palette or a background spreads from the button that chose it. At once under reduced motion | Settings › Appearance |
| Cover drift | `pnx-cover-drift` | with the scroll | A chat's cover drawing goes a little slower than its words as it leaves | `desk.css` |
| Picture zoom | `.pnx-zoom` | 280 ms, out | Switching a preview between fitted and full size eases the picture in from 0.94 scale. Full size scrolls so the clicked point stays under the pointer. Still under reduced motion | `FilePreviewDialog.tsx` |

## 3. Ambient — the app being alive

| Animation | Class | Timing | What you see | Used in |
|---|---|---|---|---|
| Aurora | `.pnx-aurora` | 18 s and 22 s loops | Two blurred pools of brand colour drift slowly across the top of the main area | `App.tsx` |
| The Primnox drop | `.pnx-pdrop` | morph 9 s, breathe 4.5 s, satellites 7 s | The three-colour drop on Home changes shape, breathes, and two small drops orbit and are drawn back in | `ChatHome.tsx` |
| Activity dot | Griffel in `ControlPanel.tsx` | 1.6 s loop | An 8 px brand dot pulses while work is running; grey and still when idle | `ControlPanel.tsx` |

## 4. Loaders — something is happening

The principle: **one loader per kind of waiting**, so the user can tell what the
app is doing without reading. `GooSpinner` is the fallback when nothing more
specific fits. Every loader is `aria-hidden`; the words next to it are what is
announced. All loaders draw from three colour slots: `--ld-1` (brand tone 120),
`--ld-2` (brand tone 90), `--ld-3` (lavender, tone 150). Scale one with
`--ld-scale` or the `scale` prop, never with a second set of sizes.

### A reply's stages

**The line that says what is being done** (2026-12-22, `app/WorkLine.tsx`, `.pnx-work` in `motion.css`), shared by
Chat and Code: *[mark] Searching the web for “goa trains”… 6s ›*. The words before leave upward (200 ms) as the next
rise in (320 ms) with a light passing over them; each is held at least 500 ms, so quick steps don't flicker. Words too
long for the line fade out before the time. › opens the steps so far (260 ms). In Chat the time is the step's own.

Its mark in Chat is `WorkMark` (`packages/ui`, `work-mark.css`): four small drops that run (460 ms) from one shape to
the next as the work changes. Transform and opacity only; under reduced motion each shape is held still.

| Shape | Kind of work |
|---|---|
| Three in a row, dimming in turn | waiting its turn |
| One drop, breathing | thinking |
| A comet going round | searching the web or your files |
| Two rows, moving along | reading a page, file or folder |
| Stairs, hopping in turn | running code, apps, other tools |
| A square turning by quarters | making slides, drawings, documents |
| Three coming in to one | memory, context, skills |

Code passes its own marks (C1–C5, `StepGlyph`). The Primnox drop stays at the foot of the chat, in its moods.

`TurnLoader({ status })` picks a loader for a reply's stage outside the chat. `streaming` and
`awaiting_input` show nothing here, because the caret and the waiting drop take
over.

| Stage | Component | Code | Loop | What you see |
|---|---|---|---|---|
| `queued` | `QueuedLoader` | Q2 | 5.6 s | Two blobs in a slow lava lamp. Calm on purpose: nothing has started |
| `building_context` | `GatherLoader` | G1b | 2.4 s | Small orbs spiral into a core, which squishes as each one lands |
| thinking (any other status) | `ThinkLoader` | T4 | 2.2 s | A drop falls, squashes on landing, and two rings spread |
| `tool_running` | `ToolOrbit` | R1 | 1.6 s | A comet with a tail circles the tool's icon |
| `streaming` | `.pnx-streaming` on the message | W1 | 0.55 s | A caret at the end of the arriving text squashes and stretches |
| `awaiting_input` | `WaitingPip` | Y2 | 3.2 s | A drop rests on the question card and hops now and then, with its shadow |

Used in `ChatView` (through `TurnLoader`), `CodeView`, `FluentProcessBlocks`,
`FluentTurnBlocks` (waiting drop) and `MarkdownMessage` (caret). The
`WriteCaret` component exists, but the app uses the `.pnx-streaming` CSS caret
instead, so the component is currently unused.

### Code reading, by mood (C1–C5)

`CodeReadLoader({ mood })`, used in `CodeView.tsx`. The mood comes from
`codeMoodFor(facts)`, so the loader shows how the agent is reading:

| Mood | Chosen when | Loop | What you see |
|---|---|---|---|
| `investigating` | the read follows a failure | 6 s | A lens drifts over the lines, then leans in on one, which lights up |
| `satisfied` | it is re-reading its own edit | 3.4 s | Lines pop as they are checked, then a check mark settles in |
| `curious` | search, grep, glob, list or find | 2.6 s | A drop hops between lines in little arcs, lighting each |
| `eager` | the third read in a row, or more than 40 kB | 1.3 s | A quick bright wave runs down the lines |
| `focused` | anything else (one file) | 5 s | A highlight band rests on each line before moving on |

The checks run in that order: a failure wins over everything.

### Study

| Component | Code | Loop | What you see | Used in |
|---|---|---|---|---|
| `DrawFillLoader` | D2+D5 | 4.4 s | A pen draws a circle and a square, then liquid fills each shape | `StudyCards.tsx` |
| Board ink (Griffel `draw`) | — | 700 ms, once | Shapes and maths on a lesson board draw themselves stroke by stroke | `study/shapes.tsx`, `study/maths.tsx` |

### Lists and screens

| Component | Code | Loop | What you see | Used in |
|---|---|---|---|---|
| `SkeletonRows({ rows, flat })` | S5 | 3.4 s | Placeholder rows pour out of drops in the shape of the coming list, with a sheen. `flat` drops the icon column | Code, Library, Memory, Notes, Study, study material picker |

### Buttons that are busy (B1–B5)

Picked by what the button waits for. `BusyIcon` gives an icon; `busyButtonClass`
dresses the whole button.

| Kind | How | Code | What you see | Used in |
|---|---|---|---|---|
| `network` — the internet or a model | `BusyIcon` | B1 | Three goo dots sway through each other | Providers settings |
| `local` — quick work on this PC | `BusyIcon` | B3 | A drop and a smaller one circling, 0.9 s | Available, no caller yet |
| `transfer` — moving a file | `busyButtonClass` + `BusyFill` | B2 | Liquid fills the button from behind its label. Shows the real percent when known, rolls through when not | Library |
| `long` — a job that runs on | `busyButtonClass` | B5 | A current runs around the button's edge, 1.6 s | Chat, Library |
| `retry` — trying again after a failure | `busyButtonClass` | B4 | The button jellies gently, 1.8 s | Chat, Library |

### App start

| Component | Code | Loop | What you see | Used in |
|---|---|---|---|---|
| `SplashLoader({ label })` | A4 | 3.6 s | Rings ripple out, the mark springs up, and "PRIMNOX" settles its letter-spacing, with the label under it | `AccountGate.tsx` |

### Background work (P1–P5)

`ReadyChip({ kind, label, percent })`, a small pill in Settings. Each job has
its own look so two running at once can be told apart. A number shows only where
one is known.

| Kind | Code | What you see |
|---|---|---|
| `sandbox` | P1 | A small orb, while the whole chip fills slowly over 14 s and never claims a number |
| `provider` | — | Goo dots |
| `memory` | P3 | A round flask that fills (to the percent, or slowly when unknown) |
| `model-download` | P4 | A bar led by a wobbling drop |
| `backup` | P5 | A ring that fills, or spins when unknown |

### Updates (U1, U2)

| Component | Code | What you see | Used in |
|---|---|---|---|
| `UpdateDropIcon` | U2 | A drop falls into a tray, which swells as it lands, 1.5 s | `UpdateButton.tsx` |
| `WaveBar({ percent, label })` | U1 | A progress bar filled with a rolling wave. Without a size it rolls through | `UpdateButton.tsx` |

### The general fallback

`GooSpinner({ size, label })` — three drops (brand foreground 1, brand
foreground 2, lavender) sway through each other and merge, 1.4 s. Takes Fluent
Spinner's sizes, from `extra-tiny` (5 px drops) to `huge` (13 px). Used in about
45 places across settings, dialogs, panels and blocks. Prefer a specific loader
above when one fits.

**How the merging works.** Drops are blurred, then the alpha is cut hard with an
SVG `feColorMatrix`, so overlapping blurs read as one shape with a neck. Each
loader carries its own filter with its own id (`useGoo()` in `FluidLoaders.tsx`),
because a filter referenced from elsewhere disappears with whatever drew it. Do
not share one filter across the page.

## Reduced motion

Every animation is meant to stop when `prefers-reduced-motion: reduce` is set.

- **`motion.css`:** arrivals happen at once; no squish, jelly or nudge.
- **`fluid-surfaces.css`:** aurora, the Primnox drop and its glow stop; the
  selection blob, Send, composer and sheen lose their transitions.
- **`fluid-loaders.css`:** every loader holds a calm resting frame: the drawing
  shows finished, skeleton rows sit still, the splash shows the mark and name,
  orbs and rings are hidden.
- **`GooSpinner`:** the three drops hold apart, still three, still "working".
- **Griffel animations:** the `ControlPanel` dot stops.

- **`motion/react`:** `TurnBlock` and `RecoveryBlock` honour it because the app is
  wrapped in `<MotionConfig reducedMotion="user">` in `frontend/src/main.tsx`.
  Motion then drops movement and keeps only fades.
- **Study:** board drawing shows finished, and the link fade is skipped.

`RowMenu` animates with an inline transition (150 ms, `--pnx-ease-out`). It has
no reduced-motion rule; the move is a 4 % scale over 150 ms.

## Defined but unused

`.pnx-glass` (class), `WriteCaret` and
`BusyIcon kind="local"` (components). Use them before writing a new one.

## Legacy, not in the live app

`frontend/src/styles/tailwind.css` (`px-spin`, `px-breathe`, `px-sleep`,
`settings-panel-in`) and `progressive-disclosure.css` (`slideDown`, `slideUp`)
belong to the retired Tactical Telemetry system. Only the prototype gallery
(`frontend/proto.html`) imports them. Do not build on them.

## Adding a new animation

1. Check the tables above for one that already says what you need.
2. Use the curves, never a new `cubic-bezier`. Overshoot only on small things.
3. Take colour from Fluent tokens or the `--ld-*` slots, so light and dark mode
   both follow. No hex values of its own.
4. Animate `transform` and `opacity`. Avoid animating layout (`width`, `top`)
   unless it is the point, as in the selection blob.
5. Add the `prefers-reduced-motion` rule in the same file, with a resting frame
   that still reads correctly.
6. A loader is `aria-hidden`; put the words next to it.
7. Add a row to this file in the same commit.
