/* A PowerPoint file as the slide viewer draws it. The desktop's reader is office_view.deck. */
import type { DeckPreview, Para, Run, Slide, SlideShape } from '../../app/viewer/SlideViewer';
import { Theme, chartOf } from './look';
import { Unreadable, all, att, kid, kids, num, parse, pictureAt, rid, yes, type Live, type Picture, type Rel, type Zip } from './zip';

const PT = 12700;
const MAX_TABLE_ROWS = 60;
const ALIGN: Record<string, string> = { l: 'left', ctr: 'center', r: 'right', just: 'justify' };
/** Shapes the viewer can cut out of their box (viewer/shapes.ts). */
const CUT = /^(triangle|rtTriangle|diamond|parallelogram|trapezoid|pentagon|hexagon|octagon|chevron|homePlate|(right|left|up|down|leftRight)Arrow|star[45]|plus|wedgeRectCallout)$/;
/** "Medium Style 2", the table PowerPoint makes unless told otherwise, in its seven colours. */
const STYLES: Record<string, string> = {
  '{073A0DAA-6AF3-43AB-8588-CEC1D06C72B9}': 'dk1', '{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}': 'accent1', '{21E4AEA4-8DFA-4A89-87EB-49C32662AFE0}': 'accent2',
  '{F5AB1C69-6EDB-4FF4-983F-18BD219EF322}': 'accent3', '{00A15C55-8517-42AA-B614-E9B94910E393}': 'accent4', '{7DF18680-E054-41AD-8BC1-D1AEF772440D}': 'accent5',
  '{93296810-A885-4BE3-A3E7-6D5BEEA58F35}': 'accent6',
};
const paler = (hex: string, t: number) => `#${[0, 2, 4].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * t + 255 * (1 - t)).toString(16).padStart(2, '0').toUpperCase()).join('')}`;
const round = (v: number, at: number) => Number(v.toFixed(at));
const name = (el: Element) => kids(el).map((c) => kid(c, 'cNvPr')).find(Boolean) ?? null;
const placeholder = (el: Element) => kids(el).map((c) => kid(c, 'nvPr/ph')).find(Boolean) ?? null;

type Part = { path: string; root: Element; rels: Map<string, Rel> };
type Place = (x: number, y: number, w: number, h: number) => [number, number, number, number];
type Read<T> = (el: Element) => T | null | undefined;

/** Where a run's size, colour and weight come from when it doesn't say: its list style,
 *  then the layout's placeholder, the master's, and the master's text styles. */
class Styles {
  private chain: (Element | null)[] = [];
  /** The colour a shape drawn in PowerPoint gives its words, unless its own list says. */
  ink: string | null = null;

  constructor(el: Element, layout: Part | null, master: Part | null, theme: Theme) {
    this.chain.push(kid(el, 'txBody/lstStyle'));
    this.ink = theme.colour(kid(el, 'style/fontRef'));
    const ph = placeholder(el);
    const kind = ph ? att(ph, 'type') ?? 'body' : null;
    const titled = !!kind && /title/i.test(kind);
    if (ph) {
      const at = beneath(ph, layout, master);
      for (const other of at) this.chain.push(kid(other, 'txBody/lstStyle'));
    }
    this.chain.push(kid(master?.root, `txStyles/${titled && kind !== 'subTitle' ? 'titleStyle' : kind ? 'bodyStyle' : 'otherStyle'}`));
  }

  look<T>(level: number, read: Read<T>, from = 0, to = 9): T | null {
    for (const el of this.chain.slice(from, to)) {
      const lvl = kid(el, `lvl${level + 1}pPr`);
      const got = lvl ? read(lvl) : null;
      if (got !== null && got !== undefined) return got;
    }
    return null;
  }
}

