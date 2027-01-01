/* A Mermaid diagram, drawn to be looked at in the app and to leave it as a file.
 *
 * Mermaid 12 changed what it does when nothing is said (found 2027-01-01 on a flowchart of eleven steps): its new layout put the first step
 * at the bottom with arrows all the way round, and its labels became HTML inside the picture. That HTML isn't valid in a picture's file, so
 * "Copy as image" did nothing, the saved file opened nowhere but in a web page, and words were cut off wherever the font was another.
 * So it is said here: the labels are text, the first step is at the top, and a file carries its font, its size and its background. */

let mermaidModule: Promise<typeof import('mermaid')['default']> | null = null;
/* Mermaid is a large library and most replies never contain a diagram, so it
   is loaded the first time one appears rather than with the app. */
const loadMermaid = () => (mermaidModule ??= import('mermaid').then((m) => m.default));

const LETTER = 7.8;
/** How wide a step's words may run before they wrap: room for its longest word, which is broken in the middle otherwise ("Actio / ns"). */
export function wrapAt(source: string): number {
  const longest = Math.max(0, ...(source.match(/[^\s"[\](){}|<>]+/g) ?? []).map((w) => w.length));
  return Math.round(Math.min(460, Math.max(260, longest * LETTER + 16)));
}

/** `a` with `part` of `b` in it, as a plain colour; `a` when one of them isn't. */
function blend(a: string, b: string, part: number): string {
  const read = (c: string) => {
    const hex = /^#([\da-f]{6})$/i.exec(c.trim())?.[1] ?? /^#([\da-f]{3})$/i.exec(c.trim())?.[1]?.replace(/./g, '$&$&');
    return hex ? [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16)) : (/^rgba?\(([^)]+)\)/.exec(c.trim())?.[1]?.split(/[\s,/]+/).slice(0, 3).map(Number) ?? null);
  };
  const [x, y] = [read(a), read(b)];
  return x && y ? `#${x.map((n, i) => Math.round(n + (y[i]! - n) * part).toString(16).padStart(2, '0')).join('')}` : a;
}

const reader = (el: Element) => {
  const css = getComputedStyle(el);
  return (name: string) => css.getPropertyValue(`--${name}`).trim();
};

/** What a diagram stands on, in the theme `el` is in. */
export const behind = (el: Element) => reader(el)('colorNeutralBackground2') || '#ffffff';

/* What a part of something is told from the next by: pie slices, branches of a mind map, sections, bars. In the theme's greys they
   were black beside black. In this order every two neighbours are told apart by colour-blind people too. */
const SERIES = {
  dark: ['#8e95e1', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#338ced', '#eb6263'],
  light: ['#5b61c9', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#257de0', '#ec4647'],
};

/** Black or white, whichever is read better on `colour`. */
function wordsOn(colour: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => (parseInt(colour.slice(i, i + 2), 16) / 255) ** 2.2) as [number, number, number];
  const light = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return 1.05 / (light + 0.05) > (light + 0.05) / 0.053 ? '#ffffff' : '#0b0b0b';
}

function series(el: Element, dark: boolean) {
  const v = reader(el);
  const ground = v('colorNeutralBackground2');
  const words = v('colorNeutralForeground1');
  const all = SERIES[dark ? 'dark' : 'light'];
  const out: Record<string, unknown> = {
    pieStrokeColor: ground, pieOuterStrokeColor: ground, pieOuterStrokeWidth: '0px', pieStrokeWidth: '2px', pieOpacity: '1',
    pieTitleTextColor: words, pieLegendTextColor: words, pieSectionTextColor: words,
    xyChart: { backgroundColor: 'transparent', plotColorPalette: all.join(','), titleColor: words, xAxisLabelColor: words, xAxisTitleColor: words, yAxisLabelColor: words, yAxisTitleColor: words },
  };
  for (let n = 0; n < 12; n += 1) {
    const c = all[n % all.length]!;
    /* Words stand on these, so they are the colour laid thinly over the ground. */
    const thin = blend(ground, c, 0.3);
    out[`pie${n + 1}`] = blend(ground, c, dark ? 0.62 : 0.55);
    out[`cScale${n}`] = thin;
    out[`cScaleLabel${n}`] = words;
    out[`cScaleInv${n}`] = c;
    out[`cScalePeer${n}`] = c;
    if (n < 8) {
      out[`git${n}`] = c;
      out[`gitBranchLabel${n}`] = wordsOn(c);
      out[`fillType${n}`] = thin;
    }
  }
  return out;
}

/* Mermaid takes concrete colours, not CSS variables, so the Fluent theme's
   resolved values are read off the page and handed over. */
function themeVariables(el: Element, dark: boolean): Record<string, unknown> {
  const v = reader(el);
  const words = v('colorNeutralForeground1');
  const box = v('colorNeutralBackground1');
  const ground = v('colorNeutralBackground2');
  /* A box is told from its ground by its edge, and the app's own edges are fainter than a drawing can do with. */
  const edge = blend(box, words, 0.3);
  return {
    background: 'transparent',
    fontFamily: v('fontFamilyBase') || 'Segoe UI, sans-serif',
    fontSize: '14px',
    primaryColor: box,
    primaryBorderColor: edge,
    primaryTextColor: words,
    secondaryColor: v('colorNeutralBackground3'),
    secondaryBorderColor: edge,
    secondaryTextColor: words,
    tertiaryColor: ground,
    tertiaryBorderColor: blend(ground, words, 0.16),
    tertiaryTextColor: v('colorNeutralForeground2'),
    lineColor: v('colorNeutralForeground3'),
    textColor: words,
    mainBkg: box,
    nodeBorder: edge,
    clusterBkg: blend(ground, words, 0.03),
    clusterBorder: blend(ground, words, 0.16),
    edgeLabelBackground: ground,
    titleColor: words,
    noteBkgColor: v('colorNeutralBackground3'),
    noteTextColor: words,
    noteBorderColor: edge,
    actorBkg: box,
    actorBorder: v('colorBrandStroke1') || edge,
    actorTextColor: words,
    signalColor: v('colorNeutralForeground2'),
    signalTextColor: words,
    sequenceNumberColor: ground,
    taskTextColor: words,
    taskTextOutsideColor: words,
    sectionBkgColor: blend(ground, words, 0.05),
    altSectionBkgColor: 'transparent',
    gridColor: blend(ground, words, 0.16),
    ...series(el, dark),
  };
}

/** What a diagram says for itself (its own `%%{init}%%` or front matter) still counts over this. */
export function diagramConfig(source: string, colours: Record<string, unknown>, dark: boolean) {
  return {
    startOnLoad: false,
    securityLevel: 'strict' as const,
    theme: 'base' as const,
    look: 'classic' as const,
    layout: 'dagre',
    htmlLabels: false,
    themeVariables: { ...colours, darkMode: dark },
    /* An arrow went on through the words on it. */
    themeCSS: '.edgeLabel rect, .edgeLabels rect.background { opacity: 1 !important; }',
    flowchart: { curve: 'rounded' as const, wrappingWidth: wrapAt(source), padding: 14, subGraphTitleMargin: { top: 6, bottom: 14 } },
  };
}

let count = 0;
/** The diagram as SVG in the colours of the theme `el` is in, or null when Mermaid can't read it. */
export async function drawDiagram(source: string, el: Element, dark: boolean, id = `diagram-file-${(count += 1)}`): Promise<string | null> {
  const mermaid = await loadMermaid();
  mermaid.initialize(diagramConfig(source, themeVariables(el, dark), dark));
  if (!(await mermaid.parse(source, { suppressErrors: true }))) return null;
  return tidy((await mermaid.render(id, source)).svg);
}

const NS = 'http://www.w3.org/2000/svg';
const at = (el: Element | null, name: string) => parseFloat(el?.getAttribute(name) ?? '') || 0;

/** The drawing as Mermaid made it, put right, as valid XML. */
export function tidy(svg: string): string {
  /* Read as a page is, which forgives a <br>, and never put in one: nothing in it runs or is fetched. */
  const el = new DOMParser().parseFromString(svg, 'text/html').querySelector('svg');
  if (!el) return svg;
  for (const box of el.querySelectorAll('.node rect.basic, .cluster > rect')) {
    box.setAttribute('rx', '8');
    box.setAttribute('ry', '8');
  }
  /* Words that are written from the left in a box that is wider than they are: in the middle of it, as in every other box. */
  for (const box of el.querySelectorAll('.node.statediagram-state, .node.mindmap-node')) {
    const labels = box.querySelectorAll('.label');
    const label = labels[0];
    const words = label?.querySelector('text');
    if (labels.length !== 1 || !words || words.hasAttribute('text-anchor')) continue;
    label!.setAttribute('transform', (label!.getAttribute('transform') ?? '').replace(/translate\(\s*[-\d.]+/, 'translate(0'));
    words.setAttribute('text-anchor', 'middle');
  }
  /* A group's title: at its corner, where fewer arrows come in, and over those that do. */
  for (const label of el.querySelectorAll('.cluster > .cluster-label')) {
    const frame = label.parentElement!.querySelector(':scope > rect');
    const [, x, y] = /translate\(\s*([-\d.]+)[ ,]+([-\d.]+)/.exec(label.getAttribute('transform') ?? '') ?? [];
    const root = label.closest('.root');
    if (!frame || !x || !root || label.querySelector('foreignObject')) continue;
    const words = at(frame, 'width') - 2 * (Number(x) - at(frame, 'x'));
    if (!(words > 0)) continue;
    label.setAttribute('transform', `translate(${at(frame, 'x') + 14}, ${y})`);
    const over = el.ownerDocument.createElementNS(NS, 'g');
    over.setAttribute('class', 'cluster');
    const back = el.ownerDocument.createElementNS(NS, 'rect');
    for (const [k, v] of Object.entries({ x: at(frame, 'x') + 8, y: Number(y) + 1, width: words + 12, height: 22, rx: 4 })) back.setAttribute(k, String(v));
    back.setAttribute('style', `${frame.getAttribute('style') ?? ''};stroke:none`);
    over.append(back, label);
    root.append(over);
  }
  /* Said again by the serializer, and twice is not valid either. */
  for (const part of el.querySelectorAll('foreignObject [xmlns]')) part.removeAttribute('xmlns');
  return new XMLSerializer().serializeToString(el);
}

/* The app's own letters, for a file that is opened where there are none. */
const FACES = [
  { file: '/fonts/dm-sans-400-normal-latin.woff2', wanted: /./ },
  { file: '/fonts/dm-sans-400-normal-latin-ext.woff2', wanted: /[\u0100-\u02ff\u1e00-\u1eff\u20a0-\u20cf]/ },
];
const faces = new Map<string, Promise<string>>();

function face(file: string): Promise<string> {
  let got = faces.get(file);
  if (!got) {
    got = (async () => {
      const r = await fetch(file);
      if (!r.ok) throw new Error(String(r.status));
      const bytes = new Uint8Array(await r.arrayBuffer());
      let raw = '';
      for (let i = 0; i < bytes.length; i += 0x8000) raw += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      return `data:font/woff2;base64,${btoa(raw)}`;
    })();
    faces.set(file, got);
    got.catch(() => faces.delete(file));
  }
  return got;
}

/** The drawing as a file that looks the same everywhere: its own size, background and font. Without the font it is still good. */
export async function asFile(svg: string, background: string): Promise<string> {
  const doc = new DOMParser().parseFromString(svg, 'image/svg+xml');
  const el = doc.documentElement;
  if (el.nodeName !== 'svg') return svg;
  const box = (el.getAttribute('viewBox') ?? '').split(/[\s,]+/).map(Number);
  if (box.length === 4 && box[2]! > 0 && box[3]! > 0) {
    const [x, y, w, h] = box as [number, number, number, number];
    const room = 16;
    el.setAttribute('viewBox', [x - room, y - room, w + 2 * room, h + 2 * room].join(' '));
    el.setAttribute('width', String(Math.ceil(w + 2 * room)));
    el.setAttribute('height', String(Math.ceil(h + 2 * room)));
    el.removeAttribute('style');
    const back = doc.createElementNS(NS, 'rect');
    for (const [k, v] of Object.entries({ x: x - room, y: y - room, width: w + 2 * room, height: h + 2 * room, fill: background })) back.setAttribute(k, String(v));
    el.insertBefore(back, el.firstChild);
  }
  const words = el.textContent ?? '';
  const made = await Promise.all(FACES.filter((f) => f.wanted.test(words)).map(async ({ file }) => `@font-face{font-family:'DM Sans';font-weight:100 1000;src:url(${await face(file)}) format('woff2');}`)).catch(() => []);
  if (made.length) {
    const style = doc.createElementNS(NS, 'style');
    /* The one that has the plain letters last: of two that both match, the last is asked first. */
    style.textContent = made.reverse().join('');
    el.insertBefore(style, el.firstChild);
  }
  return new XMLSerializer().serializeToString(doc);
}
