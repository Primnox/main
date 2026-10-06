# Design: deck-builder

**Date**: 2026-09-23
**Status**: in review (Design Gate)
**Designer**: Claude (main agent)
**Critic**: design-critic agent
**Verdict**: pending
**AI Assets**: no (no generation scripts configured, and v1 decks have no images)
**Spec**: `.planning/specs/deck-builder.md` (Gate 1 passed)
**Prototype**: `frontend/src/components/proto/deck-builder/` on branch `feature/deck-builder`, in the proto gallery.
- Open a state directly with `proto.html?proto=deck-builder&scenario=live|fast|done|problems|stopped|failed|busy&theme=paper|midnight&motion=on|off&width=narrow`.
- It uses real `@fluentui/react-components`, inside `PrimnoxFluentProvider`.

**Token source**: the values below came from running the real library, not by hand. `createDarkTheme(primnoxBrandRamp)` plus the `darkNeutrals` overrides from `packages/ui/src/lib/fluent-theme.ts`, through `@fluentui/react-components`. Slide colours come from `doc_themes.THEMES` (`paper`, `midnight`), with `surfaces()` applied.

---

## Screen inventory

| # | Screen / component | States | Priority |
|---|---|---|---|
| 1 | **Deck card** (in the chat transcript) | planning, building, checking, fixing, catching up, done, done with problems, stopped, failed, reopened, reduced motion, narrow | must |
| 2 | **Stage + agent cursor** (inside the card) | idle, moving, dragging, typing, burst, circling a finding, skipped | must |
| 3 | **Slide design language** (what the layout engine draws) | paper and midnight themes; hero, evidence, reasons, timeline, split-bar, closing | must |
| 4 | **Busy-model notice** (in the transcript) | one cloud profile, several, none set up, sending, sent, waiting | must |

---

## 1. Deck card

```
+--------------------------------------------------------------+  Card, max 680px, padding 16
| Solar panels for Riverside schools   PowerPoint and PDF · paper |  Body1Strong + Caption1 (fg3)
| (o) Slide 3 of 6 · checking                  [>> Skip animation]|  role=status  ·  subtle small
| +----------------------------------------------------------+ |
| |                                                          | |
| |              16:9 stage: the slide being built           | |  borderRadiusLarge, shadow4
| |                                   <\ Primnox             | |
| +----------------------------------------------------------+ |
| [■][■][◌3][ 4 ][ 5 ][ 6 ]                                      |  72x41 thumbs, scroll-snap
| [⤓ PowerPoint] [PDF]                                           |  primary + default, disabled until done
+--------------------------------------------------------------+
```

**Components.** Everything is Fluent v9:
- `Card`, `Body1Strong`, `Caption1`, `Spinner (extra-tiny)`;
- `Button` (`subtle`, `primary`, default) and `Tooltip`;
- `MessageBar` (`warning` / `error`, `layout="multiline"`) and `Link as="button"`.

**Hierarchy.**
- **The stage is the one big thing on the card.** Everything else is small and quiet.
- **The only accent colour is the primary download button and the building thumbnail's outline.** The cursor's periwinkle lives inside the stage.

**States:**

| State | What the user sees | Trigger |
|---|---|---|
| Planning | Spinner + "Planning the slides…"; empty stage reads "Planning the outline"; no thumbnails yet | `deck.started` |
| Building | Spinner + "Slide 3 of 6 · writing"; stage animates; thumbnails fill as each slide *finishes drawing* (not when it arrives) | `deck.outline`, `deck.slide` |
| Checking / fixing | "· checking", then "· fixing an overflow"; the cursor circles the offending box and the fixed text is typed back in | `deck.check`, fixed `deck.slide` |
| Catching up | "· catching up" is appended only when finished slides are queued behind the drawing | queue > 1 |
| Done | ✓ (`colorStatusSuccessForeground1`) "6 slides · ready"; stage becomes a viewer on slide 1; thumbnails are buttons; downloads enabled | `deck.done` |
| Done with problems | ⚠ "6 slides · 1 still needs a look"; warning MessageBar lists each open problem with a `Slide N` link that shows it | `deck.done` with problems |
| Stopped | "Stopped · 4 of 6 slides kept"; unbuilt thumbnails dashed with "—" at 55% opacity; downloads enabled; caption "Both files contain the 4 finished slides." | turn Stop |
| Failed | Error MessageBar "Couldn't plan this deck". Body: the outline wasn't usable after 3 tries; try fewer slides or a larger model. [Try again]. No stage, no files | outline retries exhausted |
| Reopened | Same as Done (or Done with problems). Nothing replays | state read on reopen |
| Reduced motion / Skip | No cursor. Each slide appears whole when it arrives. Status and thumbnails update the same way | `prefers-reduced-motion`, the setting below, or Skip |

