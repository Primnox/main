/* What the calendar asked by itself (backend agenda/doing.py) carries a note for the model: "(Scheduled for Wednesday
 * 23 December, 08:00. Do it now.)". The person reads the words, and the time small beside them. */
const NOTE = /\n\n\(Scheduled for ([^()\n]+)\. Do it now\.\)$/;

export function byItself(text: string): { words: string; when: string | null } {
  const m = NOTE.exec(text);
  return m ? { words: text.slice(0, m.index), when: m[1] } : { words: text, when: null };
}
