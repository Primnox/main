/* A believable deck, placed the way the layout engine will place it.
 *
 * The first version of this file was a navy page with a title and three
 * identical boxes on every slide, and it looked like it: basic. No photos is
 * a v1 constraint, so everything a deck needs to feel designed has to come
 * from what the engine can draw — and that turns out to be a lot:
 *
 *   - a kicker above every title ("02 · TIMING"): the deck has chapters
 *   - scale contrast: a 120pt figure next to 13pt labels, not 34pt everything
 *   - asymmetry: a title column beside the content, not centred stacks
 *   - one visual per slide that carries the point: a real bar comparison,
 *     a proportional funding bar, a timeline with nodes
 *   - rhythm: a full-bleed statement opener, a full-colour closing slide
 *   - furniture: a footer rule, the deck's name, page numbers
 *
 * Real copy, not lorem: a fictional district, numbers illustrative.
 */
import type { DeckTheme, Finding, SceneBox, SceneSlide } from './scene';

export const TOPIC = 'Solar panels for Riverside schools';
const SHORT = 'Solar for Riverside schools';

export const OUTLINE = [
  { title: 'Solar on every school roof by 2028', layout: 'hero' },
  { title: 'What the Oak Hill pilot showed', layout: 'evidence' },
  { title: 'Why the board should decide now', layout: 'reasons' },
  { title: 'Rollout in three phases', layout: 'timeline' },
  { title: 'Who pays for what', layout: 'split-bar' },
  { title: "Tonight's ask", layout: 'closing' },
];

