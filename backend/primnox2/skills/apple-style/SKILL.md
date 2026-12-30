---
name: apple-style
description: pages and apps in the style of iPhone, iPad and Mac apps
title: Apple look
example: Make a page for my coffee stall in Apple style
triggers: apple style, apple-style, apple design, apple look, apple-like, looks like apple, look like apple, look like an apple, like an iphone app, like an ios app, like a mac app, ios style, ios-style, ios look, ios design, iphone style, iphone look, macos style, macos look, mac style, liquid glass, human interface guidelines
with: ui-design, ui-feel
pairs: standout-looks
---

# In Apple's style

The person asked for this look, so where it differs from the ui-design skill, this wins: skip its table of directions,
and glass is allowed where said below. Its rules on real words, working controls and the four states still hold.
Values and checks adapted from github.com/dickwu/apple-design-skill (MIT). They are that project's, not Apple's.

## What makes it Apple's, and not just rounded

1. **The content is the design.** Bars and buttons are quiet and stay out of its way.
2. **Two layers.** Content sits on plain backgrounds. Only what floats over it (a tab bar, a toolbar) may be glass.
   Never a card, never behind text people read.
3. **Known parts in known places.** Narrow: a tab bar at the bottom, the title large at the top, actions top right.
   From 900px the tab bar becomes a sidebar on the left, with the list and what is open side by side: not a phone-wide
   strip in the middle. Its items stack at the top, 44px tall each: undo the tab bar's equal stretching. Settings are
   grouped lists.
4. **The page is the app.** Never draw a phone around it, a clock, a battery or a home bar.
5. **One colour means "you can press this".** One or two filled buttons in a view; the rest are tinted or plain.

## Values

```css
:root {
  color-scheme: light dark;
  --bg: light-dark(#f2f2f7, #000);            --cell: light-dark(#fff, #1c1c1e);
  --label: light-dark(#000, #fff);            --label-2: light-dark(rgba(60,60,67,.73), rgba(235,235,245,.6));
  --line: light-dark(rgba(60,60,67,.29), rgba(84,84,88,.6));
  --fill: light-dark(rgba(120,120,128,.12), rgba(120,120,128,.24));
  --accent: light-dark(#0071ec, #0974df);     /* behind white text */
  --accent-text: light-dark(#0062ce, #3f9eff);/* blue words */
  --danger: light-dark(#c9170d, #ff6961);     /* red words */
  --glass: light-dark(rgba(255,255,255,.55), rgba(30,30,32,.55));
  --font: -apple-system, "SF Pro Text", "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif;
}
.glass { background: var(--glass); backdrop-filter: blur(24px) saturate(180%); border: .5px solid var(--line); }
```

- **Type**: large title 34/41 bold, title 22/28 bold, headline 17/22 semibold, body 17/22, secondary 15/20, footnote 13/18,
  tab label 11/13. Sizes in `rem`. Titles `letter-spacing: -.02em`. No thin weights.
- **Space**: 4, 8, 12, 16, 20, 24, 32, with 16 to 20 at the sides. **Corners**: 10 for controls, 14 for cells, 22 for sheets.
  A corner inside another is the outer one less the gap between them.
- **Touch**: 44 by 44px or more. On a Mac-like page 28 is enough.

## The parts

- **Grouped list**: cells on `--cell` in one rounded block, rows 44px or more, a hairline that starts where the text starts,
  the value in `--label-2` on the right, a chevron only when the row opens something.
- **Segmented control** for two to five equal choices; the selected piece slides. **Switch** for on and off, at once, no Save.
- **Sheet** for one short task: rises from the bottom over 500ms on `--ease-sheet`, a grabber, Cancel and Done.
- **Alert** only when something can't be undone. The button says the act ("Delete Recipe"), beside Cancel.
- Buttons and titles in Title Case; everything else in sentence case.

## Check before handing it over

- [ ] Light and dark both, following the system. No switch of its own.
- [ ] Every text 4.5:1 on what it really sits on, glass included.
- [ ] Colour is never the only sign: there is a word or an icon too.
- [ ] Text at 200% still fits, and nothing needs sideways scrolling at 360px.
- [ ] `prefers-reduced-transparency` gives solid bars.
- [ ] No Apple logo, product pictures, SF font files or Apple names. Icons are your own SVG, as heavy as the text beside them.
- [ ] Something here belongs to this subject and no other. A copy of the Settings app is not a design.
