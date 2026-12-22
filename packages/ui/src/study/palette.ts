/* The lesson canvas's colours, as CSS custom properties.
 *
 * Dark is the design board's "Lesson canvas" artboard, value for value: the
 * board is the reference, so these are transcribed, not approximated. Most of
 * them are Primnox's own palette (the brand ramp in fluent-theme.ts and its
 * dark neutrals); the rest are the board's tints for alerts, notes and paper.
 * The board has no light artboard, so light is derived to keep the same roles
 * and contrast: surfaces lift by shade, brand marks the current thing, red
 * marks what is wrong.
 *
 * Set once at a canvas root with `studyVars(mode)`; every study component
 * reads `var(--st-…)`, so a theme switch is one style change, not a re-render
 * of every class.
 */
import { useContext, useMemo } from 'react';
import type { CSSProperties } from 'react';
import { ThemeModeContext } from '../lib/theme-mode';
import { PaletteContext } from '../lib/palette';
import { DEFAULT_PALETTE, getPalette, type PaletteName } from '../lib/palettes';

const DARK = {
  canvas: 'var(--colorNeutralBackground3, #000000)', // follows the chosen background
  dot: '#252525',
  card: '#171717',
  cardBorder: '#272727',
  cardShadow: '0 18px 40px rgba(0,0,0,.5)',
  text: '#F2F2F2',
  text2: '#C9C9C9',
  text3: '#8B8B8B',
  raised: '#1D1D1D',
  chip: '#232323',
  rule: '#232323',
  line: '#2D2D2D',
  nodeLine: '#3B3B3B',
  focusBorder: '#3F3F3F',
  opt: '#1B1B1B',
  optOn: '#202020',
  brand: '#8E95E1',
  onBrand: '#0B0B0B',
  brandSoft: '#222331',
  brandChip: '#1A1B26',
  brandText: '#A0A4E6',
  brandText2: '#C2C4EF',
  brandLine: '#5B5F8F',
  alert: '#E5736B',
  alertSoft: '#2A1717',
  alertText: '#F2B8B3',
  alertGlow: 'rgba(229,115,107,.12)',
  amber: '#E8B44A',
  // Lines of a chart after the first, which is `brand`. Checked together on the
  // card: told apart with every common colour blindness, 3:1 against it.
  series2: '#C4831F',
  series3: '#2F9C86',
  input: '#111111',
  askBorder: '#303030',
  askShadow: '0 24px 60px rgba(0,0,0,.6)',
  toolOn: '#272727',
  checkBg: '#2D2E42',
  checkInk: '#B1B4EB',
  minimap: '#111111',
  paper: '#F1EEE6',
  paperInk: '#1E1E22',
  paperMeta: '#6B6B73',
  paperMark: '#DCDDF6',
  paperMarkLine: '#737AB8',
  paperLink: '#4F527B',
  sticky: '#F2D58A',
  stickyInk: '#2A2410',
  // The Study home's card art: one tint per family of topic.
  artBrand: '#15161F',
  artBrandInk: '#5B5F8F',
  artAmber: '#1C1810',
  artAmberInk: '#B08A3E',
  artTeal: '#111A18',
  artTealInk: '#3E8C7E',
  homeCard: '#171717',
  homeBorder: '#242424',
  continueBorder: '#303030',
  miniCanvas: '#111111',
  miniDot: '#262626',
  barRest: '#4F527B',
  track: '#272727',
} as const;

type Palette = { [K in keyof typeof DARK]: string };

const LIGHT: Palette = {
  canvas: '#F4F4F7',
  dot: '#D8D8DF',
  card: '#FFFFFF',
  cardBorder: '#E2E2E8',
  cardShadow: '0 12px 30px rgba(20,20,40,.10)',
  text: '#1B1B22',
  text2: '#45454F',
  text3: '#6A6A75',
  raised: '#EFEFF3',
  chip: '#ECECF1',
  rule: '#EBEBF0',
  line: '#D9D9E0',
  nodeLine: '#B5B5C0',
  focusBorder: '#C5C8EF',
  opt: '#FAFAFC',
  optOn: '#EEF0FC',
  brand: '#5B62C4',
  onBrand: '#FFFFFF',
  brandSoft: '#E7E8FA',
  brandChip: '#EEEFFC',
  brandText: '#4A50AE',
  brandText2: '#3D428F',
  brandLine: '#9BA0E3',
  alert: '#C2453F',
  alertSoft: '#FCEBEA',
  alertText: '#9B2E29',
  alertGlow: 'rgba(194,69,63,.12)',
  amber: '#B7791F',
  series2: '#C77D0A',
  series3: '#168A6E',
  input: '#FFFFFF',
  askBorder: '#D4D6EE',
  askShadow: '0 16px 40px rgba(20,20,40,.14)',
  toolOn: '#E6E6EC',
  checkBg: '#E3E4F8',
  checkInk: '#4A50AE',
  minimap: '#F0F0F4',
  paper: '#F1EEE6',
  paperInk: '#1E1E22',
  paperMeta: '#6B6B73',
  paperMark: '#DCDDF6',
  paperMarkLine: '#737AB8',
  paperLink: '#4F527B',
  sticky: '#F2D58A',
  stickyInk: '#2A2410',
  artBrand: '#EEF0FA',
  artBrandInk: '#8086CF',
  artAmber: '#FBF4E6',
  artAmberInk: '#B08A3E',
  artTeal: '#E9F4F1',
  artTealInk: '#3E8C7E',
  homeCard: '#FFFFFF',
  homeBorder: '#E2E2E8',
  continueBorder: '#D4D6EE',
  miniCanvas: '#F1F1F5',
  miniDot: '#D8D8DF',
  barRest: '#C5C8EF',
  track: '#E6E6EC',
};

