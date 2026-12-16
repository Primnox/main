import { useEffect, useState } from 'react';
import { api } from '../lib/crs';

/* The person's own "/" commands: a name and the words it puts in the message box.
 * One setting (chat.commands), a JSON list, so it is kept, encrypted and synced the
 * way every other setting is, on the desktop and on the web alike.
 *
 * Choosing one fills the box; it never sends. So a command can end mid-sentence
 * ("Reply to this email politely: ") and the person finishes it. */
export type MyCommand = { name: string; text: string };

export const COMMANDS_KEY = 'chat.commands';
export const NAME_MAX = 24;
export const TEXT_MAX = 2000;
export const COUNT_MAX = 30;

export function parseCommands(raw: unknown): MyCommand[] {
  if (typeof raw !== 'string' || !raw.trim()) return [];
  try {
    const rows = JSON.parse(raw) as unknown;
    if (!Array.isArray(rows)) return [];
    return rows
      .filter((r): r is MyCommand => !!r && typeof r.name === 'string' && typeof r.text === 'string' && !!r.name && !!r.text)
      .slice(0, COUNT_MAX)
      .map((r) => ({ name: r.name.slice(0, NAME_MAX), text: r.text.slice(0, TEXT_MAX) }));
  } catch {
    return [];
  }
}

/** A name that can be typed after "/": no spaces, since a space ends the command. */
export const tidyName = (name: string) =>
  name.toLowerCase().replace(/^\/+/, '').trim().replace(/\s+/g, '-').replace(/[^\p{L}\p{M}\p{N}_-]/gu, '').slice(0, NAME_MAX);

/** Why this command can't be saved, or null. `was` is the name it had, when changing one. */
export function commandProblem(list: MyCommand[], next: MyCommand, taken: string[], was?: string): string | null {
  const name = tidyName(next.name);
  if (!name) return 'Give it a name, using letters or numbers.';
  if (!next.text.trim()) return 'Write what it should put in the message box.';
  if (name !== was && taken.some((t) => t.toLowerCase() === name)) return `Primnox already has a /${name} command. Choose another name.`;
  if (name !== was && list.some((c) => c.name === name)) return `You already have a /${name} command. Choose another name.`;
  if (!was && list.length >= COUNT_MAX) return `You can keep ${COUNT_MAX} commands. Delete one to add another.`;
  return null;
}

export function withCommand(list: MyCommand[], next: MyCommand, was?: string): MyCommand[] {
  const row = { name: tidyName(next.name), text: next.text.replace(/\s+$/, (end) => (end.includes('\n') ? '' : end.slice(0, 1))) };
  return was ? list.map((c) => (c.name === was ? row : c)) : [...list, row];
}

const CHANGED = 'primnox:commands';

/** Read from settings, and kept in step with a change made anywhere in the window. */
export function useMyCommands() {
  const [list, setList] = useState<MyCommand[]>([]);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    let live = true;
    const read = () =>
      api.settings()
        .then((r) => live && setList(parseCommands(r?.stored?.[COMMANDS_KEY])))
        .catch(() => undefined)
        .finally(() => live && setLoaded(true));
    void read();
    const onChanged = (e: Event) => setList((e as CustomEvent<MyCommand[]>).detail);
    window.addEventListener(CHANGED, onChanged);
    return () => {
      live = false;
      window.removeEventListener(CHANGED, onChanged);
    };
  }, []);
  /* Given as a change, and made to the list as it is now: another window or device may
     have added one since this screen read it, and saving the old list dropped it. */
  const save = async (change: (now: MyCommand[]) => MyCommand[]) => {
    const next = change(parseCommands((await api.settings())?.stored?.[COMMANDS_KEY]));
    const r = await api.writeSettings({ [COMMANDS_KEY]: next.length ? JSON.stringify(next) : '' });
    const why = r?.rejected?.[COMMANDS_KEY];
    if (why) throw new Error(`Your commands weren’t saved: ${why}.`);
    window.dispatchEvent(new CustomEvent(CHANGED, { detail: next }));
  };
  return { list, loaded, save };
}
