/* What "New" offers. A kind is listed here once it can be worked on, not before. */
import type { ReactElement } from 'react';
import { PnxBoard, PnxChart, PnxDocument, PnxPalette, PnxSlides, PnxTable } from '@primnox/ui';
import type { ArtifactKind } from '../../lib/crs';
import { blankCanvas } from '../../lib/canvas';
import { blankSlides } from '../../lib/slideLayouts';
import { BLANK_DATA } from './DataStart';
import { BLANK_SHEET } from '../../lib/sheetDoc';

export type NewFile = { label: string; kind: ArtifactKind; /** Whose colour it takes. */ look: string; icon: ReactElement; content: string; /** What to call it, when it has a name already. */ title?: string; /** Something to say once it is open. */ left?: string };

export const NEW_FILES: NewFile[] = [
  { label: 'Docs', kind: 'markdown', look: 'markdown', icon: <PnxDocument />, content: '' },
  { label: 'Slides', kind: 'slides', look: 'slides', icon: <PnxSlides />, content: blankSlides() },
  { label: 'Design', kind: 'design', look: 'design', icon: <PnxPalette />, content: blankCanvas({ theme: 'Paper' }) },
  { label: 'Sheets', kind: 'sheet', look: 'sheet', icon: <PnxTable />, content: BLANK_SHEET },
  { label: 'Data', kind: 'html', look: 'data', icon: <PnxChart />, content: BLANK_DATA },
  { label: 'Whiteboard', kind: 'board', look: 'board', icon: <PnxBoard />, content: blankCanvas() },
];

/** A spreadsheet from the computer, as a file to start. Rejects with a sentence. */
export async function fromComputer(f: File): Promise<NewFile> {
  const { openSheet } = await import('../../lib/openFile');
  const made = await openSheet(f.name, new Uint8Array(await f.arrayBuffer()));
  return { label: 'Sheets', kind: 'sheet', look: 'sheet', icon: <PnxTable />, ...made };
}
export const SHEET_FILES = '.xlsx,.xlsm,.csv,.tsv';

/** "Untitled", or "Untitled 2" when there is one already. */
export function freshName(taken: string[]): string {
  if (!taken.includes('Untitled')) return 'Untitled';
  let n = 2;
  while (taken.includes(`Untitled ${n}`)) n++;
  return `Untitled ${n}`;
}
