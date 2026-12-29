/* What Code is doing right now, in words, for the line beside the loader:
 * "Running the tests…", as Claude Code shows a task's active form.
 *
 * The active task wins (it says what the work is for); without one, the step
 * that is running ("Reading src/calc.py"). Null leaves the generic label. */

import type { StepKind } from '@primnox/ui';
import type { Item, ToolItem } from './codeFold';
import { commandFor, pageDoing } from './plainWords';
import { parseSteps, type Task } from './SessionPanes';

// Verbs whose last consonant doubles: run → running.
const DOUBLE = new Set(['run', 'set', 'get', 'stop', 'plan', 'put', 'cut', 'ship', 'wrap', 'drop', 'swap', 'scan', 'split', 'trim', 'chop', 'skip', 'sit', 'begin', 'hit', 'grep', 'map', 'zip', 'pin', 'tag', 'log', 'dig', 'strip', 'step', 'bug', 'debug', 'rig', 'tap', 'clip', 'jot']);
// Words that look like verbs to the rules but are not, or already are -ing.
const NOT_VERB = /^(?:the|a|an|all|any|each|every|some|this|that|these|those|new|old|final|more|tests?|unit|bug|bugs|readme|docs?|api|ui|code|[a-z]+ing|[a-z]+ed|[a-z]+ly)$/;

export function gerund(text: string): string {
  const t = text.trim().replace(/[.:;]+$/, '');
  const m = /^([A-Za-z]+)(\b.*)$/s.exec(t);
  if (!m) return t;
  const [, word, rest] = m;
  const w = word.toLowerCase();
  if (NOT_VERB.test(w) || w.length < 2) return t;
  let ing: string;
  if (DOUBLE.has(w)) ing = w + w.slice(-1) + 'ing';
  else if (w.endsWith('ie')) ing = w.slice(0, -2) + 'ying';
  else if (w.endsWith('e') && !/(?:ee|ye|oe)$/.test(w) && w !== 'be') ing = w.slice(0, -1) + 'ing';
  else ing = w + 'ing';
  const cased = word[0] === word[0].toUpperCase() ? ing[0].toUpperCase() + ing.slice(1) : ing;
  return cased + rest;
}

/** The newest task list written in these items (this request's own). */
export function turnTasks(items: Item[]): Task[] {
  for (let i = items.length - 1; i >= 0; i--) {
    const it = items[i];
    if (it.k === 'tool' && it.name === 'code_plan' && it.status !== 'error') {
      const tasks = parseSteps(it.args?.steps);
      if (tasks.length) return tasks;
    }
  }
  return [];
}

const clip = (s: string, n = 60) => (s.length > n ? s.slice(0, n - 1) + '…' : s);

const file = (p: unknown) => String(p ?? '').replace(/[\\/]+$/, '').split(/[\\/]/).pop() || '';

/** What a step is doing, as a sentence begins: the same words as when it is done (plainWords.ts), and no paths,
 *  patterns or commands, which only told a programmer anything. */
export function toolPhrase(t: ToolItem): string | null {
  const a = t.args ?? {};
  const name = file(a.path);
  switch (t.name) {
    case 'code_read':
      return name ? `Reading ${name}` : 'Reading';
    case 'code_list':
      return a.path && a.path !== '.' ? `Looking in ${name}` : 'Looking through the project';
    case 'code_map':
      return 'Getting to know the project';
    case 'code_search':
      return 'Searching the project';
    case 'code_edit':
      return name ? `Changing ${name}` : 'Changing a file';
    case 'code_write':
      return name ? `Writing ${name}` : 'Writing a file';
    case 'agent_step':
      return clip(String(a.title ?? 'Working'));
    case 'code_check':
      return 'Checking the project';
    case 'code_batch':
      return 'Starting the parts';
    case 'code_agent': {
      const tasks = Array.isArray(a.tasks) ? a.tasks : a.tasks ? [a.tasks] : [];
      return tasks.length > 1 ? `Sending ${tasks.length} helpers to look around` : 'Sending a helper to look around';
    }
    case 'code_add_folder':
      return a.folder ? `Asking to add ${file(a.folder)}` : 'Asking for another folder';
    case 'code_output':
      return 'Checking on what is running';
    case 'code_stop':
      return 'Stopping what is running';
    case 'code_run':
      return gerund(clip(commandFor(t)));
    case 'code_browser':
      return 'Looking at the page';
    case 'code_page':
      return pageDoing(a);
    case 'artifact_create':
      return a.title ? `Making “${clip(String(a.title), 40)}”` : 'Making it';
    default:
      return null;
  }
}

export function nowDoing(items: Item[]): string | null {
  const active = turnTasks(items).find((t) => t.status === 'active');
  if (active) return active.activeForm || gerund(active.text);
  for (let i = items.length - 1; i >= 0; i--) {
    const it = items[i];
    if (it.k === 'tool') return it.status === 'running' ? toolPhrase(it) : null;
  }
  return null;
}

/** Which animated icon (StepGlyph) a running step shows. Some steps have a
 * motion per situation: how many helpers went out, whether the task list is
 * new or being worked through, and whether an MCP server is being called for
 * the first time in this request (`fresh`, set by codeFold). */
export function stepKind(name: string, args: Record<string, any> = {}, opts: { fresh?: boolean } = {}): StepKind {
  if (name.startsWith('mcp__')) return opts.fresh ? 'mcp-connect' : 'mcp';
  switch (name) {
    case 'code_read':
      return 'read';
    case 'code_search':
    case 'graph_query':
      return 'search';
    case 'code_list':
      return 'list';
    case 'code_map':
      return 'map';
    case 'code_edit':
    case 'code_write':
      return 'edit';
    case 'code_run':
    case 'code_output':
    case 'code_stop':
      return 'run';
    case 'code_check':
      return 'checks';
    case 'code_schedule':
      return 'schedule';
    case 'code_browser':
    case 'code_page':
      return 'browse';
    case 'code_plan':
      return parseSteps(args.steps).some((t) => t.status !== 'todo') ? 'plan-update' : 'plan';
    case 'code_agent': {
      const n = Array.isArray(args.tasks) ? args.tasks.length : 1;
      return n >= 4 ? 'agents-many' : n >= 2 ? 'agents-few' : 'agents';
    }
    default:
      return 'think';
  }
}

/** The running step's kind, for the live line's icon; null between steps. */
export function runningKind(items: Item[]): StepKind | null {
  for (let i = items.length - 1; i >= 0; i--) {
    const it = items[i];
    if (it.k === 'tool') return it.status === 'running' ? stepKind(it.name, it.args, it) : null;
  }
  return null;
}

/** "12s", "1m 51s", "1h 2m": how long something has run. */
export const fmtElapsed = (secs: number) =>
  secs < 60 ? `${secs}s` : secs < 3600 ? `${Math.floor(secs / 60)}m ${secs % 60}s` : `${Math.floor(secs / 3600)}h ${Math.floor((secs % 3600) / 60)}m`;
