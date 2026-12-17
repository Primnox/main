---
name: ui-feel
description: motion, presses, drags and timing, so a screen feels good to use
title: Smooth motion
example: Make this menu feel smooth when it opens
triggers: micro-interaction, micro interaction, microinteraction, hover effect, button animation, animate the button, animate the menu, page transition, css animation, css transition, smooth animations, feel smooth, feel smoother, feels smooth, feels sluggish, feels laggy, feels clunky, swipe to dismiss, swipe to delete, drag to reorder, drag and drop, bottom sheet, toast message, hold to delete, spring animation, easing
---

# Making a screen feel good

Looks are the ui-design skill. This is what happens when someone touches it. The numbers are Emil Kowalski's
(github.com/emilkowalski/skills, MIT), fitted to pages with no libraries.

## First: should it move at all?

| How often it is seen | What to do |
|---|---|
| 100 times a day, or started from the keyboard | No animation |
| Tens of times (hover, moving through a list) | Barely there, or none |
| Now and then (menu, dialog, toast) | The table below |
| Once (first run, success) | Room for one moment of delight |

Name what the motion is for: it answers a press, shows where something came from, shows a change of state, or stops
things jumping. "It looks cool" is not on the list. Numbers and text people are reading don't move.

## Curves and times

```css
:root {
  --ease-out: cubic-bezier(.23, 1, .32, 1);      /* coming in, going out */
  --ease-in-out: cubic-bezier(.77, 0, .175, 1);  /* moving across the screen */
  --ease-sheet: cubic-bezier(.32, .72, 0, 1);    /* sheets and drawers */
}
```

| What | Time |
|---|---|
| Press | 100 to 160ms |
| Tooltip, small popover | 125 to 200ms |
| Menu, select | 150 to 250ms |
| Dialog, sheet | 200 to 500ms |

Leaving is quicker than arriving. Plain `ease` for colour. `linear` only for progress and holds. Never `ease-in`: it
waits at the very moment the person is looking.

## The details that get noticed

- **Every button answers the press**: `transition: transform 160ms var(--ease-out)` and `:active { transform: scale(.97) }`.
- **Nothing grows from nothing**: start at `scale(.95)` and `opacity: 0`, never `scale(0)`.
- **A menu grows out of the button that opened it**: set `transform-origin` to that corner. A dialog grows from its centre.
- **It leaves the way it came**: a toast that rose from the bottom goes back down.
- **Once one tooltip is open, the next opens at once**, with no delay and no animation.
- **Name what changes**, `transform` and `opacity`. Never `transition: all`, and not `width`, `height`, `top` or `margin`.
- **Transitions, not keyframes**, for anything that can be set off twice in a second: a transition turns round from where
  it is, a keyframe starts again. `@starting-style` gives a new element its way in.
- **A group arrives in steps** of 30 to 80ms, once, and can be clicked while it does.
- **A swap that looks like two things overlapping**: `filter: blur(2px)` on both for the length of it.

## Dragging

- While the finger is down the thing is the finger: write `element.style.transform` straight away, with
  `transition: none`. No easing, no CSS variable on a parent.
- `setPointerCapture` when it starts, ignore a second finger, and set `touch-action` for the other axis.
- Past the edge it follows at about a fifth of the distance instead of stopping dead.
- On release a quick flick counts as much as a long drag: go if it passed 40% of the way **or** moved faster than
  about 0.11px a millisecond. Otherwise back home in 200ms.
- Hold to delete: the fill is `linear` over 2 seconds, and snaps back in 200ms when let go.

## Always

- `@media (prefers-reduced-motion: reduce)`: keep the fades, drop the movement.
- Hover movement only inside `@media (hover: hover) and (pointer: fine)`. A tap sets hover off and leaves it on.
- Then try to break it: click twice quickly, close it while it opens, drag it back halfway.
