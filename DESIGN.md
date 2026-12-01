# Design — Primnox

<!-- impeccable:design-schema 1 -->

The interface as it ships (`frontend/`), and the rules it keeps. Earlier looks,
the red-on-black "CRT terminal" theme, the Electron-era "Dynamic Island"
overlay, and the website's Syne/DM Sans styling, are gone from the product and
from the repository. Anything still describing them is out of date.

## Foundation

Built on **Fluent UI v9** (`@fluentui/react-components`). One place sets the
theme: `packages/ui/src/components/PrimnoxFluentProvider.tsx`, with the brand
ramp and token overrides in `packages/ui/src/lib/fluent-theme.ts`. Everything
else uses Fluent's tokens (`tokens.colorNeutralBackground1`, …) through
`makeStyles`, so light and dark both follow and nothing hard-codes a colour.

- **Appearance:** System, Light or Dark (Settings › Appearance), remembered
  per device. Dark is the default.
- **Brand:** a muted indigo ramp, `#5B5F8F` at 80 and `#8087CE` at 110.
  The brand is for the current selection, primary actions and focus, not
  for decoration.
- **Dark planes**, deepest to highest: app canvas `#0B0B0D`, rail and side
  panels `#121216`, cards and the composer `#17171C`, raised or hovered
  `#1D1D23`. Never pure black.
- **Type:** Fluent's type ramp and the system UI face. Monospace only for
  code, paths, commands and values that are data.

## Layout

- **Rail** (left): New chat, Search, Code, Library; the chat list below,
  grouped by project and by date; the account at the foot. It floats inside
  the window as its own plane and collapses.
- **Chat**: one reading column (680px). The user's words in a bubble on the
  right; the reply as plain text across the column, with what the turn did
  (tools, files, privacy) above the answer, and Copy, versions (`1 / 3`),
  Regenerate and the time in one quiet row under it. The composer sits at the
  foot, with `/` commands.
- **Library**: tabs for Files, Notes, Projects, Calendar and Lessons.
- **Settings**: one page, tabs down the side (Account, General,
  Personalization, Appearance, Models, Tuning, Integrations, Tools, Privacy &
  Security, Advanced, Benchmark, Help, About).
- **Code**: its own screen, with terminal, files, git and a browser pane.

## Surfaces and motion

From `frontend/src/styles/fluid-surfaces.css` and `motion.css`, the only two
stylesheets besides a reset:

- **Glass planes:** a faint top-lit gradient and a hairline edge, so stacked
  dark layers read as depth rather than flat grey.
- **Liquid selection:** the rail's selection is one moving shape; main actions
  are glossy drops; a reply's steps hang on a thin thread.
- **Aurora:** two blurred pools of the brand colour drift slowly across the
  top of the main area (18 s and 22 s loops).
- **The Primnox drop** on Home: a soft blob that slowly changes shape and
  breathes, with two small drops orbiting and merging into it.

## Motion

Things arrive on a spring rather than appearing; large things only settle,
never overshoot, because overshoot on something big reads as the layout
jumping. Curves are tokens in `frontend/src/styles/motion.css`:
`--pnx-ease-out` (settle), `--pnx-ease-spring` and `--pnx-ease-pop`
(overshoot), `--pnx-ease-bubble`, `--pnx-ease-inout`.

| Where | What it does | Class |
|---|---|---|
| Opening a screen | Blurs up into place, 380 ms, no overshoot | `.pnx-page` |
| Lists and cards | Rise one after another, 30 ms apart, capped at the twelfth row so long lists aren't still arriving a second later | `.pnx-stagger` |
| Your message | Springs out of the composer's corner (scale 0.85 → 1) | `.pnx-bubble-in` |
| The reply | Settles in under it, 120 ms after | `.pnx-reply-in` |
| A task's steps | Rise as each arrives, no stagger (a delay would read as lag) | `.pnx-flow` |
| Badges, chips, a dot | Pop from nothing | `.pnx-pop` |
| Any button | Squishes to 95% under the pointer and springs back | all Fluent buttons |
| A screen's main action | Jelly wobble on hover: squash, overshoot, settle | `.pnx-jelly` |
| Rail | The chosen screen's icon gives a small spring and tilt; rows fade their hover | Fluent NavItem |
| Rail selection | One liquid blob that stretches over the old and new item, then settles on the new one | `LiquidSelection` |
| Fields | Focus grows in as a glow instead of a border switching on | inputs, text areas |
| Composer and Send | The box spreads a ring on focus; Send swells into a drop when there is text | `.pnx-composer`, `.pnx-send` |

**Loaders.** Each kind of waiting has its own, so the screen says what is
being waited on (`packages/ui/src/components/FluidLoaders.tsx`):

- queued: a calm lava lamp;
- gathering context: drops land on a core that squashes;
- thinking: a drop falls and rings spread;
- writing: a soft caret at the end of the text;
- running a tool: a comet orbiting the tool's icon;
- waiting for you: a drop hopping on the question card;
- drawing a lesson: a pen outlines a diagram, then it fills;
- reading code: five moods, chosen from what Code is really doing (hunting a
  failure, checking its own work, hopping between files, taking in a lot,
  focused on one file);
- opening a screen: placeholder rows pouring out of drops;
- app start: rings rise, the mark springs up, the name follows;
- background work: chips that look different per job, so two at once can be
  told apart;
- updates: a drop falling into a tray, and a wave-filled progress bar.

Busy buttons say what they wait for: goo dots for the network or a model, a
drop ring for quick local work, a liquid fill for a transfer, a current along
the edge for long work, a jelly for a retry. Loaders are decorative
(`aria-hidden`); the words beside them are what a screen reader hears.

**Reduced motion** (`prefers-reduced-motion: reduce`) stops every animation
above, the aurora and the drop included, and buttons no longer squish.

## Rules

1. **Say what happened.** Status, errors and permission prompts name what
   actually ran, failed or will run. No generic "Something went wrong".
2. **Never silent about the user's data.** What Primnox did on its own (filed
   a chat, saved a password, scrubbed a value) is said where it happened, in
   one line, with the way to undo it.
3. **Every state is designed:** loading, empty, error and long content, not
   only the happy path.
4. **One primary action per view.** The rest are secondary or subtle.
5. **Accessible to WCAG 2.1 AA:** contrast, visible focus, keyboard access to
   every control, and an accessible name on every icon button.
6. **Works narrow:** below a laptop's width the side panels float over the
   column instead of squeezing it.
