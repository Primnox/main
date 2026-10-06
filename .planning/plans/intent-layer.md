# Plan: an intent layer — the model says *what*, Primnox does *how*

**Created**: 2026-09-25
**Status**: draft, waiting for approval (Gate 2)
**Goal**: "Draw a perfect sun in the Paint app" works through the app on a local 9B model, and the same split applies to every desktop task.

## Why

On 2026-09-25 the sun prompt failed through the app on gemma4 26B.

| Of its 16 steps | What the model did | Needed a model? |
|---|---|---|
| 2 | Decided on Paint and on "a circle and rays" | Yes: this is understanding the request |
| ~10 | Re-read Paint's toolbar looking for Oval and Line | No: those names are fixed |
| 1 | Mistyped a window handle | No: copying numbers is not a model's job |
| 2 | Guessed pixel coordinates (a flat circle, four short rays) | No: geometry |
| 1 | Claimed to have asked for permission it never asked for | No: status should come from the app |

About 2 of the 16 steps needed a model; the other 14 were mechanical. A 9B is weaker at exactly the mechanical parts: copying, arithmetic, and remembering where things are. So the layer moves those out of the model.

The same pattern showed up in every task tested today:

| Task | Model needed for | Moved into Primnox (or to be) |
|---|---|---|
| Rename, move or organise files | Which files, where to | `change_files`: paths checked, the plan validated, one card (built) |
| Type and save in Notepad | The text, the file name | Finding the field, the Save dialog (done by read + find) |
| Draw in Paint | What to draw, colours, layout | Canvas, tools, colours, geometry, strokes, checking (**this plan**) |
| Switch a Windows setting | Which setting, which value | Finding the toggle (not run: a system setting) |

## Step 0: measure first (before building)

Classify every tool call in today's recorded app runs (the test instance's `events` table) as either:
- **decision**: carries something only the request could tell us;
- **mechanical**: reading, finding, copying, coordinates, retrying.

Output: a table per task, which is the evidence for what to move next. About 30 minutes, read-only.

**Result (done, 2026-09-25):** 11 app runs, **87 tool calls**. Of those:
- **22 (25%)** carried a decision;
- **14** were exact repeats;
- **6** were errors.

`read_window` was most of the rest: 11 calls in one Notepad run, 9 in the sun run. Script: `scratchpad/classify_calls.py`.

## Step 1: `draw` — shapes in canvas terms

The model writes:

```json
{"shapes": [
  {"shape": "circle", "center": [0.5, 0.5], "radius": 0.15, "color": "yellow", "fill": true},
  {"shape": "rays", "center": [0.5, 0.5], "from": 0.2, "to": 0.3, "count": 12, "color": "orange"}
]}
```

**Positions are fractions of the canvas (0 to 1).** No pixels, no handles, no trigonometry.

**Shapes:**
- `circle`, `ellipse`, `rectangle`, `line`;
- `rays` (evenly spaced lines around a centre);
- `polygon` (regular, N sides);
- `star` (N points).

**Primnox does:**
1. **Find the canvas**: from Paint's accessibility tree, with a pixel check (the white region) as fallback.
2. **Adapt to the app**: a small table maps shape to Paint tool button ("Oval", "Line", "Rectangle", "Polygon") and colour name to palette swatch. Names are confirmed against the live tree, and a missing name is said plainly. Paint only at first; other apps are refused with a clear sentence.
3. **Geometry**: fractions to pixels, rays at 360/N degrees, a circle as a bounding box with Shift.
4. **Strokes**: through the tested drag primitive, foreground, all behind **one** approval card listing what will be drawn in words ("a filled yellow circle, 12 orange rays").
5. **Check**: capture after drawing, confirm the expected colours appear where they should, and report "drew 1 circle and 12 rays" with the picture attached to the chat. The model's answer then rests on a checked result, not its own claim.

## Step 2: make the 9B's path short

| Call | Model supplies |
|---|---|
| `launch_app` "Paint" | an app name |
| `control_window` "Paint" | an app name (titles already work, no handle copying) |
| `draw` with shapes | the intent |

- One prompt line in the desktop section: "To draw, use `draw` with shapes; never calculate coordinates."
- The window grant counts 5 minutes from the **last action**, not from approval. **Needs your decision**: it is a safety trade-off.

## Step 3: tests

- **Unit**: geometry (ray angles, fraction to pixel, circle box), shape validation, and the card wording.
- **Real Paint**: a sun spec is drawn, then the capture is checked for a yellow disc at the centre and orange pixels at each of the 12 ray angles. Paint is closed without saving.
- **Through the app**:
  - "Draw a perfect sun in the Paint app" on **huihui qwen3.5 9B**, 3 runs;
  - the same on gemma4 26B for comparison;
  - one run on the 0.8B, to see where the floor is.

## Success criteria

- 9B: 3 of 3 app runs draw a sun (disc plus at least 8 evenly spaced rays), each in at most 4 tool calls and 2 approvals after the window grant, verified by capture.
- No coordinates in any model-written call.
- The final reply matches what the check found.

## Out of scope for now

- Freehand drawing and apps other than Paint.
- Changing Windows settings. I cannot run that test here; the same pattern applies later.

## Order and size

| Step | Size |
|---|---|
| 0 Measure | ~30 min |
| 1 `draw` + Paint adapter + check | ~3 h |
| 2 Short path + prompt line (+ grant, if you approve) | ~45 min |
| 3 Tests + app runs | ~1.5 h (the app runs are slow on local models) |

Also pending from earlier today, uncommitted on `fix/cua-defects`: `list_folder` / `change_files` and `drag_at`. `drag_at` becomes the stroke primitive under `draw`.