export function buildDeck(T: DeckTheme) {
  const kicker = (id: string, text: string, x = 64, y = 52): SceneBox => ({
    id, kind: 'text', x, y, w: 400, h: 18, text, size: 12, weight: 600,
    color: T.accent, font: 'body', tracking: 0.14, upper: true,
  });
  const title = (id: string, text: string, w = 832, h = 52, y = 76, size = 32): SceneBox => ({
    id, kind: 'title', x: 64, y, w, h, text, size, weight: 600, color: T.text,
    font: 'display', lineHeight: 1.08,
  });
  const footer = (i: number): SceneBox[] => [
    { id: `f${i}-rule`, kind: 'shape', x: 64, y: 494, w: 832, h: 1, size: 0, color: T.text, fill: T.line, font: 'body', chrome: true },
    { id: `f${i}-name`, kind: 'text', x: 64, y: 504, w: 400, h: 16, text: SHORT, size: 11, color: T.muted, font: 'body', chrome: true },
    { id: `f${i}-page`, kind: 'text', x: 796, y: 504, w: 100, h: 16, text: `${String(i + 1).padStart(2, '0')} / 06`, size: 11, color: T.muted, font: 'body', align: 'right', chrome: true },
  ];
  const stat = (id: string, x: number, fig: string, label: string): SceneBox[] => [
    { id: `${id}-v`, kind: 'metric', x, y: 402, w: 220, h: 40, text: fig, size: 32, weight: 600, color: T.text, font: 'display' },
    { id: `${id}-l`, kind: 'text', x, y: 446, w: 220, h: 36, text: label, size: 13, color: T.muted, font: 'body' },
  ];

  const reasons = [
    'The state rebate covers 30% of installation, until June 2027.',
    'Nine of our fourteen roofs are due for replacement anyway.',
    'Every array doubles as live data for grade 6–12 science.',
  ];
  const reasonRows = (last: string): SceneBox[] =>
    [...reasons, last].flatMap((text, i) => {
      const y = 66 + i * 102;
      return [
        { id: `s2-n${i}`, kind: 'metric', x: 420, y: y + 4, w: 40, h: 22, text: String(i + 1).padStart(2, '0'), size: 14, weight: 600, color: T.accent, font: 'body' } as SceneBox,
        { id: `s2-r${i}`, kind: 'text', x: 470, y, w: 426, h: 56, text, size: 19, color: T.text, font: 'body', lineHeight: 1.3 } as SceneBox,
        ...(i < 3 ? [{ id: `s2-sep${i}`, kind: 'shape', x: 420, y: y + 84, w: 476, h: 1, size: 0, color: T.text, fill: T.line, font: 'body' } as SceneBox] : []),
      ];
    });

  const slides: SceneSlide[] = [
    {
      index: 0, layout: 'hero', title: OUTLINE[0].title, bg: T.bg,
      boxes: [
        // The sun: one big shape, part off the canvas, carries the whole slide.
        { id: 's0-sun', kind: 'shape', shape: 'ellipse', x: 648, y: -150, w: 520, h: 520, size: 0, color: T.text, fill: T.primary, font: 'body' },
        { id: 's0-ring', kind: 'shape', shape: 'ellipse', x: 596, y: -202, w: 624, h: 624, size: 0, color: T.text, stroke: T.primary, strokeWidth: 1.5, opacity: 0.45, font: 'body' },
        kicker('s0-kicker', 'Proposal · March board meeting', 64, 176),
        { id: 's0-title', kind: 'title', x: 64, y: 202, w: 540, h: 190, text: 'Solar on every school roof by 2028', size: 60, weight: 600, color: T.text, font: 'display', lineHeight: 1.02 },
        { id: 's0-sub', kind: 'text', x: 64, y: 418, w: 520, h: 26, text: 'Riverside Unified · Facilities Committee', size: 18, color: T.muted, font: 'body' },
      ],
    },
    {
      index: 1, layout: 'evidence', title: OUTLINE[1].title, bg: T.bg,
      boxes: [
        kicker('s1-kicker', '01 · The pilot'),
        title('s1-title', OUTLINE[1].title),
        { id: 's1-big', kind: 'metric', x: 60, y: 146, w: 380, h: 132, text: '31%', size: 124, weight: 600, color: T.primary, font: 'display', lineHeight: 1 },
        { id: 's1-big-l', kind: 'text', x: 64, y: 286, w: 330, h: 50, text: 'lower electricity bill than the district average, over twelve months', size: 16, color: T.muted, font: 'body', lineHeight: 1.35 },
        { id: 's1-chart-l', kind: 'text', x: 500, y: 158, w: 396, h: 18, text: 'Monthly bill per school', size: 12, weight: 600, color: T.muted, font: 'body', tracking: 0.08, upper: true },
        { id: 's1-bar1-l', kind: 'text', x: 500, y: 190, w: 300, h: 18, text: 'District average', size: 14, color: T.text, font: 'body' },
        { id: 's1-bar1', kind: 'shape', x: 500, y: 212, w: 396, h: 30, radius: 4, size: 0, color: T.text, fill: T.surface, font: 'body' },
        { id: 's1-bar1-v', kind: 'metric', x: 804, y: 217, w: 84, h: 20, text: '$12,400', size: 14, weight: 600, color: T.text, font: 'body', align: 'right' },
        { id: 's1-bar2-l', kind: 'text', x: 500, y: 260, w: 300, h: 18, text: 'Oak Hill, with panels', size: 14, color: T.text, font: 'body' },
        { id: 's1-bar2', kind: 'shape', x: 500, y: 282, w: 273, h: 30, radius: 4, size: 0, color: T.text, fill: T.primary, font: 'body' },
        { id: 's1-bar2-v', kind: 'metric', x: 681, y: 287, w: 84, h: 20, text: '$8,560', size: 14, weight: 600, color: T.onPrimary, font: 'body', align: 'right' },
        { id: 's1-rule', kind: 'shape', x: 64, y: 380, w: 832, h: 1, size: 0, color: T.text, fill: T.line, font: 'body' },
        ...stat('s1-a', 64, '$48k', 'saved in the first full year'),
        ...stat('s1-b', 340, '6.2 yrs', 'until the panels have paid for themselves'),
        ...stat('s1-c', 616, '25 yrs', 'manufacturer’s warranty on the panels'),
        ...footer(1),
      ],
    },
    {
      index: 2, layout: 'reasons', title: OUTLINE[2].title, bg: T.bg,
      boxes: [
        kicker('s2-kicker', '02 · Timing'),
        { id: 's2-title', kind: 'title', x: 64, y: 76, w: 300, h: 170, text: OUTLINE[2].title, size: 38, weight: 600, color: T.text, font: 'display', lineHeight: 1.06 },
        { id: 's2-accent', kind: 'shape', x: 64, y: 262, w: 48, h: 4, size: 0, color: T.text, fill: T.accent, font: 'body' },
        ...reasonRows('Bond financing through the 2019 facilities measure can cover the district’s remaining share without touching the operating budget, which the finance committee reviewed in February.'),
        ...footer(2),
      ],
    },
    {
      index: 3, layout: 'timeline', title: OUTLINE[3].title, bg: T.bg,
      boxes: [
        kicker('s3-kicker', '03 · Rollout'),
        title('s3-title', OUTLINE[3].title),
        { id: 's3-line', kind: 'shape', x: 64, y: 262, w: 832, h: 2, size: 0, color: T.text, fill: T.line, font: 'body' },
        ...([
          ['2026', '3 schools', 'Oak Hill, Lincoln and Park: the three roofs already scheduled', 1],
          ['2027', '6 schools', 'Six more, timed to land before the rebate deadline', 0.6],
          ['2028', '5 schools + storage', 'The last five, plus batteries at both high schools', 0],
        ] as const).flatMap(([year, count, text, fill], i) => {
          const x = 64 + i * 296;
          return [
            { id: `s3-y${i}`, kind: 'metric', x, y: 176, w: 200, h: 56, text: year, size: 48, weight: 600, color: T.text, font: 'display', lineHeight: 1 } as SceneBox,
            { id: `s3-node${i}`, kind: 'shape', shape: 'ellipse', x: x + 2, y: 251, w: 24, h: 24, size: 0, color: T.text,
              fill: fill ? T.primary : T.bg, stroke: T.primary, strokeWidth: 2, opacity: fill || 1, font: 'body' } as SceneBox,
            { id: `s3-c${i}`, kind: 'text', x, y: 300, w: 240, h: 18, text: count, size: 12, weight: 600, color: T.accent, font: 'body', tracking: 0.12, upper: true } as SceneBox,
            { id: `s3-t${i}`, kind: 'text', x, y: 326, w: 250, h: 80, text, size: 17, color: T.text, font: 'body', lineHeight: 1.35 } as SceneBox,
          ];
        }),
        ...footer(3),
      ],
    },
    {
      index: 4, layout: 'split-bar', title: OUTLINE[4].title, bg: T.bg,
      boxes: [
        kicker('s4-kicker', '04 · Funding'),
        title('s4-title', OUTLINE[4].title),
        { id: 's4-seg1', kind: 'shape', x: 64, y: 164, w: 250, h: 56, size: 0, color: T.text, fill: T.accent, font: 'body' },
        { id: 's4-seg1-l', kind: 'text', x: 80, y: 180, w: 220, h: 24, text: '30% state rebate', size: 16, weight: 600, color: T.onPrimary, font: 'body' },
        { id: 's4-seg2', kind: 'shape', x: 316, y: 164, w: 580, h: 56, size: 0, color: T.text, fill: T.primary, font: 'body' },
        { id: 's4-seg2-l', kind: 'text', x: 332, y: 180, w: 540, h: 24, text: '70% from the 2019 facilities bond', size: 16, weight: 600, color: T.onPrimary, font: 'body' },
        { id: 's4-h1', kind: 'text', x: 64, y: 258, w: 380, h: 22, text: 'Outside the operating budget', size: 13, weight: 600, color: T.muted, font: 'body', tracking: 0.08, upper: true },
        { id: 's4-b1', kind: 'bullets', x: 64, y: 290, w: 380, h: 150, size: 17, color: T.text, font: 'body', marker: T.accent, lines: ['All installation, across three phases', 'Battery storage in phase 3', 'Structural surveys for each roof'] },
        { id: 's4-h2', kind: 'text', x: 516, y: 258, w: 380, h: 22, text: 'From the operating budget', size: 13, weight: 600, color: T.muted, font: 'body', tracking: 0.08, upper: true },
        { id: 's4-b2', kind: 'bullets', x: 516, y: 290, w: 380, h: 150, size: 17, color: T.text, font: 'body', marker: T.accent, lines: ['Nothing up front', 'About $9k a year of maintenance across every site once all fourteen are live', 'Savings return to the general fund'] },
        ...footer(4),
      ],
    },
    {
      index: 5, layout: 'closing', title: OUTLINE[5].title, bg: T.primary,
      boxes: [
        { id: 's5-ring', kind: 'shape', shape: 'ellipse', x: 690, y: 300, w: 380, h: 380, size: 0, color: T.onPrimary, stroke: T.onPrimary, strokeWidth: 1.5, opacity: 0.3, font: 'body' },
        { id: 's5-kicker', kind: 'text', x: 64, y: 150, w: 300, h: 18, text: 'Tonight’s ask', size: 12, weight: 600, color: T.onPrimary, opacity: 0.75, font: 'body', tracking: 0.14, upper: true },
        { id: 's5-title', kind: 'title', x: 64, y: 176, w: 720, h: 140, text: 'Approve the Phase 1 contract tonight', size: 56, weight: 600, color: T.onPrimary, font: 'display', lineHeight: 1.04 },
        ...([['$1.2M', 'contract value'], ['3 schools', 'in phase 1'], ['June 2026', 'installs begin']] as const).flatMap(([fig, label], i) => [
          { id: `s5-v${i}`, kind: 'metric', x: 64 + i * 230, y: 372, w: 210, h: 40, text: fig, size: 32, weight: 600, color: T.onPrimary, font: 'display' } as SceneBox,
          { id: `s5-l${i}`, kind: 'text', x: 64 + i * 230, y: 416, w: 210, h: 20, text: label, size: 13, color: T.onPrimary, opacity: 0.75, font: 'body' } as SceneBox,
        ]),
      ],
    },
  ];

  /* The checker's finding on slide 3 as first written, and the version the
     model sends back after being told exactly that. */
  const findings: Finding[] = [{ boxId: 's2-r3', check: 'overflow', detail: 'Runs 64pt past its box' }];
  const fixed: SceneSlide = {
    ...slides[2],
    boxes: slides[2].boxes.map((b) => (b.id === 's2-r3'
      ? { ...b, text: 'The 2019 facilities bond covers the rest, with no operating budget.' }
      : b)),
  };
  return { slides, findings, fixed, fixedBoxIds: ['s2-r3'] };
}

/* For "done with problems": a finding that survived the fix round. */
export const OPEN_PROBLEMS = [
  { slide: 5, detail: 'The right column’s second point runs 6pt past its box' },
];
