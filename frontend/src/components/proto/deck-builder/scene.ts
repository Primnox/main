/* The scene: what one slide IS once the layout engine has placed it.
 *
 * Every output draws this and nothing else — the PPTX, the PDF and this
 * preview — so a box is in the same place in all three. Units are points on
 * a 960 x 540 canvas (13.333in x 7.5in, PowerPoint's 16:9), the same numbers
 * python-pptx and reportlab are given. The preview scales them to its width.
 *
 * Everything a box can carry maps onto both backends: ellipses, strokes,
 * opacity (python-pptx via an alpha on the fill, reportlab's setFillAlpha),
 * letter-spacing and upper-casing. Nothing here exists only in CSS.
 */
export const CANVAS = { w: 960, h: 540 } as const;

export type BoxKind = 'title' | 'text' | 'bullets' | 'metric' | 'shape';

export interface SceneBox {
  id: string;
  kind: BoxKind;
  x: number;
  y: number;
  w: number;
  h: number;
  text?: string;
  lines?: string[];
  size: number;
  weight?: 400 | 600;
  color: string;
  fill?: string;
  stroke?: string;
  strokeWidth?: number;
  shape?: 'rect' | 'ellipse';
  radius?: number;
  opacity?: number;
  font: 'display' | 'body';
  align?: 'left' | 'right' | 'center';
  lineHeight?: number;
  tracking?: number;          // em
  upper?: boolean;
  marker?: string;            // bullet colour
  // Deck furniture (footer, page number): present from the start of the
  // slide, never animated — the cursor only builds what the model wrote.
  chrome?: boolean;
}

export interface SceneSlide {
  index: number;
  layout: string;
  title: string;
  bg: string;
  boxes: SceneBox[];
}

export interface Finding {
  boxId: string;
  check: 'overflow' | 'overlap' | 'contrast' | 'too-many-bullets';
  detail: string;
}

export interface DeckTheme {
  name: string;
  bg: string;
  text: string;
  muted: string;
  primary: string;
  accent: string;
  surface: string;
  line: string;
  /* Text on a primary-coloured block. Not always `bg`: it is whichever of
     the two ends of the palette clears 4.5:1 on `primary`. */
  onPrimary: string;
}

/* doc_themes.THEMES, transcribed with surfaces() applied. */
export const THEMES: Record<'paper' | 'midnight', DeckTheme> = {
  paper: {
    name: 'paper',
    bg: '#F6F4EF', text: '#100F0E', muted: '#6B6862',
    primary: '#4B3FBF', accent: '#B8501F', surface: '#E9E7E3', line: '#D1CFCB',
    onPrimary: '#F6F4EF',
  },
  midnight: {
    name: 'midnight',
    bg: '#060A1A', text: '#E7EAF7', muted: '#878CA1',
    primary: '#6EA8FF', accent: '#FF7AB8', surface: '#121626', line: '#2A2E3D',
    onPrimary: '#060A1A',
  },
};

export const SLIDE_FONTS = {
  display: "'Bahnschrift SemiBold', Bahnschrift, 'Segoe UI', sans-serif",
  body: "'Segoe UI', sans-serif",
} as const;
