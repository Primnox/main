/* Every keyboard shortcut Primnox has, in one place (tracker 6.4). The list is
 * what the code does, not a wish list: each entry names where it is handled,
 * so a shortcut that changes there is changed here. Keys are written for
 * Windows and Linux; keysFor() turns Ctrl and Alt into ⌘ and ⌥ on a Mac.
 */

import { IS_WEB } from '../lib/platform';

export type Shortcut = { keys: string[][]; what: string; where: string; /** Changeable: shortcutPrefs.ts holds its keys. */ id?: import('./shortcutPrefs').ShortcutAction };
export type ShortcutGroup = { title: string; items: Shortcut[] };

export const SHORTCUTS: ShortcutGroup[] = [
  {
    title: 'Anywhere',
    items: [
      { keys: [['Ctrl', 'K']], what: 'Search everything', where: 'App.tsx', id: 'search' },
      { keys: [['Ctrl', 'Shift', 'O']], what: 'New chat', where: 'App.tsx', id: 'newChat' },
      { keys: [['Ctrl', 'B']], what: 'Show or hide the sidebar', where: 'App.tsx', id: 'sidebar' },
      { keys: [['Ctrl', ',']], what: 'Open Settings', where: 'App.tsx', id: 'settings' },
      { keys: [['Ctrl', 'Shift', 'C']], what: 'Copy the last reply', where: 'App.tsx', id: 'copyLast' },
      { keys: [['Ctrl', '/'], ['?']], what: 'This list of shortcuts', where: 'App.tsx' },
      { keys: [['Esc']], what: 'Close a menu, a dialog or the side panel', where: 'App.tsx' },
    ],
  },
  {
    title: 'Writing a message',
    items: [
      { keys: [['Enter']], what: 'Send', where: 'ChatView.tsx, CodeComposer.tsx' },
      { keys: [['Shift', 'Enter']], what: 'New line', where: 'ChatView.tsx, CodeComposer.tsx' },
      { keys: [['Ctrl', 'Enter']], what: 'While a reply is running: stop it and send this now', where: 'ChatView.tsx' },
      { keys: [['↑'], ['Ctrl', '↑']], what: 'Bring back your last message, in an empty box', where: 'promptRecall.ts' },
      { keys: [['/']], what: 'Commands', where: 'ChatView.tsx, CodeComposer.tsx' },
      { keys: [['@']], what: 'Mention a file (Code)', where: 'CodeComposer.tsx' },
      { keys: [['Shift', 'Tab']], what: 'Switch how much Code asks before acting', where: 'CodeComposer.tsx' },
      { keys: [['Esc']], what: 'Stop Code while it works', where: 'CodeComposer.tsx' },
      { keys: [['Esc', 'Esc']], what: 'Clear the box; in an empty box, undo file changes (Code)', where: 'CodeComposer.tsx' },
    ],
  },
  {
    title: 'Reading a conversation',
    items: [
      { keys: [['Ctrl', 'F']], what: 'Find in this conversation (Enter next, Shift+Enter previous)', where: 'findInTranscript.tsx' },
      { keys: [['Alt', '↑'], ['Alt', '↓']], what: 'Your previous / next message', where: 'transcriptJump.ts' },
      { keys: [['Alt', 'Shift', '↑'], ['Alt', 'Shift', '↓']], what: 'Previous / next tool step', where: 'transcriptJump.ts' },
      { keys: [['Alt', 'E']], what: 'The latest error, then the one before', where: 'transcriptJump.ts' },
      { keys: [['1–9']], what: 'Pick an answer when Primnox asks a question', where: 'FluentTurnBlocks.tsx' },
      { keys: [['←'], ['→']], what: 'Previous / next file in the file viewer', where: 'FilePreviewDialog.tsx' },
    ],
  },
  {
    title: 'Code',
    items: [
      { keys: [['Ctrl', 'P']], what: 'Find a file', where: 'CodeView.tsx' },
      { keys: [['Ctrl', '`']], what: 'Show or hide the terminal', where: 'CodeView.tsx' },
      { keys: [['Ctrl', 'Shift', 'D']], what: 'Show or hide the changes', where: 'CodeView.tsx' },
      { keys: [['Ctrl', 'Shift', 'B']], what: 'Show or hide the browser', where: 'CodeView.tsx' },
      { keys: [['Ctrl', '\\']], what: 'Close the open panes', where: 'CodeView.tsx' },
      { keys: [['Ctrl', 'Shift', 'M']], what: 'Choose how much Code asks first', where: 'CodeView.tsx' },
      { keys: [['Ctrl', 'Shift', 'I']], what: 'Choose the model', where: 'CodeView.tsx' },
      { keys: [['Ctrl', 'Shift', 'E']], what: 'Choose the effort', where: 'CodeView.tsx' },
      { keys: [['Ctrl', 'Enter']], what: 'Commit, in the commit message box', where: 'SessionPanes.tsx' },
    ],
  },
  {
    title: 'Notes',
    items: [{ keys: [['Ctrl', 'S']], what: 'Save the note', where: 'NotesView.tsx' }],
  },
];

