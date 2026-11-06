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
import { useContext } from 'react';
import type { CSSProperties } from 'react';
import { ThemeModeContext } from '../lib/theme-mode';

const DARK = {
  canvas: '#0F0F12',
  dot: '#24242B',
  card: '#17171C',
  cardBorder: '#26262D',
  cardShadow: '0 18px 40px rgba(0,0,0,.5)',
  text: '#F2F2F5',
  text2: '#C8C8D0',
  text3: '#8A8A96',
  raised: '#1D1D23',
  chip: '#22222A',
  rule: '#22222A',
  line: '#2C2C34',
  nodeLine: '#3A3A44',
  focusBorder: '#3A3D5C',
  opt: '#1B1B21',
  optOn: '#1E1F2C',
  brand: '#8E95E1',
  onBrand: '#0B0B0D',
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
  input: '#111114',
  askBorder: '#2E2F40',
  askShadow: '0 24px 60px rgba(0,0,0,.6)',
  toolOn: '#26262D',
  checkBg: '#2D2E42',
  checkInk: '#B1B4EB',
  minimap: '#111114',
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
  homeCard: '#17171C',
  homeBorder: '#23232A',
  continueBorder: '#2E2F40',
  miniCanvas: '#111115',
  miniDot: '#25252C',
  barRest: '#4F527B',
  track: '#26262D',
  // The Atlas and You boards: the page behind a screen's header, the side
  // panel, the concept map's grid and lines, and a concept's state fills.
  page: '#0B0B0D',
  headRule: '#1A1A1F',
  panel: '#121216',
  well: '#131317',
  mapDot: '#1E1E25',
  mapGlow: 'rgba(142,149,225,.06)',
  zone: '#24242C',
  zoneText: '#55555F',
  edge: '#2F3040',
  labelBg: 'rgba(15,15,18,.8)',
  amberSoft: '#2A2213',
  learnFill: '#1D1E2B',
  missCell: '#3A1C1B',
  onAlert: '#1A0D0C',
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
  page: '#EBEBF0',
  headRule: '#E2E2E8',
  panel: '#FAFAFC',
  well: '#F0F0F4',
  mapDot: '#D8D8DF',
  mapGlow: 'rgba(91,98,196,.06)',
  zone: '#D9D9E0',
  zoneText: '#8A8A96',
  edge: '#C5C8D8',
  labelBg: 'rgba(244,244,247,.85)',
  amberSoft: '#FBF1DC',
  learnFill: '#EEF0FC',
  missCell: '#FBE3E1',
  onAlert: '#FFFFFF',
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

export const STUDY_FONT = "'Segoe UI Variable Text', 'Segoe UI', Geist, system-ui, sans-serif";
export const STUDY_MONO = "'Geist Mono', ui-monospace, 'Cascadia Mono', monospace";

const cssName = (key: string) => `--st-${key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`;

/* `v('alertSoft')` -> `var(--st-alert-soft)`, for makeStyles. */
export const v = (key: keyof Palette) => `var(${cssName(key)})`;

export function studyVars(mode: 'light' | 'dark'): CSSProperties {
  const palette = mode === 'light' ? LIGHT : DARK;
  const out: Record<string, string> = {};
  for (const [k, value] of Object.entries(palette)) out[cssName(k)] = value;
  return out as CSSProperties;
}

/* The variables for the current app theme. Outside a PrimnoxFluentProvider
   (a bare test, a preview) the canvas is dark, as the board is. */
export function useStudyVars(): CSSProperties {
  const mode = useContext(ThemeModeContext)?.effectiveMode ?? 'dark';
  return studyVars(mode === 'light' ? 'light' : 'dark');
}
