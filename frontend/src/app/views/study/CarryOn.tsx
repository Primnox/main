/* In Poured and Liquid, the lesson to carry on with: a tile of its own colour, its name large, and how far you got as
 * beads. Flat keeps the card in StudyHome.tsx. The words say everything the beads do. */
import { PnxPlay16 } from '@primnox/ui';
import type { LessonSummary } from '../../../lib/crs';
import { colourOf, INK } from '../../desk/colours';
import { Motif } from '../../desk/Motif';
import { seedOf, TileSkin } from '../../liquid/Skin';

/** Joined or marked letters (Hindi, Arabic) come apart, or lose their marks, set as tight as Latin ones. */
const loose = (words: string) => /[\u0590-\u109F]/.test(words);

export function CarryOn({ lesson, kind, onOpen, onNew }: { lesson: LessonSummary; kind: string; onOpen: () => void; onNew: () => void }) {
  const colour = colourOf(`lesson-${lesson.id}`);
  const at = Math.min(lesson.current_step + 1, lesson.beats);
  return (
    <section className="pnx-carry" aria-label="Continue" style={{ backgroundColor: colour, color: INK }}>
      <TileSkin colour={colour} seed={seedOf(lesson.id)} stirs />
      <Motif name="study" className="pnx-carry-art" />
      <p className="pnx-carry-kind">Lesson · {kind}</p>
      <h2 className="pnx-carry-title" dir="auto" title={lesson.title} data-long={lesson.title.length > 48 || undefined} data-loose={loose(lesson.title) || undefined}>{lesson.title}</h2>
      <p className="pnx-carry-line">
        You stopped at step {at} of {lesson.beats}{lesson.waiting_at_prediction ? ', just before a prediction.' : '.'}
      </p>
      <div className="pnx-carry-do">
        <button type="button" data-first="" onClick={onOpen}><PnxPlay16 aria-hidden="true" />Carry on</button>
        <button type="button" onClick={onNew}>Start a new lesson</button>
      </div>
      <div className="pnx-carry-beads" aria-hidden="true">
        {Array.from({ length: lesson.beats }, (_, i) => <i key={i} data-done={i < at || undefined} />)}
      </div>
    </section>
  );
}
