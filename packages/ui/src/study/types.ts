/* The lesson the renderer plays, exactly as the backend sends it
 * (backend/primnox2/study/service.py: `beat_payload` and `assemble`). Frames carry
 * finished coordinates: the renderer draws them and glides objects between
 * frames by id; it never lays anything out itself. */

export type StudyStyle = 'whiteboard' | 'clean';

export interface StudyObject {
  id: string;
  shape: string;
  x: number;
  y: number;
  w: number;
  h: number;
  text: string;
  kind: 'engine' | 'library' | string;
  /* What the engine knows beyond the label: a tree node's balance ("+2"),
     a graph node's visit order. Drawn beside the object. */
  badge?: string;
  tone?: 'alert' | 'visited' | 'frontier' | 'off' | '' | string;
  /* Maths only: the line as LaTeX, typeset by KaTeX (text keeps the readable
     form), and a plot's grid, axes or curve as SVG path data in the object's
     own coordinates. */
  tex?: string;
  path?: string;
  /* A freehand sketch only: the model's own pen strokes and handwritten words,
     in a 0..100 box that fills the object (w and h are equal). Cleaned by the
     backend and again by the renderer (sketch.ts); text is its description. */
  sketch?: StudySketch;
}

export interface StudySketchWord {
  text: string;
  /* The centre of the word, in the sketch's 0..100 box. */
  x: number;
  y: number;
  size?: 'small' | 'normal' | 'big' | string;
}

export interface StudySketch {
  /* SVG path data, commands M L Q C Z only. */
  strokes: string[];
  words: StudySketchWord[];
}

export interface StudyLink {
  src: string;
  dst: string;
  label: string;
  kind: 'edge' | 'connect' | string;
  directed?: boolean;
  /* "now": the arrow this step added (a diagram's newest, a sequence's latest message).
     "off": from or to a part taken out in Simulate. */
  tone?: string;
}

export interface StudyFrame {
  objects: StudyObject[];
  links: StudyLink[];
  highlight: string[];
  width: number;
  height: number;
  /* The engine step this frame shows ("insert", "rotate_right", ...). */
  kind?: string;
}

export interface StudyChoice {
  text: string;
  expect: Record<string, unknown> | null;
}

export interface StudyPredict {
  question: string;
  choices: StudyChoice[];
  answer: number;
}

export interface StudySource {
  asset_id: string;
  page: number;
  quote: string;
}

export interface StudyBeat {
  say: string;
  steps: number[] | null;
  predict: StudyPredict | null;
  sources: StudySource[];
}

export interface StudyLessonBeat {
  index: number;
  beat: StudyBeat;
  frames: StudyFrame[];
  /* Snake case on purpose: this is the backend's wire shape as it arrives
     (service.beat_payload), not a converted copy, so there is one shape. */
  duration_s: number;
  step_offsets: number[];
}

/* A page of a course's material the lesson was given to quote
   (study/material.py): what lets a citation say which document it is from. */
export interface StudyMaterialPage {
  asset_id: string;
  page: number;
  name: string;
  unit: 'page' | 'slide' | 'part';
  text: string;
}

export interface StudyLesson {
  title: string;
  level: string;
  engine: { name: string } | null;
  beats: StudyLessonBeat[];
  /* Absent on a lesson outside a course, or saved before courses had material. */
  material?: StudyMaterialPage[];
}