**Thumbnails.**
- **Finished:** a real miniature `SlideView`, the same component as the stage, so a thumbnail can't disagree with its slide.
- **Building:** a 2px `colorBrandStroke1` outline with the slide number.
- **Planned:** a 1px dashed `colorNeutralStroke1` outline with the number.
- **Not built** (after Stop): dashed, "—", at 55% opacity.
- **Labels:** each tooltip and accessible name reads "Slide 3: Why the board should decide now (building)".
- **Clickable only once the deck has settled.** During the build, the stage belongs to the build.

**Responsive.** The card lives in a 680px transcript column. The desktop window is the only platform, so the breakpoints are window widths:

| Width | Change |
|---|---|
| ≥ 680 (normal) | As drawn |
| 480–679 | Header meta wraps under the title; stage scales (it is sized from its own width, with fonts scaled from points) |
| < 480 (narrow window, 360 in the prototype) | "Skip animation" becomes an icon button with a tooltip; downloads grow to fill the row; thumbnails scroll with snap |

---

## 2. Stage and agent cursor: the motion design

**Principle.** *The cursor is the progress.* Every gesture stands for something that really happened:
- a slide the layout engine placed;
- text the model wrote;
- a finding the checker made.

It never runs ahead of the build and never keeps going after an error. Only the *manner* is invented: the arc, the pauses, the settle.

**Cursor.**
- **Shape and chip:** the Computer Use pointer's polygon and name chip (`computer/pointer.py::_render`), drawn as SVG and `aria-hidden`.
- **Colour:** brand ramp step 120 `#8E95E1`, the periwinkle of the Primnox mark, where pointer.py uses indigo `(99,102,241)`. pointer.py should follow in a later change so the two agents' cursors match.
- **Chip text:** near-black `#0B0B0D` on the periwinkle chip (7.06:1). White would be 2.79:1.

**Choreography.** This is the decision the prototype forced, with the measurements that drove it:

| Measured | Result |
|---|---|
| Visiting every box, fixed pace | A ten-box slide took about 11 s to draw; the model delivers one every 2–3 s |
| Visiting every box, at 4× | The designed layouts have 14–16 boxes, so still 5–6 s a slide, and 10 s behind by slide 6 |
| **Cap of 5 visits per slide, plus bursts, with adaptive pace** | **At most 0.33 s behind at a 2.6 s cadence, and never behind at 4–6 s (the realistic range for a local 9B)** |

The rules that came out of it (`timeline.ts`, pure and seeded, ready to unit-test):
1. **At most 5 cursor visits per slide:** the title, then the 4 heaviest elements. Weight is area for shapes, size² × length for figures.
2. **Every other box arrives in a burst next to its nearest visited element.** All boxes in the burst appear together over 260 ms. A label inside a bar belongs to the bar.
3. **A visit** is: move (a curved path, `curveDecelerateMid`-like easing, a 4 pt overshoot then settle), press (scale 0.9 for 70 ms), then drag the box out (a dashed periwinkle outline growing from the corner, eased in and out). Titles and figures are typed letter by letter; body text a word at a time, capped at 900 ms per box.
4. **Adaptive pace:**
   - speed = drawing time at normal pace ÷ (average gap between slides arriving × 0.9 − one frame per action);
   - clamped to 0.75×–4×, and never below the catch-up speed (+75% for each extra queued slide);
   - the gap is a moving average of what is actually observed, starting from a 3 s guess.
