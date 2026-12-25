/* The drawing on a project's tile, and on its head when it is open: the same one in both. */
import { memo } from 'react';
import { PnxList, PnxMemory } from '@primnox/ui';
import { COLOURS } from '../desk/colours';
import { DeskArt } from '../desk/DeskArt';
import { Motif } from '../desk/Motif';
import { Scene } from '../desk/Scene';
import { drawingFor, isPlace, marksOf, type Folder } from './project';

export const ProjectArt = memo(function ProjectArt({ id, drawn, colour }: { id: string; drawn: ReturnType<typeof drawingFor>; colour: string }) {
  return (
    <span className="pnx-project-art" data-drawn={drawn ?? 'pattern'} aria-hidden="true">
      {!drawn ? <DeskArt seed={id} drawn={(COLOURS as readonly string[]).indexOf(colour)} className="" /> : isPlace(drawn) ? <Scene name={drawn} /> : <Motif name={drawn} />}
    </span>
  );
});

/** What is set about it that isn't seen in its chats. */
export function Marks({ project }: { project: Folder }) {
  const marks = marksOf(project);
  if (!marks.length) return null;
  return (
    <span className="pnx-project-marks">
      {marks.map((m) => (
        <span key={m} data-off={m === 'Memory off' || undefined}>
          {m === 'Memory off' ? <PnxMemory fontSize={14} /> : <PnxList fontSize={14} />}
          {m}
        </span>
      ))}
    </span>
  );
}
