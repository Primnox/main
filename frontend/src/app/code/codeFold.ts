import type { HiddenSpan } from '@primnox/ui';
import type { CrsEvent } from '../../lib/crs';

/* A Code session's transcript as ordered steps, the way it happened.
 *
 * The chat's fold (lib/crs.ts::reduce) keeps one reply string per turn and the
 * tool calls in a separate list, which is right for a chat and wrong here: a
 * coding turn is "read, think, edit, run, explain", and the order IS the story.
 * So this keeps one list of items per turn, appended as events arrive. Same
 * events, same append-only rule; only the shape of the state differs.
 */

export type ToolItem = {
  k: 'tool';
  name: string;
  args: Record<string, any>;
  status: 'running' | 'success' | 'error';
  summary?: string;
  diff?: string;
  path?: string;
  output: string[];
  /** A task list as the service keeps it: what the model left off it put back (coding/todo.py). */
  kept?: boolean;
  /** A deny rule or a hook stopped it before it ran. */
  blocked?: boolean;
  /** An MCP tool whose server this request had not called yet. */
  fresh?: boolean;
};
export type PermissionItem = {
  k: 'permission';
  id: string;
  action: string;
  detail: string;
  code?: string;
  options: { id: string; label: string }[];
  resolved: string | null;
};
export type QuestionItem = {
  k: 'question';
  id: string;
  question: string;
  options: { id: string; label: string; description?: string }[];
  answered: string | null;
  answeredText?: string | null;
};
export type Item =
  | { k: 'text'; text: string }
  | { k: 'thinking'; text: string }
  | ToolItem
  | PermissionItem
  | QuestionItem
  | { k: 'notice'; text: string; code?: string }
  /* Something the person typed while the turn was working (POST /turns/{id}/notes). */
  | { k: 'note'; id: string; text: string; delivered: boolean }
  | { k: 'files'; files: { id: string; name: string; kind: string }[] }
  /* A page, document or diagram it made with the artifact tool (shown as a card that opens a panel). */
  | { k: 'artifact'; id: string; title: string; kind: string; language: string | null; version: number };

export type SentFile = { id: string; name: string; kind: string; bytes?: number };

export type CodeTurn = {
  id: string;
  userText: string;
  status: string;
  items: Item[];
  error: { code?: string; message: string; retryable: boolean } | null;
  startedAt: number;
  /** The files your request was sent with. Those the reply made are an item of it. */
  sent?: SentFile[];
  /** The parts of your request the model never saw (app/HiddenWords.tsx). */
  hidden?: HiddenSpan[];
  /** How much of the model's window this turn's context took (context.used). */
  context?: TurnContext;
};

/** dropped: older turns not sent whole; summarized: of the turns before those
 *  sent, how many went as the running summary (tracker 9.12). */
export type TurnContext = {
  tokens: number;
  budget: number;
  dropped: number;
  summarized: number;
  /** Where the window size came from: the provider said, or a guess from the name. */
  source?: 'provider' | 'ollama' | 'error' | 'estimate';
};

export type CodeState = { turns: CodeTurn[]; cursor: number };

export const emptyCode = (): CodeState => ({ turns: [], cursor: 0 });

const MAX_OUTPUT_LINES = 300;
const FINAL = new Set(['completed', 'failed', 'cancelled']);
export const isFinal = (status: string) => FINAL.has(status);

/* A step a deny rule or a hook stopped, or that Auto left for later (tools/runtime.py
   sends the code; a reopened session has only the summary). It didn't run, and nothing failed. */