/* The whiteboard is a physical-board metaphor, so it keeps its own ink and
   paper in either app theme. */
export const BOARD = {
  paper: '#F6F4EE',
  grid: '#E9E5DB',
  ink: '#2A2A30',
  inkSoft: '#6B6A70',
  accent: '#4457C8',
  alert: '#C2453F',
  // Dark enough for 4.5:1 on the paper: it colours label text as well as lines.
  note: '#8A5A12',
  card: '#FFFFFF',
} as const;

export const STUDY_FONT = "'DM Sans', 'Segoe UI Variable Text', 'Segoe UI', 'Nirmala UI', system-ui, sans-serif";
export const STUDY_MONO = "'Geist Mono', ui-monospace, 'Cascadia Mono', monospace";
/* The whiteboard's handwriting. Patrick Hand ships with the app (OFL,
   @fontsource/patrick-hand, imported by StudyView) so labels look handwritten
   offline on every machine; the rest are fallbacks if it fails to load. */
export const STUDY_HAND = "'Patrick Hand', 'Segoe Print', 'Bradley Hand', 'Chalkboard SE', 'Comic Neue', cursive";

const cssName = (key: string) => `--st-${key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`;

/* `v('alertSoft')` -> `var(--st-alert-soft)`, for makeStyles. */
export const v = (key: keyof Palette) => `var(${cssName(key)})`;

/* The brand roles above are Lavender's, transcribed from the board. For the
 * other palettes the same roles are taken from that palette's ramp, at the
 * step each Lavender value sits on (or between, mixed toward the canvas or
 * white for the faint tints). Everything that is not brand — alerts, amber,
 * paper, the board — stays as it is. Lavender itself is not recomputed, so it
 * is exactly the board. */
const mix = (a: string, b: string, t: number) => {
  const ca = [1, 3, 5].map((i) => parseInt(a.slice(i, i + 2), 16));
  const cb = [1, 3, 5].map((i) => parseInt(b.slice(i, i + 2), 16));
  return `#${ca.map((x, i) => Math.round(x + (cb[i] - x) * t).toString(16).padStart(2, '0')).join('')}`;
};

function brandRoles(name: PaletteName, mode: 'light' | 'dark'): Partial<Palette> {
  const r = getPalette(name).ramp;
  if (mode === 'dark') {
    return {
      brand: r[120],
      brandText: r[130],
      brandText2: r[150],
      brandLine: r[80],
      brandSoft: r[30],
      brandChip: mix(r[20], r[30], 0.5),
      optOn: mix(r[20], r[40], 0.5),
      focusBorder: mix(r[40], r[60], 0.5),
      askBorder: r[40],
      continueBorder: r[40],
      checkBg: r[40],
      checkInk: r[140],
      paperMarkLine: r[100],
      paperLink: r[70],
      artBrand: mix(r[10], r[20], 0.6),
      artBrandInk: r[80],
      barRest: r[70],
    };
  }
  return {
    brand: r[80],
    brandText: r[70],
    brandText2: r[60],
    brandLine: r[120],
    brandSoft: mix(r[160], '#FFFFFF', 0.4),
    brandChip: mix(r[160], '#FFFFFF', 0.6),
    optOn: mix(r[160], '#FFFFFF', 0.55),
    focusBorder: r[140],
    askBorder: mix(r[150], '#FFFFFF', 0.4),
    continueBorder: mix(r[150], '#FFFFFF', 0.4),
    checkBg: mix(r[160], '#FFFFFF', 0.3),
    checkInk: r[70],
    paperMark: r[160],
    paperMarkLine: r[100],
    paperLink: r[70],
    artBrand: mix(r[160], '#FFFFFF', 0.6),
    artBrandInk: r[110],
    barRest: r[140],
  };
}

export function studyVars(mode: 'light' | 'dark', paletteName: PaletteName = DEFAULT_PALETTE): CSSProperties {
  const base = mode === 'light' ? LIGHT : DARK;
  const palette = paletteName === DEFAULT_PALETTE ? base : { ...base, ...brandRoles(paletteName, mode) };
  const out: Record<string, string> = {};
  for (const [k, value] of Object.entries(palette)) out[cssName(k)] = value;
  return out as CSSProperties;
}

/* The variables for the current app theme and palette. Outside a
   PrimnoxFluentProvider (a bare test, a preview) the canvas is dark and
   Lavender, as the board is.
   The same object until the theme or palette changes: Study puts it in an
   effect's dependencies, and a new one each render re-ran that effect on
   every render (it hands the title bar up to the app, which re-renders
   Study: a loop). */
export function useStudyVars(): CSSProperties {
  const mode = useContext(ThemeModeContext)?.effectiveMode === 'light' ? 'light' : 'dark';
  const chosen = useContext(PaletteContext);
  const palette = chosen?.palette ?? DEFAULT_PALETTE;
  // `own` is what the tenth palette is made of: another colour, another set.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => studyVars(mode, palette), [mode, palette, chosen?.own]);
}