/** The same placeholder on the layout (by its number) and on the master (by what it is for). */
function beneath(ph: Element, layout: Part | null, master: Part | null): Element[] {
  const shapes = (p: Part | null) => kids(kid(p?.root, 'cSld/spTree')).filter((s) => placeholder(s));
  const kind = att(ph, 'type') ?? 'body';
  const idx = att(ph, 'idx') ?? '0';
  const onLayout = shapes(layout).find((s) => (att(placeholder(s), 'idx') ?? '0') === idx && (idx !== '0' || (att(placeholder(s), 'type') ?? 'body') === kind)) ?? shapes(layout).find((s) => (att(placeholder(s), 'type') ?? 'body') === kind);
  const want = [kind, /title/i.test(kind) && kind !== 'subTitle' ? 'title' : 'body'];
  const onMaster = shapes(master).find((s) => want.includes(att(placeholder(s), 'type') ?? 'body'));
  return [onLayout, onMaster].filter((x): x is Element => !!x);
}

function paragraphs(body: Element | null, styles: Styles | null, theme: Theme, live?: Live | null): Para[] {
  const out: Para[] = [];
  const count = new Map<number, number>();
  for (const p of kids(body, 'p')) {
    const ppr = kid(p, 'pPr');
    const level = num(att(ppr, 'lvl'));
    const inherit = <T,>(read: Read<T>): T | null => (ppr ? read(ppr) : null) ?? styles?.look(level, read) ?? null;
    const runs: Run[] = [];
    for (const r of kids(p)) {
      if (r.localName === 'br') {
        runs.push({ t: '\n' });
        continue;
      }
      const text = ['r', 'fld'].includes(r.localName) ? kid(r, 't')?.textContent ?? '' : '';
      if (!text) continue;
      const own = kid(r, 'rPr');
      const def = <T,>(read: Read<T>): Read<T> => (el) => {
        const d = kid(el, 'defRPr');
        return d ? read(d) : null;
      };
      const get = <T,>(read: Read<T>): T | null => (own ? read(own) : null) ?? styles?.look(level, def(read)) ?? null;
      const run: Run = { t: text };
      const size = get((e) => att(e, 'sz'));
      if (size) run.size = num(size) / 100;
      if (yes(get((e) => att(e, 'b')))) run.b = true;
      if (yes(get((e) => att(e, 'i')))) run.i = true;
      if (yes(get((e) => att(e, 'u')))) run.u = true;
      const ink: Read<string> = (e) => theme.colour(kid(e, 'solidFill'));
      const c = (own ? ink(own) : null) ?? styles?.look(level, def(ink), 0, 1) ?? styles?.ink ?? styles?.look(level, def(ink), 1) ?? null;
      if (c) run.color = c;
      const said = get((e) => att(kid(e, 'latin'), 'typeface'));
      const face = (said === '+mj-lt' ? theme.major : said === '+mn-lt' ? theme.minor : said) || theme.minor;
      if (face) run.font = face;
      runs.push(run);
    }
    const para: Para = { runs, ...(live ? { at: live.mark(p) } : {}) };
    // Nothing in it yet: what is typed will be this size.
    if (live && !runs.length) {
      const size = num(att(kid(p, 'endParaRPr'), 'sz')) || num(styles?.look(level, (e) => att(kid(e, 'defRPr'), 'sz')));
      if (size) para.size = size / 100;
    }
    const align = inherit((e) => att(e, 'algn'));
    if (align) para.align = ALIGN[align] ?? 'left';
    let bullet: string | null = null;
    if ((runs.length || live) && !kid(ppr, 'buNone')) {
      const mark = inherit((e) => (kid(e, 'buNone') ? '' : att(kid(e, 'buChar'), 'char') ?? (kid(e, 'buAutoNum') ? '#' : null)));
      if (mark === '#') {
        count.set(level, (count.get(level) ?? 0) + 1);
        bullet = `${count.get(level)}.`;
      } else if (mark) bullet = mark.charCodeAt(0) >= 0xe000 && mark.charCodeAt(0) <= 0xf8ff ? '•' : mark;
    }
    if (bullet) para.bullet = bullet;
    else if (runs.length) count.clear();
    if (level) para.level = level;
    const left = num(inherit((e) => att(e, 'marL')));
    const first = num(inherit((e) => att(e, 'indent')));
    if (left) para.left = round(left / PT, 2);
    if (first) para.indent = round(first / PT, 2);
    const spacing = (tag: string) =>
      inherit((e) => {
        const s = kid(e, tag);
        const pts = kid(s, 'spcPts');
        const pc = kid(s, 'spcPct');
        return pts ? (['pt', num(att(pts, 'val')) / 100] as const) : pc ? (['x', num((att(pc, 'val') ?? '').replace('%', '')) / 100000] as const) : null;
      });
    for (const [tag, key] of [['spcBef', 'before'], ['spcAft', 'after']] as const) {
      const got = spacing(tag);
      if (got?.[0] === 'pt' && got[1]) para[key] = got[1];
    }
    const line = spacing('lnSpc');
    if (line?.[0] === 'x') para.lh = round(line[1], 3);
    // An exact height, as our own decks have it: told as the share of a single line, 1.2 of the letter.
    else if (line?.[1]) para.lh = round(line[1] / (1.2 * (Math.max(0, ...runs.map((r) => r.size ?? 0)) || 18)), 3);
    out.push(para);
  }
  return out;
}

