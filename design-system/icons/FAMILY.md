# Primnox icon family — contract (draft)

Drafted 2026-12-12 with the `icon-design` skill (jaksenc/icon-design, v0.2.0). Status of every
rule is **observed** (the existing product shows it) or **proposed** (recommended here, with the
evidence). **Acceptance: none recorded.** A rule becomes accepted only when the product owner signs
off; add who and where under each rule when that happens.

Evidence lives in `specimen/`: `make_specimen.py` draws the candidates, `candidates/` holds the 42
SVGs, `gallery.html` is the skill's own gallery, `make_review.py` builds `review.html`, and
`review-1x.png` / `review-2x.png` are the Visual pass renders this document cites.

## Why a family at all

Primnox has 237 different Fluent icons in use (a long tail), and its own character is *fluid*: drops,
ribbons, one blob that stretches to the selected item, glass, springy arrival, one periwinkle hue,
calm and premium (`DESIGN.md`, "The fluid language"). Fluent's outline icons are neutral and
corner-heavy; they do not carry that character. The plan is an `@primnox/icons` package that draws
the most-used concepts in Primnox's own hand and falls back to Fluent for the rest.

## Contract

| Field | Rule | Status |
| --- | --- | --- |
| **Character** | Fluid and calm. Round caps and joins everywhere; soft corners, not sharp ones; shapes built from circles and continuous curves where the subject allows (drop, bubble, magnifier); slight asymmetry is welcome (the chat tail, the send plane); no ornament. One recurring signature: the **drop** (the memory glyph, its highlight arc, and round terminals), which echoes the loaders and the send button. | proposed |
| **Use size** | 16 px in dense controls (row actions, chips, step rows) and 20 px in the rail, toolbars and menus. Text beside them is 13–14 px. Nothing drawn for 24. | observed (Fluent sizes in code: 16/20 dominate; the rail forces 20) → 24 dropped: proposed |
| **Masters** | Two drawings per concept: a **20 master** and a **16 master** (own geometry, not a shrunk copy). | proposed, evidence below |
| **Weight and paint** | Stroked outline, `currentColor`, no hard-coded colour. **1.5 px at both masters** (in each master's own units). Accent colour is applied by the host for active state, never baked into the SVG. | proposed |
| **Bounds** | 20 canvas with a 16 live area (2 px padding); 16 canvas with a 13 live area. Circles and diagonal shapes may overshoot the live area by up to 0.5 px so they read as equal in mass to squares. | proposed |
| **Construction** | Corner radius 2 on rectangles in the 20 master (≈13 % of the live area), 1.6 in the 16 master. Speech bubble corners ×1.2. Folds and inner details use radius ≤ 1. Round caps; round joins. Strokes end on whole or half pixels where the geometry allows. | proposed |
| **Detail** | The 20 master may carry one secondary detail (document: two text lines; memory: the highlight arc). The 16 master drops it (one line, no highlight). The silhouette alone must identify the concept at 16. | proposed |
| **Variants** | **Regular** (outline) and **Filled** (same silhouette, solid, with real holes, not white cutouts). Filled means the *state* of the same concept (on, selected, done, pinned). It never means a different concept. 41 Filled uses exist in the app today. | observed (use) / proposed (rule) |
| **Direction** | Mirror in right-to-left: chevrons, back/forward arrows, send. Do not mirror: search, clock/history, retry and undo arrows (clockwise stays clockwise), check, the drop, brand marks. Diagonals (send, pencil) slant up-right; a cancellation slash runs the opposite way. | proposed |
| **Delivery** | SVG sources `svg/<name>-<20|16>-<regular|filled>.svg`, a manifest `icons.json` checked with `icon_tool.py check`, React components generated into `@primnox/icons` (1em box, `currentColor`, `aria-hidden` by default). Each component keeps its old Fluent name as an alias so migration is a one-line import change. | proposed |

## Meaning — concepts that must stay distinct

The Registry is the 30 most-used concepts first (retry, check, dismiss, delete, copy, open, download,
add, folder, document, globe, memory, edit, more, chevrons, code, chat, search, console, settings,
branch, shield, eye / eye-off, rename, panel toggles, pin, history, stop, send, attach).

Confusable pairs checked against the code, and how the family keeps them apart:

| Concepts | Observed today | Rule |
| --- | --- | --- |
| **Memory** vs **Thinking** | **Clash.** Both used the brain-circuit glyph: memory in `MemoryView`, `ContextPanel`, `GlobalSearch`, `ProjectMenu`, `ComposerActions`, the palette and the rail; thinking in `ThinkingBlock` and `FluentProcessBlocks`. | Memory = the **drop** (what Primnox keeps; brain-circuit stands in until it is drawn). Thinking = a **bulb**. Plan = a **checklist**. **Fixed in code 2026-12-12**: thinking is now a bulb, and the Plan note (which already used the bulb) moved to the checklist. |
| **Asked of Primnox** vs **Memory**, and somebody else's logo | "Ask Primnox", "Build it", the coding agent, Explain and four more all had a four-pointed star: Gemini's logo ("idk why gemini logo is everywhere", the owner, 2026-12-31). | What is asked of Primnox has **Primnox's own mark**; the drop stays Memory's. Anything else gets the icon of what it does (Explain a bulb, Polish a brush, Save as artifact a bookmark). No four-pointed star and no wand with one: both are out of the family. |
| **New chat** | A bubble with a small plus in it, too full to read at 20 px, while "New chat in this project" had a plain plus on one screen and the bubble on another. | A plain **plus**, everywhere, and for a new Code session. |
| **Retry / ask again** vs **Undo / restore** | Already separate: clockwise for retry and refresh (`ArrowClockwise`), counter-clockwise for restore (`ArtifactPanel`). | Keep. Clockwise = do it again; counter-clockwise = go back. Never swapped. |
| **Copy** vs **Duplicate** | Already separate: Duplicate is `CopyAdd` (copy plus a small plus). | Keep. Copy = two overlapped rounded rectangles; Duplicate adds the plus to the front one. |
| **Chat** vs **Quote** | Already separate: Quote is `TextQuote`, not a bubble. | Keep. Quote uses quote marks, never the bubble. |
| **Dismiss** vs **Delete** vs **Stop** | X, bin, and a stop square (`Stop20Filled`, `RecordStop16`). | Keep. X closes or removes from view and is reversible; bin destroys; stop is a rounded square and only ever means "stop the running thing". |
| **Download** vs **Export** | Same arrow-to-tray (8 uses). | Same glyph; the label tells them apart. |

## Calibration specimen

Six glyphs chosen to demand different things: **search** (round), **document** (rectangular, with a fold
and detail), **send** (asymmetric diagonal), **copy** (two overlapping shapes, the densest), **chat**
(round with a tail), and **memory** (the product concept: a drop). One variable changed at a time
(`make_specimen.py`):

| Candidate | What changed | Result at 20 px beside 14 px text (dark and light) |
| --- | --- | --- |
| `base` | stroke 1.5, round caps and joins, radius 2 | Matches the text's weight on both themes. Reads calm and consistent. **Chosen.** |
| `w125` | stroke 1.25 | Fine on dark, spindly on light; fine detail (fold, highlight) goes faint. |
| `w175` | stroke 1.75 | Heavy on dark (light strokes on dark read heavier); document and copy close up. |
| `sharp` | butt caps, miter joins, radius 0.5 | Technical and tense. Works against the fluid character; at 64 px every corner turns into a point. |
| `r1` | radius 1 | Crisp; slightly tight and Fluent-like. Acceptable. |
| `r4` | radius 4 | Document and copy lose their identity and drift into blobs at 20 px. Too soft. |
| `m16` vs `base` scaled to 16 | own 16 master vs the 20 master shrunk | Shrunk, the stroke becomes 1.2 px and the fold, text lines and highlight blur on both themes. The own master (1.5 px, detail removed) holds. **Two masters needed.** |

`icon_tool.py audit` (use size 20): no errors. The only advisories are `stroke-weight-outlier` on the
deliberate `w125`, `w175` and (when judged at 20) `m16` candidates. Re-run for `m16` at its real use
size 16: effective stroke 1.5 px, no findings.

## Open decisions (needs the owner)

1. Stroke on dark: 1.5 everywhere (proposed), or 1.4 on dark only via a CSS variable. The 1.25 render
   suggests dark tolerates a little less, but one drawing and one number is simpler. Not tested at 1.4.
2. Whether Filled is needed for every concept or only the stateful ones (pin, check, like, record).
3. The drop as a recurring motif beyond memory (a drop-shaped terminal on a few strokes) — only the
   memory glyph uses it so far.
4. Naming: keep Fluent aliases forever, or deprecate them once a concept is drawn.

## Gaps

- **Visual pass: partial.** Renderer: Chromium (Playwright), system UI font (not Primnox's own faces),
  dark `#0B0B0D` and light `#fff`. 20 px rows: both themes at 1x and 2x. 16 px rows: both themes at 1x and
  2x. A 64 px enlargement of `base` and `sharp`. Not done: other device pixel ratios, the glyphs inside
  the real app, and a side-by-side against the Fluent originals (no SVG source for them was available).
- No recognition testing with people; no motion check (icons animate through the host's fluid classes,
  not through their own drawing).
- Only six glyphs drawn. The rules are tested on those six; apply the character test to a seventh
  outside this set (for example **settings** or **branch**) before treating the rules as final.

## Fluid redraw (proposal, supersedes the geometric base as the lead candidate)

`specimen/make_specimen.py` now emits `*-fluid-20.svg`: same 20 grid, 1.5px round stroke, but corners are soft curves (radius about 3.5), send is a leaf-shaped plane, chat is a blob bubble with a drip tail, search has a curved handle, document has a wavy text line. Audit: no findings. The fluid 16 master is drawn too (`*-fluid16-16.svg`, audit clean; second text line and the drop curl dropped). Nothing here is accepted by the owner.

## Shipped in the app

`packages/ui/src/icons/index.tsx` (generated by `specimen/make_icons_tsx.py` from `specimen/make_specimen.py`) now holds the whole family: about 150 outline glyphs with a 20 master and a 16 master, plus masked Filled variants for the active states (check, dismiss, error, shield, memory, pin, stop, send, chat, book, thumbs, record). Every Fluent icon in `frontend/src` and `packages/ui/src` has been replaced; `bundleIcon` from Fluent is still used for the rail's regular/filled swap. Fixed-size aliases (`PnxName12/16/20/24`) replace Fluent's `Name16Regular`-style imports; the 12px alias reuses the 16 master, so its stroke is thinner than 1.5px.

Known weak spots: no Filled drawing for code (the rail uses the same glyph at 2.25px stroke); hand, wrench, bug, music and paintbrush are first drafts and have not had a squint test; right-to-left mirroring of chevrons and arrows is not wired; no side-by-side with the Fluent originals and no recognition test.

## Redrawn 2026-12-16

The owner called the icons out. At a corner radius of 3.5 the two sheets of **copy** were two circles and
**document** was a phone, so papers and cards are back to 2 to 2.5. Also redrawn: pin and pin-off (an upright
pin, not a thin diagonal), lock-open (it was the same drawing as lock), eye-off (the slash has room), wand,
cursor, speaker, image and check. Each svg carries `data-pnx="<Name>"`, and `frontend/src/styles/motion.css`
("Icons that do what they say") gives it one small move when its button is pointed at.
