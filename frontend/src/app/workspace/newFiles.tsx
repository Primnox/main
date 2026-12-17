/* What "New" offers. A kind is listed here once it can be worked on, not before. */
import type { ReactElement } from 'react';
import { PnxDocument } from '@primnox/ui';
import type { ArtifactKind } from '../../lib/crs';

export type NewFile = { label: string; kind: ArtifactKind; /** Whose colour it takes. */ look: string; icon: ReactElement; content: string };

export const NEW_FILES: NewFile[] = [
  { label: 'Docs', kind: 'markdown', look: 'markdown', icon: <PnxDocument />, content: '' },
];

/** "Untitled", or "Untitled 2" when there is one already. */
export function freshName(taken: string[]): string {
  if (!taken.includes('Untitled')) return 'Untitled';
  let n = 2;
  while (taken.includes(`Untitled ${n}`)) n++;
  return `Untitled ${n}`;
}
