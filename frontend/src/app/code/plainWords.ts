/* What Code did, said so that anybody follows it. The owner's words for a session as it was (2026-12-23):
 * "messy, unreadable, a user wouldn't understand what's going on". A request was a column of `Edit
 * src/settings.js +3 −1`, diffs and `exit 0 · 0.2s`; now one line says "Read 2 files, changed 3 and ran the
 * tests", and opens to the steps, each a sentence as well. */

import { toolInfo } from '../settings/toolInfo';
import type { Item, ToolItem } from './codeFold';

const file = (p: unknown) => String(p ?? '').replace(/[\\/]+$/, '').split(/[\\/]/).pop() || '';
const clip = (s: string, n = 48) => (s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s);
const lower = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);
export const listed = (parts: string[]) => (parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}`);

const IRREGULAR: Record<string, string> = {
  run: 'ran', rerun: 'reran', build: 'built', rebuild: 'rebuilt', make: 'made', get: 'got', find: 'found', read: 'read', write: 'wrote', rewrite: 'rewrote',
  set: 'set', put: 'put', see: 'saw', take: 'took', send: 'sent', show: 'showed', bring: 'brought', undo: 'undid', split: 'split', do: 'did', keep: 'kept', give: 'gave',
};
/* Only words known to be verbs: a description can as well begin with a name ("Production build"). */
const REGULAR = new Set(
  ('install check list delete remove add create start restart stop compile commit push pull fetch download update upgrade test lint format verify inspect look search copy move ' +
    'rename clean print open close count compare launch apply generate try convert kill merge stash measure confirm typecheck review reset save clear change edit fix bundle deploy ' +
    'publish upload extract wait watch serve execute validate prepare configure initialise initialize scan render capture ask call load map').split(' '),
);
const DOUBLES = new Set(['stop', 'commit', 'reset', 'map', 'scan']);

/** "Run the tests" → "Ran the tests". Words that aren't a known verb are left as they are. */
export function past(text: string): string {
  const m = /^([A-Za-z]+)(\b[\s\S]*)$/.exec(text.trim());
  if (!m) return text.trim();
  const w = m[1]!.toLowerCase();
  let did = IRREGULAR[w];
  if (!did && REGULAR.has(w))
    did = w === 'reset' ? 'reset' : w.endsWith('e') ? `${w}d` : /[^aeiou]y$/.test(w) ? `${w.slice(0, -1)}ied` : DOUBLES.has(w) ? `${w}${w.slice(-1)}ed` : `${w}ed`;
  if (!did) return text.trim();
  return (/^[A-Z]/.test(m[1]!) ? did.charAt(0).toUpperCase() + did.slice(1) : did) + m[2];
}

/** What a command is for, as an instruction: the model's own words, else what kind of command it is. */
export function commandFor(t: Pick<ToolItem, 'args'>): string {
  const own = String(t.args?.description ?? '').trim().replace(/\.$/, '');
  if (own) return own;
  const c = String(t.args?.command ?? '');
  if (/\b(vitest|jest|pytest|--test|(npm|pnpm|yarn|cargo|go|dotnet)\s+(run\s+)?test)\b/.test(c)) return 'Run the tests';
  if (/\b((npm|pnpm|yarn)\s+(i|install|add|ci)|pip3?\s+install|uv\s+(add|sync)|cargo\s+add)\b/.test(c)) return 'Install what the project needs';
  if (/\b(eslint|ruff|prettier|lint)\b/.test(c)) return "Check the code's style";
  if (/\b(tsc|vite build|(npm|pnpm|yarn)\s+run\s+build|cargo\s+build|dotnet\s+build)\b/.test(c)) return 'Build the project';
  if (/^\s*git\s+commit\b/.test(c)) return 'Save the changes in Git';
  if (/^\s*git\s+push\b/.test(c)) return 'Push the changes';
  if (/^\s*git\s+(status|diff|log|show|branch|blame)\b/.test(c)) return "Look at the project's history";
  return 'Run a command';
}

/** Everything between the bars of a|b|c, when it is only words; a pattern says nothing to a reader. */
const lookedFor = (pattern: unknown): string | null => {
  const words = String(pattern ?? '').split('|').map((w) => w.trim()).filter(Boolean);
  if (!words.length || words.length > 3 || words.some((w) => /[\\^$*+?()[\]{}]/.test(w))) return null;
  return listed(words.map((w) => `“${clip(w, 28)}”`)).replace(/ and /, ' or ');
};

/* The page beside the session (code_page). The call names a thing by its number ("5"); what came back names it
   in words ("Click “Save”"), so a step still running is told from the call and a finished one from its answer. */
const PAGE_NOW: Record<string, string> = {
  click: 'Clicking on the page', type: 'Typing on the page', press: 'Pressing a key on the page', choose: 'Choosing on the page', answer: 'Answering the page',
  scroll: 'Scrolling the page', back: 'Going back', forward: 'Going forward', reload: 'Reloading the page', wait: 'Waiting for the page', look: 'Looking at the page',
  read: 'Reading the page', watch: 'Watching the video',
};
export const pageDoing = (args: Record<string, unknown> | undefined): string => PAGE_NOW[String(args?.do ?? '').toLowerCase()] ?? 'Using the page';
const PAGE_DONE: [RegExp, string][] = [
  [/^Click /, 'Clicked '], [/^Type /, 'Typed '], [/^Press /, 'Pressed '], [/^Choose /, 'Chose '], [/^Answer /, 'Answered '], [/^Point at /, 'Pointed at '],
  [/^Scroll$/, 'Scrolled the page'], [/^Go back$/, 'Went back'], [/^Go forward$/, 'Went forward'], [/^Reload$/, 'Reloaded the page'], [/^Wait$/, 'Waited for the page'],
];
export function pageDone(summary: string | undefined): string | null {
  const said = summary ?? '';
  for (const [was, now] of PAGE_DONE) if (was.test(said)) return said.replace(was, now);
  return /^(Read|Looked|Watched) /.test(said) ? said : null;
}

const isNew = (t: ToolItem) => /^Created\b/.test(t.summary ?? '');
/** A command that ran and came back with something wrong ("exit 1"). */
export const cameBackWrong = (t: ToolItem) => /^exit (?!0\b)-?\d+/.test(t.summary ?? '');

/** One step as a sentence. */
export function stepSaid(t: ToolItem): string {
  const a = t.args ?? {};
  const path = file(a.path ?? t.path);
  switch (t.name) {
    case 'code_read':
      return `Read ${path || 'a file'}`;
    case 'code_list':
      return a.pattern ? `Looked for ${clip(String(a.pattern), 32)} files` : a.path && a.path !== '.' ? `Looked in ${file(a.path)}` : 'Looked through the project';
    case 'code_map':
      return 'Got to know the project';
    case 'code_search': {
      const what = lookedFor(a.pattern);
      return what ? `Looked for ${what}` : 'Searched the project';
    }
    case 'code_edit':
      return `Changed ${path || 'a file'}`;
    case 'code_write':
      return `${isNew(t) ? 'Made' : 'Rewrote'} ${path || 'a file'}`;
    case 'code_run':
      return past(commandFor(t));
    case 'code_check':
      return 'Checked the project';
    case 'code_batch':
      return 'Split the work into parts';
    case 'code_add_folder':
      return `Added the folder ${file(a.folder)}`;
    case 'code_agent': {
      const n = Array.isArray(a.tasks) ? a.tasks.length : 1;
      return n > 1 ? `Sent ${n} helpers to look around` : 'Sent a helper to look around';
    }
    case 'code_output':
      return 'Checked on what is running';
    case 'code_stop':
      return 'Stopped what was running';
    case 'code_browser':
      return 'Looked at the page';
    case 'code_page':
      return (t.status === 'success' && pageDone(t.summary)) || 'Used the page';
    case 'code_schedule':
      return 'Set it to run again later';
    case 'artifact_create':
      return `Made “${clip(String(a.title ?? 'something'))}”`;
    case 'artifact_update':
      return `Changed “${clip(String(a.title ?? 'what it made'))}”`;
    case 'web_search':
      return a.query ? `Searched the web for “${clip(String(a.query))}”` : 'Searched the web';
    case 'agent_step':          // a step of another agent's that has no card of its own (coding/antigravity.py)
      return clip(String(a.title ?? 'Took a step'));
    default:
      return past(toolInfo(t.name).label);
  }
}

/** A request's steps in one line: "Read 2 files, changed 3 and ran the tests". While it is still at work (`live`)
 *  what went wrong is left out: a test that fails on the way is how a bug is found, and it read as bad news. */
export function workSaid(items: Item[], live = false): string {
  const tools = items.filter((it): it is ToolItem => it.k === 'tool' && it.name !== 'code_plan');
  if (!tools.length) return items.some((it) => it.k === 'thinking') ? 'Thought about it' : '';
  // A command that ran and found something wrong did run.
  const good = tools.filter((t) => t.status === 'success' || (t.name === 'code_run' && cameBackWrong(t)));
  const read = new Set<string>();
  const made = new Set<string>();
  const changed = new Set<string>();
  const ran: string[] = [];
  const other: string[] = [];
  let looked = false;
  let used = false;
  for (const t of good) {
    const path = String(t.args?.path ?? t.path ?? '');
    if (t.name === 'code_read') read.add(path);
    else if (t.name === 'code_search' || t.name === 'code_list' || t.name === 'code_map') looked = true;
    else if (t.name === 'code_write' && isNew(t)) made.add(path);
    else if (t.name === 'code_write' || t.name === 'code_edit') changed.add(path);
    else if (t.name === 'code_run') ran.push(lower(past(commandFor(t))));
    // Six clicks and a word typed are one thing to whoever reads the line.
    else if (t.name === 'code_page') used = true;
    else other.push(lower(stepSaid(t)));
  }
  for (const p of made) changed.delete(p);
  const parts: string[] = [];
  if (read.size) parts.push(read.size === 1 ? `read ${file([...read][0])}` : `read ${read.size} files`);
  else if (looked) parts.push('looked through the project');
  const touched = made.size + changed.size;
  if (touched === 1) parts.push(made.size ? `made ${file([...made][0])}` : `changed ${file([...changed][0])}`);
  // "Read 2 files, changed 3": files is said once.
  else if (touched) parts.push(`${changed.size ? 'changed' : 'made'} ${touched}${read.size > 1 ? '' : ' files'}`);
  const runs = [...new Set(ran)];
  if (runs.length) parts.push(runs.length <= 1 ? runs[0]! : `ran ${ran.length} commands`);
  const others = [...new Set(used ? other.filter((o) => o !== 'looked at the page') : other)];
  if (used) parts.push('used the page');
  parts.push(...(others.length > 2 ? [`did ${others.length} other things`] : others));
  const said = listed(parts);
  const whole = said.charAt(0).toUpperCase() + said.slice(1);
  if (live) return whole || 'Looking into it';
  const bad = tools.filter((t) => t.status === 'error' && !good.includes(t)).length;
  const lastRun = tools.filter((t) => t.name === 'code_run').pop();
  const wrong = lastRun && cameBackWrong(lastRun) ? 'the last command ended with a problem' : bad ? `${bad === 1 ? 'one step' : `${bad} steps`} didn’t work` : '';
  if (!whole) return wrong.charAt(0).toUpperCase() + wrong.slice(1) || 'Looked into it';
  return whole + (wrong ? ` · ${wrong}` : '');
}
