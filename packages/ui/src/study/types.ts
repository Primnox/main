/* The lesson the renderer plays, as the backend's study service produces it
 * (backend/primnox2/study/service.py, `lesson.beat` events). Frames carry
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
}

export interface StudyLink {
  src: string;
  dst: string;
  label: string;
  kind: 'edge' | 'connect' | string;
}

export interface StudyFrame {
  objects: StudyObject[];
  links: StudyLink[];
  highlight: string[];
  width: number;
  height: number;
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
  durationS: number;
  stepOffsets: number[];
}

export interface StudyLesson {
  title: string;
  level: string;
  engine: { name: string } | null;
  beats: StudyLessonBeat[];
}