const isBlocked = (p: Record<string, any>) =>
  p.code === 'blocked_by_rule' || p.code === 'left_for_later' || /^(blocked by your project's rules|left for later: )/i.test(String(p.summary ?? ''));

function patchTurn(state: CodeState, id: string, fn: (t: CodeTurn) => CodeTurn): CodeState {
  const i = state.turns.findIndex((t) => t.id === id);
  if (i === -1) return state;
  const turns = [...state.turns];
  turns[i] = fn(turns[i]);
  return { ...state, turns };
}

/* The last running tool step, of this name when one is given. */
function lastRunning(items: Item[], name?: string): number {
  for (let i = items.length - 1; i >= 0; i--) {
    const it = items[i];
    if (it.k === 'tool' && it.status === 'running' && (!name || it.name === name)) return i;
  }
  return -1;
}

export function foldCode(state: CodeState, e: CrsEvent): CodeState {
  const seq = e.sequence;
  const s = seq != null && seq > state.cursor ? { ...state, cursor: seq } : state;
  const id = e.turn_id;
  const p = e.payload ?? {};
  /* Deleting or renaming an artifact (from its panel, the library or a chat)
     comes with no turn. Unheard, a deleted one kept its card, which opened
     onto nothing, and a renamed one kept its old name. */
  const gone = e.kind === 'artifact.deleted';
  if ((gone || (e.kind === 'artifact.updated' && p.change === 'renamed')) && p.artifact_id) {
    const mine = (it: Item) => it.k === 'artifact' && it.id === p.artifact_id;
    return {
      ...s,
      turns: s.turns.map((t) =>
        !t.items.some(mine)
          ? t
          : { ...t, items: gone ? t.items.filter((it) => !mine(it)) : t.items.map((it) => (mine(it) ? { ...it, title: String(p.title ?? (it as { title: string }).title) } : it)) },
      ),
    };
  }
  if (!id) return s;

  if (e.kind === 'turn.created') {
    if (s.turns.some((t) => t.id === id)) return s;
    return {
      ...s,
      turns: [...s.turns, {
        id, userText: p.user_message?.text ?? '', status: 'queued', items: [], error: null,
        startedAt: e.ts || Date.now(),
        ...(p.assets?.length ? { sent: p.assets } : {}),
      }],
    };
  }

  return patchTurn(s, id, (t) => {
    const items = t.items;
    const last = items[items.length - 1];
    switch (e.kind) {
      case 'turn.status':
        return { ...t, status: p.status ?? t.status };
      case 'token': {
        const text = p.text ?? '';
        if (!text) return t;
        if (last?.k === 'text') return { ...t, items: [...items.slice(0, -1), { k: 'text', text: last.text + text }] };
        return { ...t, items: [...items, { k: 'text', text }] };
      }
      case 'reply.withdrawn': {
        /* The model was sent back to do what it had only said, or to check it: what it said is no answer.
           Only from where it stands at the end of a text, so a repeat of the words elsewhere stays. */
        const gone = String(p.text ?? '');
        const at = items.map((it) => it.k === 'text' && !!gone && it.text.endsWith(gone)).lastIndexOf(true);
        if (at < 0 || items.slice(at + 1).some((it) => it.k === 'tool')) return t;
        const text = (items[at] as { text: string }).text.slice(0, -gone.length) + String(p.keep ?? '');
        return { ...t, items: text.trim() ? items.map((it, i) => (i === at ? { k: 'text', text } : it)) : items.filter((_, i) => i !== at) };
      }
      case 'thinking': {
        const text = p.text ?? '';
        if (!text) return t;
        if (last?.k === 'thinking') return { ...t, items: [...items.slice(0, -1), { k: 'thinking', text: last.text + text }] };
        return { ...t, items: [...items, { k: 'thinking', text }] };
      }
      case 'tool.call': {
        const name: string = p.name ?? 'tool';
        const server = name.startsWith('mcp__') ? name.split('__')[1] : undefined;
        const fresh = server
          ? !items.some((it) => it.k === 'tool' && it.name.startsWith(`mcp__${server}__`))
          : undefined;
        return {
          ...t,
          items: [...items, { k: 'tool', name, args: p.arguments ?? {}, status: 'running', output: [], ...(fresh ? { fresh } : {}) }],
        };
      }
      case 'tool.result': {
        const i = lastRunning(items, p.name);
        if (i === -1) return t;
        const prev = items[i] as ToolItem;
        /* A command that ran reports success with its exit code; a non-zero
           exit still reads as a failed step. */
        const failed = p.status === 'error' || p.status === 'failed' || p.status === 'denied'
          || (typeof p.exit_code === 'number' && p.exit_code !== 0);
        const next: ToolItem = {
          ...prev,
          status: failed ? 'error' : 'success',
          ...(isBlocked(p) ? { blocked: true } : {}),
          ...(Array.isArray(p.steps) ? { args: { ...prev.args, steps: p.steps }, kept: true } : {}),
          summary: p.summary, diff: p.diff, path: p.path,
          /* The live lines stop after a cap, and a reopened session has only
             what the result carried. */
          output: prev.output.length ? prev.output : (p.output_tail ? String(p.output_tail).split('\n') : []),
        };
        return { ...t, items: items.map((it, j) => (j === i ? next : it)) };
      }
      case 'code.output':
      case 'sandbox.stdout':
      case 'sandbox.stderr': {
        const i = lastRunning(items);
        if (i === -1) return t;
        const prev = items[i] as ToolItem;
        const output = [...prev.output, String(p.line ?? '')].slice(-MAX_OUTPUT_LINES);
        return { ...t, items: items.map((it, j) => (j === i ? { ...prev, output } : it)) };
      }
      case 'permission.request':
        if (p.auto || items.some((it) => it.k === 'permission' && it.id === p.job_id)) return t;
        return {
          ...t,
          items: [...items, {
            k: 'permission', id: p.job_id, action: p.action ?? '', detail: p.detail ?? '', code: p.code,
            options: p.options ?? [], resolved: null,
          }],
        };
      case 'permission.resolved':
        return {
          ...t,
          items: items.map((it) => (it.k === 'permission' && it.id === p.job_id ? { ...it, resolved: p.choice } : it)),
        };
      case 'question.asked':
        if (items.some((it) => it.k === 'question' && it.id === p.job_id)) return t;
        return {
          ...t,
          items: [...items, { k: 'question', id: p.job_id, question: p.question ?? '', options: p.options ?? [], answered: null }],
        };
      case 'question.resolved':
        return {
          ...t,
          items: items.map((it) => (it.k === 'question' && it.id === p.job_id ? { ...it, answered: p.choice, answeredText: p.text ?? null } : it)),
        };
      case 'artifact.created':
      case 'artifact.updated': {
        if (p.change === 'renamed' || !p.artifact_id) return t;
        const next = {
          k: 'artifact' as const, id: p.artifact_id as string, title: (p.title ?? 'Artifact') as string,
          kind: (p.kind ?? '') as string, language: (p.language ?? null) as string | null, version: (p.version ?? 1) as number,
        };
        const at = items.findIndex((it) => it.k === 'artifact' && it.id === next.id);
        return at === -1 ? { ...t, items: [...items, next] } : { ...t, items: items.map((it, j) => (j === at ? next : it)) };
      }
      case 'asset.ready': {
        const file = { id: p.asset_id, name: p.name ?? 'file', kind: p.kind ?? '' };
        if (!file.id || /^[a-z0-9_]+-output\.txt$/.test(file.name) || t.sent?.some((f) => f.id === file.id)) return t;
        const at = items.findIndex((it) => it.k === 'files');
        if (at === -1) return { ...t, items: [...items, { k: 'files', files: [file] }] };
        const box = items[at] as { k: 'files'; files: { id: string; name: string; kind: string }[] };
        if (box.files.some((f) => f.id === file.id)) return t;
        return { ...t, items: items.map((it, j) => (j === at ? { ...box, files: [...box.files, file] } : it)) };
      }
      case 'turn.note': {
        const nid = String(p.note_id ?? '');
        const at = items.findIndex((it) => it.k === 'note' && it.id === nid);
        if (at >= 0) {
          return p.status === 'delivered'
            ? { ...t, items: items.map((it, j) => (j === at && it.k === 'note' ? { ...it, delivered: true } : it)) }
            : t;
        }
        return { ...t, items: [...items, { k: 'note', id: nid, text: String(p.text ?? ''), delivered: p.status === 'delivered' }] };
      }
      case 'context.used': {
        const tokens = Number(p.tokens), budget = Number(p.budget);
        if (!(tokens >= 0) || !(budget > 0)) return t;
        return {
          ...t,
          context: {
            tokens,
            budget,
            dropped: Math.max(0, Number(p.dropped_turns) || 0),
            summarized: Math.max(0, Number(p.summarized_turns) || 0),
            ...(typeof p.window_source === 'string' ? { source: p.window_source as TurnContext['source'] } : {}),
          },
        };
      }
      case 'privacy.hidden':
        return Array.isArray(p.spans) ? { ...t, hidden: p.spans } : t;
      case 'turn.notice':
      case 'drift.notice':
        return p.message ? { ...t, items: [...items, { k: 'notice', text: String(p.message), code: p.code }] } : t;
      case 'turn.completed': {
        const final = p.assistant_message?.text ?? '';
        const hasText = items.some((it) => it.k === 'text' && it.text.trim());
        return {
          ...t,
          status: 'completed',
          items: !hasText && final ? [...items, { k: 'text', text: final }] : items,
        };
      }
      case 'turn.failed':
        return { ...t, status: 'failed', error: { code: p.code, message: p.message ?? p.code ?? 'The reply failed.', retryable: !!p.retryable } };
      case 'turn.cancelled':
        return { ...t, status: 'cancelled' };
      default:
        return t;
    }
  });
}

/* Turns the events no longer hold (retention, or a session older than the
   events kept) come from the state read: the question, the final reply and
   its files. */
export function mergeHistory(state: CodeState, rows: any[]): CodeState {
  const known = new Set(state.turns.map((t) => t.id));
  const missing: CodeTurn[] = rows
    .filter((r) => r.turn_id && !known.has(r.turn_id))
    .map((r) => {
      const items: Item[] = [];
      const reply = r.assistant_message?.text;
      if (reply) items.push({ k: 'text', text: reply });
      for (const a of r.artifacts ?? []) {
        items.push({ k: 'artifact', id: a.id, title: a.title, kind: a.kind, language: a.language ?? null, version: a.version ?? 1 });
      }
      const sent = (r.assets ?? []).filter((a: any) => a.sent);
      const made = (r.assets ?? []).filter((a: any) => !a.sent);
      if (made.length) items.push({ k: 'files', files: made });
      const hidden = (r.assistant_message?.blocks ?? []).filter((b: any) => b?.type === 'hidden').flatMap((b: any) => b.spans ?? []);
      return {
        id: r.turn_id, userText: r.user_message?.text ?? '', status: r.status, items,
        error: r.error ? { code: r.error.code, message: r.error.message, retryable: !!r.error.retryable } : null,
        startedAt: r.user_message?.created_at ?? 0,
        ...(sent.length ? { sent } : {}),
        ...(hidden.length ? { hidden } : {}),
      };
    });
  if (!missing.length) return state;
  const order = new Map(rows.map((r, i) => [r.turn_id, i]));
  const turns = [...state.turns, ...missing].sort((a, b) => (order.get(a.id) ?? 0) - (order.get(b.id) ?? 0));
  return { ...state, turns };
}


/* Which reading-code mood (C1–C5) the turn's working line shows, from what
   the steps say, never a guess: null when the running step is not a read,
   search or list. See codeMoodFor in @primnox/ui. */
const READS = new Set(['code_read', 'code_list', 'code_search']);
export function readingFacts(items: Item[]): { tool: string; afterFailure: boolean; rereadingOwnEdit: boolean; readsInARow: number } | null {
  const tools = items.filter((it): it is ToolItem => it.k === 'tool');
  const cur = tools[tools.length - 1];
  if (!cur || cur.status !== 'running' || !READS.has(cur.name)) return null;
  const before = tools.slice(0, -1);
  // The newest command before this read failed: it is looking for why.
  const lastRun = [...before].reverse().find((t) => t.name === 'code_run');
  const afterFailure = lastRun?.status === 'error';
  // Reading a file it wrote or edited in this turn: checking its own work.
  const path = cur.args?.path;
  const rereadingOwnEdit = !!path && before.some((t) => (t.name === 'code_edit' || t.name === 'code_write') && t.args?.path === path);
  let readsInARow = 1;
  for (let i = before.length - 1; i >= 0 && READS.has(before[i].name); i--) readsInARow++;
  return { tool: cur.name, afterFailure, rereadingOwnEdit, readsInARow };
}

/* The newest reading of how full the session's context is: the last turn
   that reported one. */
export function latestContext(turns: CodeTurn[]): TurnContext | null {
  for (let i = turns.length - 1; i >= 0; i--) if (turns[i].context) return turns[i].context!;
  return null;
}

/* ── Thinking, one row per request ────────────────────────────────────────
   Thoughts come between nearly every step, and each was its own "Thinking"
   row: Thinking, List, Thinking, Search, Thinking, down the whole request,
   and the look-around steps between them never ran together to fold into one
   "Explored" row. A request's thoughts are gathered into one, read from a
   single row at its top; the steps are left to run on. */
export function gatherThinking(items: Item[]): { items: Item[]; thoughts: string } {
  const thoughts: string[] = [];
  const out: Item[] = [];
  for (const it of items) {
    if (it.k !== 'thinking') out.push(it);
    else if (it.text.trim()) thoughts.push(it.text.trim());
  }
  return { items: out, thoughts: thoughts.join('\n\n') };
}

/* ── Approvals, folded into what they let run ────────────────────────────
   Every command that asked showed twice: "Allowed once · List project files"
   and then the command itself. A step that ran is its own proof that it was
   allowed, so a one-off yes goes into the step after it. "Always allowed"
   stays, since it set a rule; so do a no, and a yes whose step never came. */
const FOLDS = new Set(['allow_once', 'allow_turn', 'allow_auto']);

export function foldAllowed(items: Item[]): Item[] {
  const next = (from: number) => {
    for (let j = from; j < items.length; j++) {
      const it = items[j];
      // A note you sent while it worked can land between the yes and its step.
      if (it.k === 'note' || (it.k === 'text' && !it.text.replace(/`/g, '').trim())) continue;
      return it;
    }
    return undefined;
  };
  return items.filter((it, i) => {
    if (it.k !== 'permission' || !it.resolved || !FOLDS.has(it.resolved)) return true;
    const after = next(i + 1);
    return !(after?.k === 'tool' && after.name === it.action);
  });
}

/* ── Exploration, folded ──────────────────────────────────────────────────
   A finished request that read twelve files before changing one showed
   twelve rows before the one that mattered. Three or more look-around steps
   in a row (read, list, search) that all worked become one "Explored" row;
   edits, writes, commands and anything that failed always stay in view. */
// code_map is look-around too (the backend's read-only helpers use these four, coding/agents.py).
export const EXPLORE_TOOLS = new Set(['code_read', 'code_list', 'code_search', 'code_map']);
const FOLD_MIN = 3;

export type StepEntry =
  | { kind: 'item'; item: Item; index: number }
  | { kind: 'explored'; items: ToolItem[]; start: number; summary: string };

export function exploredSummary(items: ToolItem[]): string {
  const files = new Set<string>();
  let searches = 0;
  let lists = 0;
  let mapped = false;
  for (const it of items) {
    if (it.name === 'code_read') files.add(String(it.args?.path ?? it.path ?? ''));
    else if (it.name === 'code_search') searches++;
    else if (it.name === 'code_map') mapped = true;
    else lists++;
  }
  const times = (n: number) => (n === 1 ? 'once' : n === 2 ? 'twice' : `${n} times`);
  const parts: string[] = [];
  if (mapped) parts.push('mapped the project');
  if (files.size) parts.push(`read ${files.size} file${files.size === 1 ? '' : 's'}`);
  if (searches) parts.push(`searched ${times(searches)}`);
  if (lists) parts.push(`looked through ${lists} folder${lists === 1 ? '' : 's'}`);
  const text = parts.join(', ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function foldExploration(items: Item[]): StepEntry[] {
  const out: StepEntry[] = [];
  let run: { item: ToolItem; index: number }[] = [];
  const flush = () => {
    if (run.length >= FOLD_MIN) {
      const its = run.map((r) => r.item);
      out.push({ kind: 'explored', items: its, start: run[0].index, summary: exploredSummary(its) });
    } else {
      for (const r of run) out.push({ kind: 'item', item: r.item, index: r.index });
    }
    run = [];
  };
  items.forEach((it, index) => {
    // A text that is only a stray ``` draws nothing (ItemView), so it does not end a run.
    if (it.k === 'text' && !it.text.replace(/`/g, '').trim()) return;
    if (it.k === 'tool' && EXPLORE_TOOLS.has(it.name) && it.status === 'success') run.push({ item: it, index });
    else {
      flush();
      out.push({ kind: 'item', item: it, index });
    }
  });
  flush();
  return out;
}