const plainText = (body: Element | null) =>
  kids(body, 'p').map((p) => kids(p).map((r) => (r.localName === 'br' ? '\n' : ['r', 'fld'].includes(r.localName) ? kid(r, 't')?.textContent ?? '' : '')).join('')).join('\n').trim();

function outline(props: Element | null, style: Element | null, theme: Theme): SlideShape['line'] | null {
  const ln = kid(props, 'ln');
  const ref = kid(style, 'lnRef');
  if (kid(ln, 'noFill')) return null;
  const color = theme.fill(ln) ?? (ref && num(att(ref, 'idx')) > 0 ? theme.colour(ref) : null);
  if (!color) return null;
  const dash = att(kid(ln, 'prstDash'), 'val');
  const ends = [['headEnd', 's'], ['tailEnd', 'e']].filter(([tag]) => (att(kid(ln, tag!), 'type') ?? 'none') !== 'none').map(([, k]) => k).join('');
  return { color, w: round(num(att(ln, 'w'), 9525) / PT, 2), ...(dash && dash !== 'solid' ? { dash: true } : {}), ...(ends ? { ends } : {}) };
}

/** A drawing made point by point: its own outline, in its own units. */
function freeform(geom: Element | null): SlideShape['path'] | null {
  const path = kid(geom, 'pathLst/path');
  const w = num(att(path, 'w'));
  const h = num(att(path, 'h'));
  if (!path || !w || !h || kids(geom!.querySelector('*') && kid(geom, 'pathLst'), 'path').length > 12) return null;
  let d = '';
  for (const one of kids(kid(geom, 'pathLst'), 'path')) {
    // Each piece may have units of its own; they are all drawn in the first one's.
    const kx = w / (num(att(one, 'w')) || w);
    const ky = h / (num(att(one, 'h')) || h);
    let at = [0, 0];
    for (const step of kids(one)) {
      if (step.localName === 'close') {
        d += 'Z';
        continue;
      }
      if (step.localName === 'arcTo') {
        const [wr, hr, st, sw] = ['wR', 'hR', 'stAng', 'swAng'].map((k) => Number(att(step, k)));
        if (![wr, hr, st, sw].every(Number.isFinite)) return null;
        const [a, b] = [(st! / 60000) * (Math.PI / 180), ((st! + sw!) / 60000) * (Math.PI / 180)];
        at = [at[0]! + wr! * kx * (Math.cos(b) - Math.cos(a)), at[1]! + hr! * ky * (Math.sin(b) - Math.sin(a))];
        d += `A${round(wr! * kx, 2)} ${round(hr! * ky, 2)} 0 ${Math.abs(sw!) > 10_800_000 ? 1 : 0} ${sw! > 0 ? 1 : 0} ${round(at[0]!, 2)} ${round(at[1]!, 2)}`;
        continue;
      }
      const pts = kids(step, 'pt').map((p) => [Number(att(p, 'x')) * kx, Number(att(p, 'y')) * ky]);
      const letter = { moveTo: 'M', lnTo: 'L', cubicBezTo: 'C', quadBezTo: 'Q' }[step.localName];
      if (!letter || !pts.length || pts.flat().some((v) => !Number.isFinite(v))) return null; // drawn with formulas: its box stands in
      at = pts[pts.length - 1]!;
      d += letter + pts.map((p) => `${round(p[0]!, 2)} ${round(p[1]!, 2)}`).join(' ');
    }
  }
  return d ? { w, h, d } : null;
}

