/* The head of a chat: what you first asked, large, on the colour its tile had on the desk.
 * A long message stays text to read, so it is never one (wordCount). */
import { COLOURS, colourOf } from './colours';
import { DeskArt } from './DeskArt';
import { seedOf, TileSkin } from '../liquid/Skin';
import type { HiddenSpan } from '@primnox/ui';
import { HiddenWords } from '../HiddenWords';

/** How a message is set: 'few' words large, 'some' smaller, 'many' as plain text. */
export const wordCount = (text: string): 'few' | 'some' | 'many' =>
  text.length <= 70 && !text.includes('\n') ? 'few' : text.length <= 180 && text.split('\n').length <= 3 ? 'some' : 'many';

const HIDDEN = { position: 'absolute', width: 1, height: 1, margin: -1, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap' } as const;

/** `titled`: the words are the thing's name, not something you said (a Code session whose first
 *  request is too long to be its head), so they are not read out as yours. */
export function Cover({ id, text, titled = false, hidden }: { id: string; text: string; titled?: boolean; hidden?: readonly HiddenSpan[] }) {
  return (
    <div data-jump={titled ? undefined : 'prompt'} className="pnx-cover" data-words={wordCount(text)} style={{ backgroundColor: colourOf(id) }}>
      <TileSkin colour={colourOf(id)} seed={seedOf(id)} />
      <DeskArt seed={id} drawn={(COLOURS as readonly string[]).indexOf(colourOf(id))} />
      {!titled && <span style={HIDDEN}>You:</span>}
      <span className="pnx-cover-words" dir="auto"><HiddenWords text={text} hidden={hidden} /></span>
    </div>
  );
}
