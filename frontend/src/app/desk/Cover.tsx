/* The head of a chat: what you first asked, large, on the colour its tile had on the desk.
 * A long message stays text to read, so it is never one (wordCount). */
import { COLOURS, colourOf } from './colours';
import { DeskArt } from './DeskArt';

/** How a message is set: 'few' words large, 'some' smaller, 'many' as plain text. */
export const wordCount = (text: string): 'few' | 'some' | 'many' =>
  text.length <= 70 && !text.includes('\n') ? 'few' : text.length <= 180 && text.split('\n').length <= 3 ? 'some' : 'many';

const HIDDEN = { position: 'absolute', width: 1, height: 1, margin: -1, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap' } as const;

export function Cover({ id, text }: { id: string; text: string }) {
  return (
    <div data-jump="prompt" className="pnx-cover" data-words={wordCount(text)} style={{ backgroundColor: colourOf(id) }}>
      <DeskArt seed={id} drawn={(COLOURS as readonly string[]).indexOf(colourOf(id))} />
      <span style={HIDDEN}>You:</span>
      <span className="pnx-cover-words" dir="auto">{text}</span>
    </div>
  );
}