5. **Deck furniture is never animated.** The footer rule, deck name and page number are there when the slide starts.
6. **Checking:** the cursor moves to the offending box and draws an ellipse around it over 520 ms, in `#faa06b` on dark slides and `#bc4b09` on light ones (the dark-theme orange is only 1.85:1 on paper), with a chip giving the finding ("Runs 64pt past its box"). It waits 700 ms, clears the box, and types the fixed text back in.
7. **Skip is sticky for the rest of the deck.** Whatever is mid-draw lands complete, and so does everything queued.
8. **Stop:** every slide that has *arrived* lands complete (it is finished data), nothing further is drawn, and the cursor disappears.

**Reduced motion: a real finding on this machine.** Both the prototype's browser and the user's Windows (AtlasOS disables "Animation effects") report `prefers-reduced-motion: reduce`. Honouring it blindly means this user never sees the feature. The design:
- **The setting.** Settings → Appearance → *Build animation*: **Follow Windows** (default) / **Always show** / **Never**.
- **When Follow Windows turns it off**, the deck card's status line gets a quiet caption, once per install: "Animation is off because Windows' Animation effects setting is off. [Change]".
- **Always show** still stops shaking: no overshoot, no jitter, eased moves only.

**Performance requirements.** These came from the prototype, where the first version fell seconds behind for this reason:
- The cursor is positioned by writing `transform` to its element, never through React state: moving at display rate through state re-rendered the whole transcript every frame.
- Typing re-renders only when a new letter or word appears; bursts re-render 8 times at most.
- `SlideView` is memoised, so thumbnails never re-render while the stage animates.

**Motion plan:**

| Element | Animation | Trigger | Duration | Easing |
|---|---|---|---|---|
| Cursor move | Curved path + 4 pt overshoot/settle | Visit | 180–520 ms ÷ pace | decelerate (≈ `curveDecelerateMid`) |
| Box drag-out | Width and height from 0 to full, dashed outline | Visit | 180–420 ms ÷ pace | ease-in-out (≈ `curveEasyEase`) |
| Box fill appears | background, opacity | End of drag | 150 ms (`durationFast`) | ease-out |
| Burst | Grouped reveal, text counted in | After a visit | 260 ms ÷ pace | linear |
| Finding circle | Stroke-dashoffset draw | `deck.check` | 520 ms ÷ pace | decelerate |
| Thumbnail fills | none (appears) | Slide finished drawing | — | — |
| Reduced motion / Never | Everything instant | setting | 0 | — |

---

## 3. Slide design language: why the first version looked basic

The first prototype slides were a navy page, a title and three identical boxes on every slide. The user's verdict was "basic af", and that was right. No photos is a v1 constraint, so everything that makes a deck feel designed has to come from what the engine can draw. Every item below maps onto both python-pptx and reportlab: ellipses, strokes, fill alpha, tracking, upper-casing.

1. **Kicker above each title** ("02 · TIMING", 12 pt, 600, tracked 0.14 em, upper-case, accent colour). The deck reads as chapters.
2. **Scale contrast.** Figures at 124 pt beside 13 pt labels; titles at 32–60 pt; body at 16–19 pt. Never everything at one size.
3. **Asymmetry.** A title column beside the content (the reasons slide), and a big number beside a chart (the evidence slide), rather than centred stacks.
4. **One visual per slide that carries the point:**
   - a real bar comparison (district average vs Oak Hill);
   - a proportional split bar (30% rebate, 70% bond);
   - a timeline with filled, half-filled and hollow nodes for done, next and later.
5. **Rhythm across the deck:**
   - a statement opener (big off-canvas circle and ring);
   - a full-colour closing slide (primary background, `onPrimary` text);
   - content slides between them.
6. **Furniture.** A 1 pt footer rule, the deck's short name, and "02 / 06".
7. **The theme sets the mood; the default is `paper`.** Warm off-white, ink text, indigo primary, burnt-orange accent reads as editorial. The `midnight` theme stays, and the same layouts render in both. `onPrimary` is part of the theme, because on midnight the text on a primary block must be dark (light-blue primary) and on paper it must be light.