export async function deck(zip: Zip, maxSlides = 200): Promise<{ preview: DeckPreview & { kind: 'slides'; images: number }; pictures: Picture[] }> {
  const main = 'ppt/presentation.xml';
  const show = await zip.xml(main);
  if (!show) throw new Unreadable('It is damaged: the slides are missing.');
  const size = kid(show, 'sldSz');
  const sw = num(att(size, 'cx'), 12192000);
  const sh = num(att(size, 'cy'), 6858000);
  const pictures: Picture[] = [];
  const pictured = new Map<string, number>();
  const parts = new Map<string, Promise<Part | null>>();
  const open = (path?: string | null) => {
    if (!path) return Promise.resolve(null);
    if (!parts.has(path)) parts.set(path, (async () => {
      const root = await zip.xml(path);
      return root ? { path, root, rels: await zip.rels(path) } : null;
    })());
    return parts.get(path)!;
  };
  const toward = (p: Part | null, kind: string) => [...(p?.rels.values() ?? [])].find((r) => r.kind === kind && !r.outside)?.to ?? null;
  const picture = (part: Part, id: string | null): number | null => {
    const rel = id ? part.rels.get(id) : null;
    if (!rel || rel.outside || !zip.has(rel.to)) return null;
    if (!pictured.has(rel.to)) {
      pictured.set(rel.to, pictures.length);
      pictures.push(pictureAt(rel.to));
    }
    return pictured.get(rel.to)!;
  };
  const themes = new Map<string, Theme>();
  /** Only what is on the slide itself is edited: the layout's words are every slide's. */
  const mine = (part: Part) => (part.path.startsWith('ppt/slides/') ? zip.live : null);

  const draw = async (el: Element, part: Part, slide: { layout: Part | null; master: Part | null; theme: Theme; title: Element | null }, place: Place): Promise<SlideShape[]> => {
    const { theme } = slide;
    // Newer features come with a plain version beside them for readers that don't know them.
    if (el.localName === 'AlternateContent') {
      const inner = kids(kid(el, 'Fallback') ?? kid(el, 'Choice'));
      return (await Promise.all(inner.map((k) => draw(k, part, slide, place)))).flat();
    }
    if (!['sp', 'pic', 'graphicFrame', 'grpSp', 'cxnSp'].includes(el.localName) || yes(att(name(el), 'hidden'))) return [];
    if (el.localName === 'grpSp') {
      const x = kid(el, 'grpSpPr/xfrm');
      let inner = place;
      if (x && kid(x, 'chOff')) {
        const [ox, oy, w, h, cx, cy, cw, ch] = [[kid(x, 'off'), 'x'], [kid(x, 'off'), 'y'], [kid(x, 'ext'), 'cx'], [kid(x, 'ext'), 'cy'], [kid(x, 'chOff'), 'x'], [kid(x, 'chOff'), 'y'], [kid(x, 'chExt'), 'cx'], [kid(x, 'chExt'), 'cy']].map(([e, k]) => num(att(e as Element, k as string))) as number[];
        const kx = w! / (cw || 1);
        const ky = h! / (ch || 1);
        inner = (l, t, a, b) => place(ox! + (l - cx!) * kx, oy! + (t - cy!) * ky, a * kx, b * ky);
      }
      return (await Promise.all(kids(el).slice(2).map((k) => draw(k, part, slide, inner).catch(() => [])))).flat();
    }
    const ph = placeholder(el);
    const props = kid(el, 'spPr');
    const xfrm = kid(el, 'xfrm') ?? kid(props, 'xfrm') ?? (ph ? beneath(ph, slide.layout, slide.master).map((s) => kid(s, 'spPr/xfrm')).find(Boolean) ?? null : null);
    let box: SlideShape['box'] = null;
    let [w, h] = [0, 0];
    if (kid(xfrm, 'off') && kid(xfrm, 'ext')) {
      const got = place(num(att(kid(xfrm, 'off'), 'x')), num(att(kid(xfrm, 'off'), 'y')), num(att(kid(xfrm, 'ext'), 'cx')), num(att(kid(xfrm, 'ext'), 'cy')));
      [, , w, h] = got;
      box = { x: round(got[0] / sw, 5), y: round(got[1] / sh, 5), w: round(w / sw, 5), h: round(h / sh, 5) };
    }
    const one: SlideShape = { type: 'box', box };
    const turn = num(att(xfrm, 'rot')) / 60000;
    if (turn) one.rot = round(((turn % 360) + 360) % 360, 2);

    if (el.localName === 'graphicFrame') {
      const data = kid(el, 'graphic/graphicData');
      const c = kid(data, 'chart');
      if (c) {
        const to = part.rels.get(rid(c) ?? '')?.to;
        const chart = to ? chartOf(await zip.xml(to), theme) : null;
        return chart ? [{ ...one, type: 'chart', chart }] : [];
      }
      const tbl = kid(data, 'tbl');
      if (!tbl) return [];
      const widths = kids(kid(tbl, 'tblGrid'), 'gridCol').map((g) => num(att(g, 'w')));
      const sum = widths.reduce((a, b) => a + b, 0) || 1;
      const look = kid(tbl, 'tblPr');
      const accent = theme.colours[STYLES[(kid(look, 'tableStyleId')?.textContent ?? '').trim().toUpperCase()] ?? ''];
      const top = yes(att(look, 'firstRow'));
      const rows = kids(tbl, 'tr').slice(0, MAX_TABLE_ROWS).map((r, n) => ({
        h: round(num(att(r, 'h')) / sh, 5),
        cells: kids(r, 'tc').map((tc) => {
          const cell: NonNullable<SlideShape['rows']>[number]['cells'][number] = { text: plainText(kid(tc, 'txBody')), paras: paragraphs(kid(tc, 'txBody'), null, theme, mine(part)) };
          const fill = theme.fill(kid(tc, 'tcPr'));
          const head = !!accent && top && n === 0;
          if (fill) cell.fill = fill;
          else if (accent && !kid(tc, 'tcPr/noFill')) cell.fill = head ? `#${accent}` : yes(att(look, 'bandRow')) && (n - Number(top)) % 2 === 0 ? paler(accent, 0.4) : paler(accent, 0.2);
          if (head) for (const p of cell.paras) for (const x of p.runs) if (x.t !== '\n') Object.assign(x, { b: true, color: x.color ?? `#${theme.colours.lt1}` });
          const [across, down] = [num(att(tc, 'gridSpan'), 1), num(att(tc, 'rowSpan'), 1)];
          if (across > 1) cell.across = across;
          if (down > 1) cell.down = down;
          if (yes(att(tc, 'hMerge')) || yes(att(tc, 'vMerge'))) cell.under = true;
          return cell;
        }),
      }));
      return [{ ...one, type: 'table', rows, cols: widths.map((x) => round(x / sum, 4)) }];
    }

    const geom = kid(props, 'prstGeom');
    const shape = att(geom, 'prst') ?? 'rect';
    const guides = kids(kid(geom, 'avLst'), 'gd').map((g) => num((att(g, 'fmla') ?? '').split(' ').pop()) / 100000);
    if (shape === 'ellipse') one.geom = 'ellipse';
    else if (shape.startsWith('round')) one.radius = round(((guides[0] ?? 0.16667) * Math.min(w, h)) / PT, 2);

    if (el.localName === 'pic') {
      const ref = picture(part, rid(kid(el, 'blipFill/blip'), 'embed'));
      if (ref === null) return [];
      const rect = kid(el, 'blipFill/srcRect');
      const crop = ['l', 't', 'r', 'b'].map((k) => round(Math.max(0, num(att(rect, k)) / 100000), 4));
      const line = outline(props, null, theme);
      return [{ ...one, type: 'image', ref, ...(line ? { line } : {}), ...(crop.some(Boolean) ? { crop } : {}), alt: (att(name(el), 'descr') || att(name(el), 'name') || '').trim() }];
    }

    const style = kid(el, 'style');
    const fillRef = kid(style, 'fillRef');
    const isLine = shape === 'line' || /Connector/.test(shape) || el.localName === 'cxnSp';
    const blip = kid(props, 'blipFill/blip');
    const behind = blip ? picture(part, rid(blip, 'embed')) : null;
    if (behind !== null) one.pic = behind;
    const own = ['noFill', 'solidFill', 'gradFill', 'pattFill', 'blipFill', 'grpFill'].some((k) => kid(props, k));
    // A shape drawn by hand in PowerPoint keeps its colour in its style, not on itself.
    const fill = isLine ? null : theme.fill(props) ?? (!own && fillRef && num(att(fillRef, 'idx')) > 0 ? theme.colour(fillRef) : null);
    if (fill) one.fill = fill;
    const line = outline(props, style, theme);
    if (line) one.line = line;
    const flipped = [yes(att(xfrm, 'flipH')), yes(att(xfrm, 'flipV'))];
    if (isLine) {
      one.geom = 'line';
      if (flipped[0] !== flipped[1]) one.flip = true;
      if (line?.ends && flipped[0]) line.ends = line.ends === 's' ? 'e' : line.ends === 'e' ? 's' : line.ends;
    } else {
      const path = freeform(kid(props, 'custGeom'));
      if (path) one.path = path;
      else if (CUT.test(shape)) {
        one.cut = shape;
        if (guides.length) one.adj = guides;
      }
      if ((one.path || one.cut) && flipped[0]) one.fh = true;
      if ((one.path || one.cut) && flipped[1]) one.fv = true;
    }

    const body = kid(el, 'txBody');
    const text = plainText(body);
    // Being edited, a box that was emptied is still there to type in.
    if (text || (body && ph && mine(part) && !/^(dt|ftr|sldNum)$/.test(att(ph, 'type') ?? ''))) {
      const bp = kid(body, 'bodyPr');
      const under = ph ? beneath(ph, slide.layout, slide.master).map((s) => kid(s, 'txBody/bodyPr')) : [];
      const say = (k: string) => [bp, ...under].map((b) => att(b, k)).find((v) => v !== null) ?? null;
      const paras = paragraphs(body, new Styles(el, slide.layout, slide.master, theme), theme, mine(part));
      const first = paras.flatMap((p) => p.runs).find((r) => r.t.trim());
      Object.assign(one, { type: 'text', text, paras, title: el === slide.title, size: first?.size, bold: !!first?.b, align: paras.find((p) => p.align)?.align });
      one.anchor = say('anchor') ?? 't';
      one.inset = ([['lIns', 91440], ['tIns', 45720], ['rIns', 91440], ['bIns', 45720]] as const).map(([k, d]) => round(num(say(k), d) / PT, 2));
      if (att(bp, 'wrap') === 'none') one.nowrap = true;
      const shrink = att(kid(bp, 'normAutofit'), 'fontScale');
      if (shrink) one.scale = num(shrink.replace('%', '')) / 100000;
      const vert = att(bp, 'vert');
      if (vert && vert !== 'horz') one.vert = vert === 'vert270' ? 'up' : 'down';
    }
    return one.type === 'box' && !one.fill && !one.line && one.pic === undefined ? [] : [one];
  };

  const same: Place = (...b) => b;
  const list = await zip.rels(main);
  const slides: Slide[] = [];
  for (const id of kids(kid(show, 'sldIdLst'), 'sldId').slice(0, maxSlides)) {
    const part = await open(list.get(rid(id) ?? '')?.to);
    const i = slides.length + 1;
    if (!part) continue;
    const layout = await open(toward(part, 'slideLayout'));
    const master = await open(toward(layout, 'slideMaster'));
    const key = master?.path ?? '';
    if (!themes.has(key)) themes.set(key, new Theme(toward(master, 'theme') ? await zip.text(toward(master, 'theme')!) : null, kid(master?.root, 'clrMap')));
    const theme = themes.get(key)!;
    let bg: string | null = null;
    let bgPic: number | null = null;
    for (const holder of [part, layout, master]) {
      const b = kid(holder?.root, 'cSld/bg');
      if (!holder || !b) continue;
      bg = kid(b, 'bgPr') ? theme.fill(kid(b, 'bgPr')) : theme.colour(kid(b, 'bgRef'));
      bgPic = picture(holder, rid(kid(b, 'bgPr/blipFill/blip'), 'embed'));
      break;
    }
    const tree = kids(kid(part.root, 'cSld/spTree'));
    const title = tree.find((s) => s.localName === 'sp' && ['title', 'ctrTitle'].includes(att(placeholder(s), 'type') ?? '')) ?? null;
    const ctx = { layout, master, theme, title };
    const shapes: SlideShape[] = [];
    // A template draws its logo and bars on the master and layout.
    if (att(part.root, 'showMasterSp') !== '0')
      for (const holder of [att(layout?.root, 'showMasterSp') === '0' ? null : master, layout])
        for (const s of kids(kid(holder?.root, 'cSld/spTree')))
          if (!placeholder(s)) shapes.push(...(await draw(s, holder!, { ...ctx, title: null }, same).catch(() => [])).map((d) => ({ ...d, behind: true })));
    for (const s of tree) shapes.push(...(await draw(s, part, ctx, same).catch(() => []))); // one odd shape never costs the slide
    const words = shapes.filter((s) => s.type === 'text' && !s.behind);
    let name = words.find((s) => s.title)?.text ?? '';
    if (!name && words.length) {
      // Generated decks rarely use the title box: the largest words near the top are it.
      const top = words.filter((s) => s.box && s.box.y < 0.66);
      name = (top.length ? top : words).reduce((a, b) => ((b.size ?? 0) > (a.size ?? 0) ? b : a)).text!.split('\n')[0]!;
    }
    const noted = await open(toward(part, 'notesSlide'));
    const says = kids(kid(noted?.root, 'cSld/spTree')).find((s) => att(placeholder(s), 'type') === 'body');
    slides.push({ index: i, ...(zip.live ? { at: zip.live.mark(id) } : {}), title: name, shapes, notes: plainText(kid(says, 'txBody')), bg: bg ?? '#FFFFFF', ink: theme.ink, ...(bgPic !== null ? { bgPic } : {}) });
  }
  return { preview: { kind: 'slides', slides, aspect: round(sw / sh, 5), width_pt: round(sw / PT, 2), images: pictures.length }, pictures };
}

