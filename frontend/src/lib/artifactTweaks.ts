/* Changing how a page looks without asking the model: its own colours, its corners, how big
 * it all is and its typeface. Works on the page's text, so what is saved is an ordinary new
 * version that the model, a download and the diff all understand.
 *
 * Only the styling is touched: <style> blocks, style="" and an SVG's fill and stroke. A colour
 * written in a script is left alone, since changing code by pattern is how pages break. */

export type TweakFont = 'own' | 'sans' | 'serif' | 'mono';
export type Tweaks = {
  /** Each of the page's colours that was changed: from → to, as #rrggbb. */
  colours: Record<string, string>;
  /** 1 is as it was made. */
  size: number;
  /** Corners, times what they were: 0 is square. */
  corners: number;
  font: TweakFont;
};
export const NO_TWEAKS: Tweaks = { colours: {}, size: 1, corners: 1, font: 'own' };

const FONTS: Record<Exclude<TweakFont, 'own'>, string> = {
  sans: '"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif',
  serif: 'Georgia,"Times New Roman",serif',
  mono: '"Cascadia Code",Consolas,ui-monospace,monospace',
};

const STYLE = /(<style\b[^>]*>)([\s\S]*?)(<\/style>)/gi;
const ATTRS = /(\s(?:style|fill|stroke|stop-color|bgcolor)\s*=\s*)("[^"]*"|'[^']*')/gi;
const HEX = /#([0-9a-f]{6}|[0-9a-f]{3})(?![0-9a-z_-])/gi;
const RGB = /rgb\(\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*\)/gi;
const OURS = /\s*<style id="pnx-tweaks"[^>]*>[\s\S]*?<\/style>/i;

const full = (hex: string) => {
  const h = hex.toLowerCase();
  return h.length === 3 ? `#${[...h].map((c) => c + c).join('')}` : `#${h}`;
};
const fromRgb = (r: string, g: string, b: string) => `#${[r, g, b].map((n) => Math.min(255, Number(n)).toString(16).padStart(2, '0')).join('')}`;

/** Runs `fn` over each piece of styling in the page, and on nothing else. */
function eachStyling(html: string, fn: (css: string) => string): string {
  // Scripts are set aside first: a string in one can look like a tag or an attribute.
  const kept: string[] = [];
  const held = html.replace(/<script\b[\s\S]*?<\/script>/gi, (s) => `\u0000${kept.push(s) - 1}\u0000`);
  return held
    .replace(STYLE, (_, open, css, close) => open + fn(css) + close)
    .replace(ATTRS, (_, name, value) => name + fn(value))
    .replace(/\u0000(\d+)\u0000/g, (_, i) => kept[Number(i)]);
}

const brightness = (hex: string) => {
  const n = parseInt(hex.slice(1), 16);
  return (((n >> 16) & 255) * 299 + ((n >> 8) & 255) * 587 + (n & 255) * 114) / 1000;
};
const colourful = (hex: string) => {
  const n = parseInt(hex.slice(1), 16);
  const c = [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  return Math.max(...c) - Math.min(...c);
};

/** The page's colours, the ones that give it its look first: what is used most, with a real
 *  colour counting for more than another grey. */
export function pageColours(html: string, most = 8): string[] {
  const count = new Map<string, number>();
  const add = (c: string) => count.set(c, (count.get(c) ?? 0) + 1);
  eachStyling(withoutTweaks(html), (css) => {
    for (const m of css.matchAll(HEX)) add(full(m[1]));
    for (const m of css.matchAll(RGB)) add(fromRgb(m[1], m[2], m[3]));
    return css;
  });
  const worth = (c: string) => (count.get(c) ?? 0) * (colourful(c) > 24 ? 3 : 1);
  return [...count.keys()].sort((a, b) => worth(b) - worth(a) || brightness(a) - brightness(b)).slice(0, most);
}

/** What was saved by Tweaks last time, taken back out. */
export const withoutTweaks = (html: string) => html.replace(OURS, '');

/** The size and typeface saved last time; colours and corners are in the page itself by then. */
export function savedTweaks(html: string): Tweaks {
  const tag = OURS.exec(html)?.[0] ?? '';
  const size = Number(/data-size="([\d.]+)"/.exec(tag)?.[1] ?? 1);
  const font = (/data-font="(\w+)"/.exec(tag)?.[1] ?? 'own') as TweakFont;
  return { colours: {}, size: size >= 0.5 && size <= 2 ? size : 1, corners: 1, font: font in FONTS ? font : 'own' };
}

function tweakCss(css: string, t: Tweaks): string {
  let out = css;
  if (Object.keys(t.colours).length) {
    out = out
      .replace(HEX, (all, h) => t.colours[full(h)] ?? all)
      .replace(RGB, (all, r, g, b) => t.colours[fromRgb(r, g, b)] ?? all);
  }
  if (t.corners !== 1) {
    // Lengths only: 50% and 999px are circles and pills, which are shapes, not corners.
    out = out.replace(/((?:border-(?:[a-z]+-){0,2}radius|--[\w-]*(?:radius|rounded)[\w-]*)\s*:\s*)([^;}"']+)/gi, (_, name, value) =>
      name + value.replace(/(\d*\.?\d+)(px|r?em)\b/g, (one: string, n: string, unit: string) =>
        unit === 'px' && Number(n) >= 100 ? one : `${Number((Number(n) * t.corners).toFixed(2))}${unit}`));
  }
  return out;
}

/** The rules for size and typeface, or nothing when both are the page's own. */
export function extraCss(t: Tweaks): string {
  return (t.size !== 1 ? `body{zoom:${t.size}}` : '') +
    (t.font !== 'own' ? `body,body :where(h1,h2,h3,h4,h5,h6,p,li,a,button,input,select,textarea,label,td,th,span,div){font-family:${FONTS[t.font]}!important}` : '');
}

/** The page with these tweaks in it. */
export function applyTweaks(html: string, t: Tweaks): string {
  const page = eachStyling(withoutTweaks(html), (css) => tweakCss(css, t));
  const css = extraCss(t);
  if (!css) return page;
  const tag = `<style id="pnx-tweaks" data-size="${t.size}" data-font="${t.font}">${css}</style>`;
  const head = /<\/head>/i.exec(page);
  if (head) return page.slice(0, head.index) + tag + page.slice(head.index);
  const body = /<body\b[^>]*>/i.exec(page);
  if (body) return page.slice(0, body.index + body[0].length) + tag + page.slice(body.index + body[0].length);
  return tag + page;
}

/** The same page with its <style> blocks numbered, so new rules can be sent to them while it
 *  runs. Only what is shown has these, never what is saved. */
export const numberStyles = (html: string) => {
  let n = 0;
  return html.replace(/<style\b/gi, (s) => `${s} data-pnx-s="${n++}"`);
};

/** What each numbered block should say now. */
export const styleTexts = (html: string): string[] => [...html.matchAll(STYLE)].map((m) => m[2]);

/** Whether tweaks changed anything a running page can't be told about: a style="" or a fill. */
export const needsReload = (before: string, after: string) => before.replace(STYLE, '') !== after.replace(STYLE, '');