The six layouts in the prototype are hero, evidence, reasons, timeline, split-bar and closing. They're candidates for the spec's roughly 11-layout set. The plan phase maps them onto the spec's list: hero, kpi → evidence, bullets → reasons, process/timeline → timeline, compare → split-bar, closing.

---

## 4. Busy-model notice

```
(i) Your local model is busy
    It's building your deck (slide 4 of 6). This message will be answered
    when it's free, or you can send just this one to a cloud model.
    [shield] Names and personal details are scrubbed before anything leaves this PC.
                                         [Keep waiting] [☁ Send to Aerolink]
```

- **`MessageBar intent="info"`, not warning.** Nothing is wrong. It sits in the pending turn's slot, under the message it's about.
- **Neither button is primary.** Waiting is what happens anyway, and the cloud option moves the message off the PC: the product should not lean on that choice with its accent colour. The cloud button names the profile, so the destination is explicit.

**States:**

| State | What the user sees |
|---|---|
| One keyed profile | [Keep waiting] [☁ Send to {profile}] |
| Several | [Keep waiting] [☁ Send to a cloud model ▾] → a Menu of profiles, each with its model as secondary text |
| None set up | Body ends at "…when it's free."; caption "No cloud model is set up. Add one in Settings"; only [Keep waiting] |
| Sending | The cloud button shows a Spinner and "Sending…"; both buttons disabled |
| Sent | Replaced by a caption: "Sent to Aerolink · claude-haiku-4-5. Personal details were scrubbed first." It stays as the turn's route note |
| Waiting | Replaced by "(spinner) Waiting for your local model"; it disappears when the turn starts |
| Local model frees up first | The bar disappears and the turn runs locally, as if Keep waiting had been clicked |

---

## Accessibility

- [x] **Contrast:**
  - card text `#F2F2F5` / `#C8C8D0` on `#17171C`;
  - cursor chip `#0B0B0D` on `#8E95E1` (7.06:1);
  - slide text on the paper theme: ink on `#F6F4EF`;
  - `onPrimary` on primary blocks is chosen per theme, and the build's checker enforces 4.5:1 on every text box.
- [x] **Keyboard:** Skip, the thumbnails (once settled), problem links, the downloads and the busy-bar buttons are all reachable, in visual order. Thumbnails are `button`s with `aria-disabled` until settled and `aria-current` on the one shown.
- [x] **Screen readers:**
  - progress is announced through `role="status"` in the prototype and through `AriaLiveAnnouncer` in the build;
  - the cursor, rings and circles are `aria-hidden`;
  - the card is labelled "Slide deck: {topic}".
- [x] **Motion:** reduced motion and the *Build animation* setting are covered above.
- [x] **Not colour alone:** done, problems and stopped each have an icon and words, and building thumbnails have a number and an outline style, not just a colour.
- [x] **Disabled downloads use `disabledFocusable`**, and their tooltip says why: "Available when the deck is finished".

## Self-check

1. **Real app or generic AI template?** The card uses the app's own Fluent tokens. The slides avoid the tells: no purple gradient, no three identical cards, no centred-everything, and real copy with real structure.
2. **Clear hierarchy?** The stage dominates; status is secondary; controls are small.
3. **Does the accent draw the eye to what matters?** Only the primary download, and the building thumbnail.
4. **Enough whitespace?** On the slides, yes: an 832 pt content width inside 64 pt margins, with a footer zone.
5. **Specific copy?** "Slide 3 of 6 · fixing an overflow", "Runs 64pt past its box", "Both files contain the 4 finished slides."
6. **All states covered?** See the tables above.

## Open questions for the plan

- **Match pointer.py's colour to the brand periwinkle**, so Computer Use and the deck cursor look like the same agent.
- **Make `paper` the default deck theme.** It's `midnight` today (`doc_themes.DEFAULT_THEME`).
- **Build the *Build animation* setting before this feature ships.** Otherwise, on this user's machine the cursor never appears.