/** The words of a deck, for a model to read: what each slide says, its tables, charts and notes. */
export function deckText(p: DeckPreview): string {
  return p.slides
    .map((s) => {
      const said = s.shapes.filter((x) => !x.behind).map((x) => {
        if (x.type === 'text') return x.title ? '' : x.paras?.map((q) => `${'  '.repeat(q.level ?? 0)}${q.bullet ? '- ' : ''}${q.runs.map((r) => r.t).join('')}`).join('\n') ?? x.text ?? '';
        if (x.type === 'table') return x.rows?.map((r) => `| ${r.cells.map((c) => c.text.replace(/\s+/g, ' ')).join(' | ')} |`).join('\n') ?? '';
        if (x.type === 'chart' && x.chart) return `Chart${x.chart.title ? ` "${x.chart.title}"` : ''}: ${x.chart.series.map((c) => `${c.name ? `${c.name}: ` : ''}${c.values.map((v, i) => `${x.chart!.cats[i] ?? i + 1} = ${v ?? 'none'}`).join(', ')}`).join('; ')}`;
        return x.type === 'image' && x.alt ? `[Picture: ${x.alt}]` : '';
      });
      return [`## Slide ${s.index}: ${s.title || 'no title'}`, ...said.filter((t) => t.trim() && t.trim() !== s.title), s.notes && `Speaker notes: ${s.notes}`].filter(Boolean).join('\n');
    })
    .join('\n\n');
}

export { all, parse };