/* Does this keydown mean `ch` (a letter or one of , / ` \)? On a Latin layout
 * the key itself says so, which also keeps Dvorak and other remaps working.
 * On a layout whose keys are not Latin (Russian, Greek, Arabic, Hebrew, Thai)
 * Ctrl+K would never match, so there the physical key is used instead. */
const CODES: Record<string, string> = { ',': 'Comma', '/': 'Slash', '`': 'Backquote', '\\': 'Backslash' };
export function pressed(e: { key: string; code?: string }, ch: string): boolean {
  if (e.key.toLowerCase() === ch.toLowerCase()) return true;
  const isLetter = /^[a-z]$/i.test(ch);
  const code = CODES[ch] ?? (isLetter ? `Key${ch.toUpperCase()}` : undefined);
  if (code === undefined || e.code !== code) return false;
  // A Latin letter typed there is the person's own layout speaking (Dvorak's
  // K position types "t"): trust it. Anything else, a non-Latin letter or the
  // punctuation a Russian "/" key types, is a layout that cannot say "k" at all.
  return !/^[a-z]$/i.test(e.key);
}

export const isMac = (platform = typeof navigator !== 'undefined' ? navigator.platform || navigator.userAgent : '') =>
  /Mac|iPhone|iPad/i.test(platform);

const MAC: Record<string, string> = { Ctrl: '⌘', Alt: '⌥', Shift: '⇧', Enter: '↩', Esc: 'esc' };

export function keysFor(keys: string[], mac = isMac()): string[] {
  return mac ? keys.map((k) => MAC[k] ?? k) : keys;
}

/** A combination as one hint for a tooltip or menu: "Ctrl+P" here, "⌘P" on
 *  a Mac (Mac writes them run together). */
export function keyHint(keys: string[], mac = isMac()): string {
  return keysFor(keys, mac).join(mac ? '' : '+');
}

/** The shortcuts whose words or keys contain the query. */
/** Primnox Web has no Code, no notes and no tools to step through. */
export const WEB_SHORTCUTS: ShortcutGroup[] = SHORTCUTS.filter((g) => g.title !== 'Code' && g.title !== 'Notes').map((g) => ({
  ...g,
  items: g.items.filter((i) => !/\bCode\b|tool step|asks a question/.test(i.what)),
}));

export function filterShortcuts(q: string, groups = IS_WEB ? WEB_SHORTCUTS : SHORTCUTS): ShortcutGroup[] {
  const needle = q.trim().toLowerCase();
  if (!needle) return groups;
  return groups
    .map((g) => ({
      ...g,
      items: g.items.filter((s) =>
        `${g.title} ${s.what} ${s.keys.map((k) => k.join('+')).join(' ')}`.toLowerCase().includes(needle),
      ),
    }))
    .filter((g) => g.items.length);
}

/** Ctrl+/ from anywhere, or ? when not typing. */
export function opensShortcuts(e: { key: string; code?: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; target: EventTarget | null }): boolean {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && pressed(e, '/')) return true;
  if (e.key !== '?' || e.ctrlKey || e.metaKey || e.altKey) return false;
  const t = e.target as HTMLElement | null;
  return !(t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.closest?.('.xterm')));
}
