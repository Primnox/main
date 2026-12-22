/* A page a reply has just made that breaks as it opens is sent back to be fixed, once, after a
 * few seconds in which the person can say no. It is a message like any other: it shows in the
 * chat and uses the same credit, so it is never sent twice for one answer, never for an older
 * page, and never over words waiting in the box. */
const KEY = 'primnox.fix-pages';
/** Seconds to say no in. */
export const FIX_AFTER = 5;

export const fixesPages = (): boolean => {
  try {
    return localStorage.getItem(KEY) !== 'off';
  } catch {
    return true;
  }
};
export const setFixesPages = (on: boolean): void => {
  try {
    localStorage.setItem(KEY, on ? 'on' : 'off');
  } catch {
    /* private browsing: it lasts as long as the page */
  }
};

const SAID = /^The artifact ".*" \(version \d+\) shows (?:this error|these errors) when it runs:/;

/** Where to look, for the one fault a list of errors can't name: a loop that runs and gets nowhere. */
const LOOP = '\n\nLook first at how time passes in its loop: a clock set back on every frame never reaches the next step.';

export const fixMessage = (title: string, version: number, errors: string[]): string =>
  `The artifact "${title}" (version ${version}) shows ${errors.length === 1 ? 'this error' : 'these errors'} when it runs:\n\n${errors.map((m) => `- ${m}`).join('\n')}${errors.some((m) => /keeps drawing, but nothing/.test(m)) ? LOOP : ''}\n\nPlease fix it.`;

type Turn = { status: string; userText?: string; artifacts?: { id: string; version?: number }[] };

/** Whether the newest answer made this very version, and wasn't itself a fix: if a fix didn't
 *  work, a person should look before more is spent on it. */
export function worthFixing(last: Turn | undefined, id: string, version: number): boolean {
  return !!last && last.status === 'completed' && !SAID.test(last.userText ?? '') && !!last.artifacts?.some((a) => a.id === id && a.version === version);
}
