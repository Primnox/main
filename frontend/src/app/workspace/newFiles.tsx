/* What "New" offers. A kind is listed here once it can be worked on, not before. */
import type { ReactElement } from 'react';
import { PnxBoard, PnxChart, PnxDocument, PnxPalette, PnxSlides, PnxTable } from '@primnox/ui';
import type { ArtifactKind } from '../../lib/crs';
import { blankCanvas } from '../../lib/canvas';
import { blankSlides } from '../../lib/slideLayouts';
import { BLANK_DATA } from './DataStart';
import { BLANK_SHEET } from '../../lib/sheetDoc';

export type NewFile = { label: string; kind: ArtifactKind; /** Whose colour it takes. */ look: string; icon: ReactElement; content: string };

export const NEW_FILES: NewFile[] = [
  { label: 'Docs', kind: 'markdown', look: 'markdown', icon: <PnxDocument />, content: '' },
  { label: 'Slides', kind: 'slides', look: 'slides', icon: <PnxSlides />, content: blankSlides() },
  { label: 'Design', kind: 'design', look: 'design', icon: <PnxPalette />, content: blankCanvas({ theme: 'Paper' }) },
  { label: 'Sheets', kind: 'sheet', look: 'sheet', icon: <PnxTable />, content: BLANK_SHEET },
  { label: 'Data', kind: 'html', look: 'data', icon: <PnxChart />, content: BLANK_DATA },
  { label: 'Whiteboard', kind: 'board', look: 'board', icon: <PnxBoard />, content: blankCanvas() },
];

/** "Untitled", or "Untitled 2" when there is one already. */
export function freshName(taken: string[]): string {
  if (!taken.includes('Untitled')) return 'Untitled';
  let n = 2;
  while (taken.includes(`Untitled ${n}`)) n++;
  return `Untitled ${n}`;
}
