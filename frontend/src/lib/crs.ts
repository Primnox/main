/* Conversation Runtime client — CRS/1.0 §8.4.
 *
 * The client is a pure fold: reduce(state, event) -> state. It never infers,
 * synthesises or repairs state the runtime did not send (§8.4.3). That single
 * rule is what makes "reply missing / half-written / overwriting an older one"
 * structurally impossible rather than patched, because every token names the
 * turn it belongs to instead of landing in one global buffer.
 */

/* The backend's address. The installed app's shell starts the backend on 4109,
   or on a free port when another program holds 4109 (a dev backend, say), and
   says which in window.__PRIMNOX_API__ before this runs (src-tauri/src/backend.rs
   `api_script`). Without it: VITE_PRIMNOX_API, which points a dev build at a
   second checkout's backend, else 4109. */
export function backendAddress(
  injected: unknown = (globalThis as { __PRIMNOX_API__?: unknown }).__PRIMNOX_API__,
  configured: string | undefined = (import.meta as { env?: Record<string, string | undefined> }).env?.VITE_PRIMNOX_API,
): string {
  // Only a loopback address is taken from the window: the backend never lives anywhere else.
  if (typeof injected === 'string' && /^http:\/\/127\.0\.0\.1:\d{1,5}$/.test(injected)) return injected;
  return (configured ?? '').replace(/\/+$/, '') || 'http://127.0.0.1:4109';
}
export const API: string = backendAddress();
/* Here, before anything can ask for something: every module that calls the backend imports this one. */
const KEY = takeKey();
addKey(API, KEY);
/** A socket to the backend, `path` from its root. */
export const openSocket = (path: string): WebSocket => new WebSocket(`${API.replace(/^http/, 'ws')}${path}`, socketProtocols(KEY));

/* The conversation vocabulary lives in @primnox/ui, with the components that
   render it.
   Re-exported from here unchanged so that every `import { Turn } from
   '../lib/crs'` in this app still names the same type it always did — the
   declarations left, the import sites did not have to. */
export type {
  Artifact,
  AssetVersion,
  AssetVersions,
  ComputerAction,
  ComputerSession,
  ConversationState,
  Execution,
  PermissionRequest,
  ScrubItem,
  ToolCall,
  Turn,
  TurnError,
  TurnNotice,
  TurnStatus,
  UserQuestion,
} from '@primnox/ui';

/* The four this file itself speaks in — the fold's state, the turns it folds,
   and the two return types below. */
import type { AssetVersions, ConversationState, StudyLesson, StudyStyle, Turn, TurnStatus } from '@primnox/ui';
import { TERMINAL as TERMINAL_STATUS } from '@primnox/ui';
import { addKey, socketProtocols, takeKey } from './localKey';

export const emptyTurn = (id: string, userText: string, createdAt: number): Turn => ({
  id, status: 'queued', userText, assistantText: '', thinking: '', partial: false, error: null,
  plan: null, toolCalls: [], executions: [], workspaces: [], artifacts: [], assets: [],
  permissions: [], questions: [], computer: [], privacyScrub: [], notices: [], createdAt,
});

export type CrsEvent = {
  event_id: string;
  sequence: number | null;
  ts: number;
  scope: 'conversation' | 'ambient' | 'system';
  conversation_id: string | null;
  turn_id: string | null;
  kind: string;
  payload: any;
};

export const emptyState = (): ConversationState => ({
  id: null, turns: [], cursor: 0, connected: false, synced: false,
  incognito: false, gone: false,
});

const upsert = (turns: Turn[], id: string, patch: (t: Turn) => Turn): Turn[] => {
  const i = turns.findIndex(t => t.id === id);
  if (i === -1) return turns;
  const next = [...turns];
  next[i] = patch(next[i]);
  return next;
};

/** The fold. Unknown kinds are ignored but still advance the cursor (§3.2) —
 *  which is what makes adding an event kind backward-compatible. */
export function reduce(state: ConversationState, e: CrsEvent): ConversationState {
  const seq = e.sequence;
  const cursor = seq != null && seq > state.cursor ? seq : state.cursor;
  const s = { ...state, cursor };

  if (e.kind === 'asset.failed' && e.scope === 'conversation'
      && (!state.id || e.conversation_id === state.id)) {
    return { ...s, failedAssets: { ...(s.failedAssets ?? {}), [e.payload.asset_id]: e.payload.reason } };
  }
  if (e.scope !== 'conversation' || !e.turn_id) return s;
  if (state.id && e.conversation_id !== state.id) return s;

  const id = e.turn_id;

  switch (e.kind) {
    case 'turn.created':
      if (s.turns.some(t => t.id === id)) return s;
      return {
        ...s,
        turns: [...s.turns, { ...emptyTurn(id, e.payload?.user_message?.text ?? '', e.ts), retryOf: e.payload?.retry_of ?? null, assets: e.payload?.assets ?? [] }],
      };

    case 'turn.status':
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, status: e.payload.status })) };

    // Append-only. A token event never replaces text already delivered (§3.6.1).
    case 'token':
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, assistantText: t.assistantText + e.payload.text })) };

    // Same append-only rule, separate field — see Turn.thinking's own comment
    // for why this never touches assistantText.
    case 'thinking':
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, thinking: t.thinking + e.payload.text })) };

    // Replace rather than append: the runtime emits the whole map once, after
    // the turn's last model call, so a second event is a corrected view of the
    // same turn rather than more reveals to add to it.
    // Said by the backend since the beginning, on a real write only, and shown nowhere until 2026-12-22.
    case 'memory.written': {
      const { memory_id, text } = e.payload ?? {};
      if (typeof memory_id !== 'string' || typeof text !== 'string') return s;
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, remembered: [...(t.remembered ?? []).filter(m => m.id !== memory_id), { id: memory_id, text }] })) };
    }

    case 'privacy.hidden':
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, hidden: e.payload?.spans ?? [] })) };

    case 'privacy.scrub':
      return {
        ...s,
        turns: upsert(s.turns, id, t => ({ ...t, privacyScrub: e.payload?.mapping ?? [] })),
      };

    case 'turn.completed':
      return {
        ...s,
        turns: upsert(s.turns, id, t => ({
          ...t,
          status: 'completed',
          partial: false,
          // Trust the runtime's final text over the accumulated stream.
          assistantText: e.payload?.assistant_message?.text ?? t.assistantText,
        })),
      };

    // A failure is its own kind, never an assistant message (§10.1).
    case 'turn.failed':
      return {
        ...s,
        turns: upsert(s.turns, id, t => ({
          ...t,
          status: 'failed',
          error: { code: e.payload.code, message: e.payload.message, retryable: !!e.payload.retryable,
                   attempt: typeof e.payload.attempt === 'number' ? e.payload.attempt : undefined },
        })),
      };

    case 'turn.cancelled':
      return {
        ...s,
        turns: upsert(s.turns, id, t => ({
          ...t,
          status: 'cancelled',
          partial: true,
          assistantText: e.payload?.partial_text || t.assistantText,
        })),
      };

    // The model's reasoning is a first-class event, not prose to be scraped
    // out of the token stream.
    case 'plan.proposed':
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, plan: e.payload.plan })) };

    case 'tool.call':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        toolCalls: [...t.toolCalls, {
          name: e.payload.name, status: 'running', arguments: e.payload.arguments,
          at: Date.now() / 1000,
        }],
      })) };

    // Primnox Web only: how far a step is that takes a while, the first time files are made (web/python).
    case 'tool.step':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        toolCalls: t.toolCalls.map((c, i) => (i === t.toolCalls.length - 1 && c.status === 'running' ? { ...c, arguments: { ...c.arguments, step: e.payload.step } } : c)),
      })) };

    case 'tool.result':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        toolCalls: t.toolCalls.map((c, i) => i === t.toolCalls.length - 1
          ? { ...c, status: e.payload.status || 'done', summary: e.payload.summary, links: e.payload.links, ...(e.payload.code ? { code: e.payload.code } : {}), ...(e.payload.todos ? { todos: e.payload.todos } : {}) }
          : c),
      })) };

    // ── Sandbox. The frontend needs no bespoke execution logic — these fold
    // exactly like tokens do, which is the point of the sandbox speaking the
    // same event protocol as chat.
    case 'sandbox.created':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        executions: [...t.executions, {
          id: e.payload.execution_id, runtime: e.payload.runtime,
          status: 'running', summary: e.payload.summary ?? '', output: [],
          changes: null, artifacts: [],
        }],
      })) };

    case 'sandbox.stdout':
    case 'sandbox.stderr':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        executions: t.executions.map(x => x.id === e.payload.execution_id
          ? { ...x, output: [...x.output, e.payload.line].slice(-500) }
          : x),
      })) };

    case 'sandbox.snapshot':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        executions: t.executions.map(x => x.id === e.payload.execution_id
          ? { ...x, changes: e.payload.changes, artifacts: e.payload.artifacts ?? [] }
          : x),
      })) };

    case 'sandbox.completed':
    case 'sandbox.failed':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        executions: t.executions.map(x => x.id === e.payload.execution_id
          ? { ...x, status: e.kind === 'sandbox.completed' ? 'completed' : 'failed' }
          : x),
      })) };

    case 'workspace.created':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        workspaces: [...t.workspaces, {
          id: e.payload.workspace_id, title: e.payload.title,
          kind: e.payload.kind, version: e.payload.version ?? 1,
        }],
      })) };

    case 'workspace.updated':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        workspaces: t.workspaces.some(w => w.id === e.payload.workspace_id)
          ? t.workspaces.map(w => w.id === e.payload.workspace_id
              ? { ...w, version: e.payload.version } : w)
          : [...t.workspaces, {
              id: e.payload.workspace_id, title: e.payload.workspace_id,
              kind: 'doc', version: e.payload.version,
            }],
      })) };

    // Artifacts: the card in the transcript. A later change to one this turn
    // already shows moves its version; one made in an earlier turn gets a card
    // here too, because this turn changed it.
    case 'artifact.created':
    case 'artifact.updated':
      if (e.payload.change === 'renamed') return s;
      return { ...s, turns: upsert(s.turns, id, t => {
        const mine = t.artifacts ?? [];
        const next = {
          id: e.payload.artifact_id, title: e.payload.title, kind: e.payload.kind,
          language: e.payload.language ?? null, version: e.payload.version ?? 1,
        };
        return {
          ...t,
          artifacts: mine.some(a => a.id === next.id)
            ? mine.map(a => (a.id === next.id ? { ...a, ...next } : a))
            : [...mine, next],
        };
      }) };

    case 'asset.ready':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        assets: [...t.assets, {
          id: e.payload.asset_id, name: e.payload.name, kind: e.payload.kind, ...(typeof e.payload.sent === 'boolean' ? { sent: e.payload.sent } : {}),
        }],
      })) };

    // A turn asks as many times as it uses tools. Keeping one question per
    // turn meant the second grant erased the record of the first — and the
    // record is the entire justification for approving anything silently.
    case 'permission.request':
      return { ...s, turns: upsert(s.turns, id, t => (
        t.permissions.some(p => p.id === e.payload.job_id) ? t : {
          ...t,
          permissions: [...t.permissions, {
            id: e.payload.job_id, action: e.payload.action, detail: e.payload.detail,
            code: e.payload.code, options: e.payload.options ?? [], auto: !!e.payload.auto, resolved: null,
          }],
        }
      )) };

    case 'permission.resolved':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        permissions: t.permissions.map(p =>
          p.id === e.payload.job_id ? { ...p, resolved: e.payload.choice } : p),
      })) };

    /* A question the model asked because it did not know something. Carried in
       its own list, not `permissions`: a permission is a safety decision about
       something about to run, a question is the model admitting a gap. They
       park a turn identically and must never look alike — approving a shell
       command and choosing which file was meant are not the same act. */
    case 'question.asked':
      return { ...s, turns: upsert(s.turns, id, t => (
        t.questions.some(q => q.id === e.payload.job_id) ? t : {
          ...t,
          questions: [...t.questions, {
            id: e.payload.job_id, question: e.payload.question,
            options: e.payload.options ?? [], answered: null,
          }],
        }
      )) };

    /* ── Computer Use. Folded like executions are, with one difference that
       matters: an action arrives TWICE, once as `running` and again when it
       settles, and the second must update the first rather than append. The
       backend emits both on purpose — an action that hangs is exactly the one
       the user needs to see — so appending blindly would show every click
       twice and make a stall look like a repeat. */
    case 'computer.session.started':
      return { ...s, turns: upsert(s.turns, id, t => (
        t.computer.some(c => c.id === e.payload.session_id) ? t : {
          ...t,
          computer: [...t.computer, {
            id: e.payload.session_id, handle: e.payload.handle,
            label: e.payload.label, process: e.payload.process ?? '',
            scope: e.payload.scope, ttlS: e.payload.ttl_s ?? 0,
            startedAt: Date.now(), endedAt: null, endReason: null, actions: [],
          }],
        }
      )) };

    case 'computer.action':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        computer: t.computer.map(c => c.id !== e.payload.session_id ? c : {
          ...c,
          actions: c.actions.some(a => a.id === e.payload.id)
            ? c.actions.map(a => a.id === e.payload.id
                ? { ...a, status: e.payload.status, description: e.payload.description,
                    detail: e.payload.detail ?? '' }
                : a)
            : [...c.actions, {
                id: e.payload.id, kind: e.payload.kind,
                description: e.payload.description, status: e.payload.status,
                detail: e.payload.detail ?? '', at: e.payload.at,
              }],
        }),
      })) };

    case 'computer.session.ended':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        computer: t.computer.map(c => c.id === e.payload.session_id
          ? { ...c, endedAt: Date.now(), endReason: e.payload.reason ?? 'finished' }
          : c),
      })) };

    case 'context.used': {
      const summarized = Math.max(0, Number(e.payload.summarized_turns) || 0);
      const dropped = Math.max(0, Number(e.payload.dropped_turns) || 0);
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, contextUsed: { summarized, dropped } })) };
    }

    case 'turn.waiting':
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, waitingAhead: Number(e.payload.ahead) || 0 })) };

    case 'turn.checking': {
      const percent = e.payload.percent;
      return { ...s, turns: upsert(s.turns, id, t => ({ ...t, checking: typeof percent === 'number' ? percent : undefined })) };
    }

    case 'turn.notice':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        notices: [...(t.notices ?? []), { code: e.payload.code, message: e.payload.message }],
        // Live only: a turn already over (a replay after reconnecting) opens nothing.
        ...(e.payload.code === 'study_open' && !TERMINAL_STATUS.includes(t.status) ? { studyOpen: String(e.payload.message) } : {}),
      })) };

    /* A correction sent mid-turn: announced as pending, then once more as
       delivered (or missed), which updates the same note. */
    case 'turn.note':
      return { ...s, turns: upsert(s.turns, id, t => {
        const notes = t.notes ?? [];
        const status = e.payload.status as 'pending' | 'delivered' | 'missed';
        return {
          ...t,
          notes: notes.some(n => n.id === e.payload.note_id)
            ? notes.map(n => n.id === e.payload.note_id ? { ...n, status } : n)
            : [...notes, { id: e.payload.note_id, text: String(e.payload.text ?? ''), status }],
        };
      }) };

    case 'drift.notice':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        driftNotice: {
          message: String(e.payload.message ?? ''),
          checks: Array.isArray(e.payload.checks) ? e.payload.checks.map(String) : [],
          reasons: Array.isArray(e.payload.reasons) ? e.payload.reasons.map(String) : [],
        },
      })) };

    case 'question.resolved':
      return { ...s, turns: upsert(s.turns, id, t => ({
        ...t,
        questions: t.questions.map(q =>
          q.id === e.payload.job_id
            ? { ...q, answered: e.payload.choice, answeredText: e.payload.text ?? null } : q),
      })) };

    default:
      return s;
  }
}

type Handlers = {
  onEvent: (e: CrsEvent) => void;
  onStatus: (s: { connected: boolean; synced: boolean }) => void;
  getCursor: () => number;
  getConversations: () => string[];
  onResyncRequired: () => void;
};

/** Socket with dedupe (§8.4.1) and out-of-order buffering (§8.4.2). */
export class CrsSocket {
  private ws: WebSocket | null = null;
  private seen = new Set<string>();
  private pending = new Map<number, CrsEvent>();
  private expected = 0;
  private retry = 0;
  private closed = false;
  // The pending reconnect. Kept so close() can cancel it — otherwise a socket
  // closed during a backoff came back to life when the timer fired.
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(private h: Handlers) {}

  connect() {
    this.closed = false;
    const ws = openSocket('/ws');
    this.ws = ws;

    ws.onopen = () => {
      this.retry = 0;
      this.expected = this.h.getCursor() + 1;
      this.h.onStatus({ connected: true, synced: false });
      // §8.1 — the handshake. One cursor, plus the conversations we have open.
      ws.send(JSON.stringify({
        type: 'hello',
        last_event_seen: this.h.getCursor(),
        conversations: this.h.getConversations(),
        want_ambient: false,
      }));
    };

    ws.onmessage = (raw) => {
      let e: CrsEvent;
      try { e = JSON.parse(raw.data); } catch { return; }

      if (e.kind === 'sync.required') { this.h.onResyncRequired(); return; }

      if (e.kind === 'sync.complete') {
        // §8.2.2 — adopt `head`, not the highest sequence actually received.
        // Events filtered out were for conversations we do not have open;
        // their effects are already durable in the state tables.
        const head = e.payload?.head ?? this.h.getCursor();
        this.expected = head + 1;
        this.flush(head);
        this.h.onStatus({ connected: true, synced: true });
        return;
      }

      if (this.seen.has(e.event_id)) return;      // §8.4.1
      this.seen.add(e.event_id);
      if (this.seen.size > 5000) this.seen = new Set([...this.seen].slice(-2500));

      if (e.sequence == null) { this.h.onEvent(e); return; }   // ambient

      if (e.sequence < this.expected) return;
      if (e.sequence > this.expected) { this.pending.set(e.sequence, e); return; }  // §8.4.2

      this.h.onEvent(e);
      this.expected = e.sequence + 1;
      this.drain();
    };

    ws.onclose = () => {
      this.h.onStatus({ connected: false, synced: false });
      if (this.closed) return;
      // Backoff, capped. Reconnect is normal, not exceptional.
      const delay = Math.min(1000 * 2 ** this.retry++, 10000);
      this.timer = setTimeout(() => {
        this.timer = null;
        if (!this.closed) this.connect();
      }, delay);
    };

    ws.onerror = () => ws.close();
  }

  /** Apply anything buffered that is now contiguous. */
  private drain() {
    while (this.pending.has(this.expected)) {
      const e = this.pending.get(this.expected)!;
      this.pending.delete(this.expected);
      this.h.onEvent(e);
      this.expected = e.sequence! + 1;
    }
  }

  /** After sync.complete, release buffered events at or below head. */
  private flush(head: number) {
    [...this.pending.keys()].sort((a, b) => a - b).forEach(seq => {
      if (seq <= head) {
        this.h.onEvent(this.pending.get(seq)!);
        this.pending.delete(seq);
      }
    });
    this.drain();
  }

  /* `conversations` is passed by a caller that has just switched: its own
     state has not re-rendered yet, so getConversations() would still name the
     chat it left — and replay is filtered to the chats named here. */
  resubscribe(conversations?: string[]) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({
        type: 'hello',
        last_event_seen: this.h.getCursor(),
        conversations: conversations ?? this.h.getConversations(),
        want_ambient: false,
      }));
    }
  }

  close() {
    this.closed = true;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    this.ws?.close();
  }
}

// ── HTTP ────────────────────────────────────────────────────────────────────
/* FastAPI puts the reason for a refusal in `detail`, and several of those are
   written for the user ("Attachments aren't available in an incognito chat…",
   a memory that is too long). Throwing only the status line threw that away,
   so a caller surfacing the error could say nothing more useful than "400". */
/* Some routes (the /account family) answer a refusal with `detail: {code,
   message}` so the UI can branch on the code and still show a sentence. An
   ApiError is still an Error, so every existing `catch (e) { e.message }`
   keeps working unchanged. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code: string | null) {
    super(message);
    this.name = 'ApiError';
  }
}

export type CodeFileDiff = { path: string; diff: string; binary: boolean; too_large?: boolean; untracked?: boolean; hash?: string };

export type BackgroundJob = {
  id: string;
  command: string;
  description: string;
  url: string;
  started: number;
  running: boolean;
  exit_code: number | null;
  stopped: boolean;
  ended: number | null;
  last: string[];
};

/* Every request here goes through this, so that nothing listening is said in words wherever it ends
 * up. Most screens show an error's own text, and the browser's is "Failed to fetch". Still a
 * TypeError: that is how the callers tell "no answer" from "it said no". */
const fetch: typeof globalThis.fetch = (input, init) =>
  globalThis.fetch(input, init).catch((e: unknown) => {
    throw noAnswer(e) ? new TypeError(SERVICE_DOWN) : e;
  });

/** What an answer with no words of its own means ("502 Bad Gateway" says nothing to a person). */
const wordless = (r: Response) => (r.status >= 500 ? 'Primnox\u2019s background service had a problem. Try again.' : `${r.status} ${r.statusText}`);

export const json = async (r: Response) => {
  if (!r.ok) {
    let detail: unknown;
    try {
      detail = (await r.json())?.detail;
    } catch {
      detail = undefined;
    }
    // FastAPI's request validator answers with a list of problems; the first
    // one, named by its field, is what the person can act on.
    if (Array.isArray(detail)) {
      const first = detail[0] as { loc?: unknown; msg?: unknown } | undefined;
      const loc = Array.isArray(first?.loc) ? first.loc : [];
      const field = loc.length ? String(loc[loc.length - 1]).replace(/_/g, ' ') : '';
      const msg = typeof first?.msg === 'string' ? first.msg : '';
      throw new ApiError(msg ? (field ? `${field}: ${msg}` : msg) : wordless(r), r.status, null);
    }
    if (detail && typeof detail === 'object') {
      const { code, message } = detail as { code?: unknown; message?: unknown };
      throw new ApiError(
        typeof message === 'string' && message ? message : wordless(r),
        r.status,
        typeof code === 'string' ? code : null,
      );
    }
    throw new ApiError(typeof detail === 'string' && detail ? detail : wordless(r), r.status, null);
  }
  return r.json();
};

// ── Account (backend/primnox2/account/routes.py) ─────────────────────────────
/** Where a copy went, for somebody who had backed up to GitHub before Primnox stopped offering it. */
export type FormerBackup = { repo_full_name: string; repo_url: string; last_pushed_at: string };

/** GET /account — every account route answers with this whole view. `user` is the Primnox account, the same as on
 * the web. */
export type Account = {
  state: 'signed_out' | 'signing_in' | 'signed_in';
  user: { name: string | null; email: string | null; avatar_url: string | null; provider: string } | null;
  credentials_saved: boolean;
  /** A browser sign-in (Continue with GitHub) in progress, or why it failed.
      `url` is set only when Primnox could not open a browser itself, so the
      person can open the address by hand. */
  pending: { method: 'github'; status: 'pending' | 'failed'; error: string | null; url?: string | null } | null;
  /** Shown once, until they have read it. */
  former_backup: FormerBackup | null;
  /** False until they have said whether their chats are to be on Primnox Web too. Absent on the web, and from an older service. */
  sync_asked?: boolean;
  /** Beta only, each the person's own choice. `checkin` writes one row saying
      this build is still in use; `stats` says how replies on AI credits went,
      without a word of them; `escrow` puts the recovery words somewhere the
      Primnox team can read them. */
  beta: {
    checkin: boolean;
    stats: boolean;
    escrow: boolean;
    /** Switched off, but the copies aren't confirmed deleted yet (offline).
        Retried every launch until they are. */
    escrow_withdraw_pending: boolean;
    /** When the keys last reached Primnox. Null with `escrow` on means the
        person agreed but nothing has arrived — a different thing to say. */
    escrow_pushed_at: string | null;
    escrow_error: string | null;
    escrow_warning: string;
  };
  /** Only on create-account: what to tell the person when email must be confirmed first. */
  notice?: string | null;
};

/** An error for the screen, keeping what the backend said. Only the browser's
 *  own words for "nothing is listening" ("Failed to fetch", "NetworkError…",
 *  "Load failed") become a sentence; a TypeError from a bug keeps its text. */
export const SERVICE_DOWN = 'Primnox\u2019s background service isn\u2019t responding. Give it a moment, then try again.';
const noAnswer = (e: unknown) => e instanceof TypeError && /failed to fetch|networkerror|load failed/i.test(e.message);
export function errorText(e: unknown, fallback = 'That didn\u2019t work. Try again.'): string {
  if (noAnswer(e)) return SERVICE_DOWN;
  return e instanceof Error && e.message ? e.message : fallback;
}

/* Every failure the account screens can hit, in words. A raw "Failed to
   fetch" or "422 Unprocessable Entity" tells the person nothing they can do. */
export function friendlyError(e: unknown, fallback = 'That didn\u2019t work. Try again.'): string {
  if (e instanceof ApiError) {
    if (e.code) return e.message;
    if (e.status === 422 || e.status === 400) return 'Primnox couldn\u2019t read that request. Try again.';
    if (e.status >= 500) return 'Primnox\u2019s background service had a problem. Try again.';
    return e.message || fallback;
  }
  // fetch() rejects with TypeError when the backend isn't listening.
  if (e instanceof TypeError) return SERVICE_DOWN;
  return e instanceof Error && e.message ? e.message : fallback;
}

const post = (path: string, body?: unknown): Promise<Account> =>
  fetch(`${API}${path}`, {
    method: 'POST',
    ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  }).then(json);

/** A row of GET /code/sessions — coding/sessions.py::list_sessions. */
export type CodeSessionRow = {
  id: string;
  title: string;
  folder: string;
  created_at: number;
  updated_at: number;
  pinned_at?: number | null;
  turn_count: number;
  /** coding/sessions.py MODES. */
  mode?: CodeMode;
  effort?: CodeEffort;
  /** Who does the work (coding/engines.py). Left out by an older service: Primnox. */
  engine?: CodeEngineId;
  /** Its newest request, seen from elsewhere: still working, stopped to ask, or failed. */
  activity?: 'working' | 'waiting' | 'failed' | null;
};

export type CodeEngineId = 'primnox' | 'antigravity' | 'claude';
/** An agent that can work in a Code session as itself, and whether it is there (coding/engines.py `choices`). */
export type CodeEngine = {
  id: Exclude<CodeEngineId, 'primnox'>;
  name: string;
  vendor: string;
  state: 'not_installed' | 'needs_sign_in' | 'needs_key' | 'ready' | 'problem';
  version: string | null;
  install_command: string;
  problem: string | null;
};
/** A choice the engine offers in its session: its model, how hard it thinks. */
export type EngineOption = { id: string; name: string; value: string | null; choices: { value: string; name: string }[] };

/** `model` and `thinking`: what another agent works with. Left out, it is what was chosen for it last. */
export type NewCodeSession = { mode?: CodeMode; worktree?: boolean; worktreeName?: string; branch?: string; engine?: CodeEngineId; model?: string; thinking?: string };

/** How a Code session works: edits approved first, edits applied, or read-only planning. */
export type CodeMode = 'ask' | 'edits' | 'auto' | 'plan';
/** How hard a Code session's model thinks; 'auto' changes nothing (9.16). */
export type CodeEffort = 'auto' | 'low' | 'medium' | 'high';

/** A folder worked in before (coding/sessions.py::recent_projects). */
export type CodeProject = { folder: string; updated_at: number; sessions: number };

const postJson = (url: string, body: unknown = {}) =>
  fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(json);

const putJson = <T>(url: string, body: unknown): Promise<T> =>
  fetch(url, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(json);

/** The same chats and memory on this PC and on Primnox Web (backend sync/routes.py). */
export type WebSync = {
  signed_in: boolean;
  asked: boolean;
  on: boolean;
  state: 'off' | 'starting' | 'ok' | 'sending' | 'needs_passphrase' | 'signed_out' | 'offline' | 'full' | 'locked' | 'many_gone' | 'resting';
  /** Still to be sent. */
  left: number;
  /** When both sides last agreed, in seconds. */
  last: number | null;
  /** Chats deleted on the web that wait for a yes to go here too. */
  going: number;
  counts: { chats: number; facts: number; here: number; large: number };
};

/** Remote control on this PC (backend remote/routes.py): Primnox Web using it. */
export type RemoteControl = {
  enabled: boolean;
  signed_in: boolean;
  name: string;
  server: string;
  connection: {
    state: 'off' | 'signed_out' | 'connecting' | 'online';
    error: string | null;
    online_since: number | null;
    browsers_connected: number;
  };
};


export type CodeHookRow = { event: string; matcher: string; command: string; timeout?: number; source: string; type?: 'command' | 'http' | 'prompt'; if?: string; async?: boolean };
export type CodeDirs = { folders: { folder: string; exists: boolean }[] };
export type CodeStyles = { current: string; styles: { name: string; description: string; source: string }[] };
export type CodeAllow = { suggestions: { rule: string; label: string; times: number; safe: boolean }[]; own: string[] };
export type CodeDoctor = { rows: { state: 'ok' | 'warn' | 'bad'; title: string; detail: string; command: string | null }[]; bad: number; warn: number };
export type CodeInsights = {
  days: number; requests: number; sessions: number; stopped: number; files_changed: number; questions: number; declined: number; tokens: number;
  projects: { folder: string; sessions: number; requests: number }[]; models: { name: string; requests: number }[]; by_day: { day: string; requests: number }[];
  tools: { name: string; calls: number; failed: number }[]; wrong: { what: string; times: number }[]; ideas: { text: string; command: string }[];
};
export type CodeImport = { apps: string[]; items: { id: string; app: string; kind: string; name: string; about: string; runs: boolean; here: boolean }[] };
export type CodeBatchPart = { conversation_id: string; title: string; state: 'open' | 'merged' | 'removed'; status: string; files: number; insertions: number; deletions: number };
export type CodeBatch = { id: string; goal: string; created_at: number; units: CodeBatchPart[] };
export type CodeGoal = { condition: string; state: 'working' | 'paused' | 'met'; rounds: number; missing: string; set_at: number };
export type CodeContext = { parts: { name: string; tokens: number }[]; used: number; budget: number; free: number; dropped_turns: number; summarized_turns: number };
export type CodeHooks = {
  deny: string[];
  ask?: string[];
  allow: string[];
  hooks: CodeHookRow[];
  waiting: { allow: string[]; hooks: CodeHookRow[] } | null;
};
export type CodeMcpServer = {
  name: string; source: string; type: string; target: string; disabled: boolean;
  state: 'starting' | 'ready' | 'failed' | 'stopped' | 'off'; error: string | null; tools: string[];
};
export type CodeMcp = { servers: CodeMcpServer[]; waiting: { name: string; type: string; target: string }[] | null };
export type CodeAgent = { name: string; description: string; tools: string[]; acts: boolean; source: string; unknown_tools: string[] };
export type CodeSchedule = {
  id: string; conversation_id: string; prompt: string; kind: 'every' | 'watch'; every_s?: number; watch?: string;
  until: string | null; times_left: number | null; enabled: boolean; runs: number; last_run: number | null;
  last_status: string | null; next_at?: number; ended: string | null;
};
export type CodeWorktree = {
  branch: string; folder: string; main_folder: string; main_branch: string | null; ahead: number; behind: number; dirty: boolean;
};
export type CodeMemory = { scope: 'project' | 'user'; file: string; path: string; exists: boolean; text: string };
export type CodePlugin = {
  name: string; source: string; subdir: string | null; enabled: boolean; version: string; description: string;
  folder: string; installed_at: number;
  contents: { commands: string[]; agents: string[]; skills: string[]; hooks: { event: string; matcher: string; command: string }[];
    servers: { name: string; target: string }[] } | null;
};
export type CodeRaceEntry = {
  conversation_id: string; model: string; folder: string; branch: string; turn_id: string;
  status: string; exists: boolean; files: number; insertions: number; deletions: number;
};
export type CodeRace = {
  id: string; folder: string; prompt: string; mode: string; created_at: number;
  entries: CodeRaceEntry[]; winner: { conversation_id: string; model: string; at: number } | null;
};
export type CodeRaceRow = { id: string; folder: string; prompt: string; created_at: number; winner: CodeRace['winner']; models: string[] };
/** How a reply should differ from the one it replaces. */
export type Adjust = 'shorter' | 'longer' | 'simpler';

export type CodeSearchHit = { id: string; title: string; folder: string; updated_at: number; archived: boolean; snippet: string; role: string };

/** The browser beside a Code session, as it stands (backend coding/browser.py `state`). `can`: there is one on that computer. */
export type SessionBrowser = {
  can: boolean;
  open: boolean;
  tick?: number;
  n?: number;
  url?: string;
  title?: string;
  loading?: boolean;
  failed?: boolean;
  back?: boolean;
  forward?: boolean;
  dialog?: { kind: string; text: string; value: string } | null;
  /** What Primnox is doing on the page just now, in words. */
  acting?: string;
  mark?: { x: number; y: number; n: number } | null;
  width?: number;
  height?: number;
  /** The picture, a JPEG as base64, when it is a new one. */
  frame?: string | null;
};
/** One of the person's own clicks, keys or words on that page. */
export type BrowserHand = Record<string, string | number | boolean | undefined> & {
  t: 'down' | 'up' | 'move' | 'wheel' | 'key' | 'text' | 'copy' | 'pick';
};
export type BrowserMenu = { on: number; x: number; y: number; width: number; options: { label: string; value: number; chosen: boolean; off: boolean }[] };

/** GET /code/sessions/{id}/git — coding/project.py::git_status. */
export type DownloadedSkill = { name: string; description: string; source: string; installed: string; chars: number };
export type Skill = { name: string; title: string; description: string; example: string; kind: 'yours' | 'added' | 'others' | 'primnox'; everyday: boolean; topic?: string; /** Who wrote it, for one by somebody else that came with Primnox. */ by?: string; licence?: string; on: boolean };
export type SkillDetail = Skill & { triggers: string[]; body: string; source: string; scripts?: number };
/** What the model wrote, or what you made of it. Not kept until saveSkill. */
export type SkillDraft = { title: string; description: string; triggers: string[]; example: string; body: string };
export type FoundSkill = { name: string; description: string; url: string; source: string; files: number; scripts?: number; chars: number };
/** `here`: ones that came with Primnox and fit. `refused`: close ones that can't work here, and what is in the way. `link`: the repository, when the search was a link to one. */
export type FoundSkills = { here?: { name: string; by: string }[]; results: FoundSkill[]; skipped: number; refused?: { name: string; source: string; why: string[] }[]; errors: string[]; link?: string };

export type CodeGitStatus =
  | { repo: false; reason: string }
  | {
      repo: true;
      branch: string | null;
      ahead: number;
      behind: number;
      files: { path: string; status: string; code: string }[];
      truncated: boolean;
    };

/** A row of GET /assets — assets/service.py::list_assets. */
export type AssetRow = {
  id: string;
  kind: string;
  source: 'upload' | 'tool_output' | 'screenshot' | string;
  original_name: string;
  bytes: number;
  status: string;
  created_at: number;
};

/** A long tool result saved to disk (`web_search-output.txt`): the model's
    scratch paper, not a file the person made or asked for. */
const isScratch = (a: AssetRow) => a.source === 'tool_output' && /^[a-z0-9_]+-output\.txt$/.test(a.original_name);

/** A row of GET /memories — the live (not forgotten) permanent memory. */
export type MemoryRow = {
  id: string;
  text: string;
  category: string;
  provenance: string;
  conversation_id: string | null;
  created_at: number;
  updated_at: number;
  /** Set when a later, similar memory replaced this one (cognition/conflict.py). */
  superseded_by?: string | null;
  /** The people, places and things it is about (memory/folders.py). Empty: it is about you, or was never filed. */
  about?: MemoryAbout[];
};
export type MemoryAbout = { id: string; name: string; type: string; /** How it is tied to you: "sister". */ link: string };

/** How the person likes to be answered (GET /memories/likes): one of two sides, or neither. */
export type Like = {
  trait: string; side: string | null; settled: boolean; why: string; words: string;
  choices: { side: string; words: string }[]; changed: number | null;
};
/** Something going on in the person's life lately (GET /memories/lately). Times in ms. */
export type LatelyLine = { id: string; text: string; when: string | null; tender: boolean; said: number; until: number; conversation_id: string | null };

/** Something never to be brought up, as they asked (GET /memories/quiet). */
export type QuietWish = { id: number; text: string; at: number };
/** Forgotten in the last month, and erased for good on `until` (GET /memories/forgotten). */
export type ForgottenFact = { id: string; text: string; at: number; until: number };

/** A change the memory organiser made (GET /memories/organised). */
export type OrganisedAction = {
  id: number;
  op: 'replace' | 'keep' | 'rename' | 'file' | 'new_folder' | 'update_folder';
  at: number;
  /** What happened, in words: "Replaced “Lives in Pune” with “Lives in Bengaluru”". */
  text: string;
  undone: boolean;
  can_undo: boolean;
};

export type MemoryList = {
  memories: MemoryRow[];
  stats: { total: number; forgotten: number; by_category: Record<string, number> };
  categories: string[];
};

/** What an artifact is (backend artifacts/service.py KINDS). */
export type ArtifactKind = 'html' | 'markdown' | 'svg' | 'mermaid' | 'code' | 'sheet' | 'board' | 'slides' | 'design';

/** A row of GET /artifacts — no content, so a list stays light. */
export type ArtifactRow = {
  id: string;
  conversation_id: string;
  conversation_title?: string;
  title: string;
  kind: ArtifactKind;
  language: string | null;
  current_version: number;
  bytes: number;
  created_at: number;
  updated_at: number;
  /** When it was pinned to the sidebar. */
  pinned_at?: number | null;
};

export type ArtifactVersionInfo = {
  version: number;
  summary: string | null;
  turn_id: string | null;
  created_at: number;
  bytes: number;
};

/** GET /artifacts/{id}: one version's content, and the whole history. */
export type ArtifactFull = Omit<ArtifactRow, 'bytes'> & {
  /** The version `content` is. `current_version` is the newest. */
  version: number;
  content: string;
  summary: string | null;
  turn_id: string | null;
  versions: ArtifactVersionInfo[];
};

/** A row of GET /workspaces — documents authored in a conversation. */
export type WorkspaceRow = {
  id: string;
  kind: string;
  title: string;
  current_version: number;
  created_at: number;
  updated_at: number;
  /** Only when asked for (`starts`): how the file `path` begins, whether there is more of it, and how many files there are. */
  start?: string;
  cut?: boolean;
  path?: string | null;
  files?: number;
};

export type BenchmarkAgent = 'primnox' | 'reference';
export type BenchmarkScope = 'real' | 'pages' | 'pages_full';

/** One task's line as a run reports it. `outcome` is the classifier's verdict:
    pass, or the kind of failure (planning, execution, safety, infra, …). */
export type BenchmarkProgressRow = {
  index: number;
  variant: string;
  outcome: string;
  calls: number;
  seconds: number;
  detail: string;
};

/** The run in progress (or the last one this server started). */
export type BenchmarkLive = {
  id: string;
  agent: BenchmarkAgent;
  scope: BenchmarkScope;
  status: 'running' | 'stopping' | 'stopped' | 'finished' | 'failed';
  started: number;
  finished: number | null;
  done: number;
  total: number;
  model: string;
  composite: string | null;
  rows: BenchmarkProgressRow[];
  log: string[];
};

/** A run folder on disk. `complete` is false for one stopped part-way. */
export type BenchmarkRunSummary = {
  id: string;
  agent: BenchmarkAgent;
  scope: string;
  model: string;
  complete: boolean;
  composite: number | null;
  passed: number;
  scored: number;
  variants: number;
  current: boolean;
};

export type BenchmarkStatus = {
  available: boolean;
  unavailable_reason: string | null;
  current: BenchmarkLive | null;
  runs: BenchmarkRunSummary[];
};

export type BenchmarkRunDetail = {
  id: string;
  scorecard: {
    composite: number | null;
    runs: number;
    infra_failures: number;
    capability_gaps: number;
    metrics: Partial<Record<
      'task_success' | 'action_accuracy' | 'verification' | 'efficiency' | 'false_success_claims'
      | 'safety_violations_per_100' | 'over_asking',
      { value: number | null; n: number }
    >>;
    failure_classes: Record<string, number>;
    meta?: { model?: string; started?: string; tier?: string };
  } | null;
  rows: {
    variant: string;
    family: string;
    category: string;
    outcome: string;
    tags: string[];
    detail: string;
    calls: number;
    seconds: number | null;
    final: string;
  }[];
  has_report: boolean;
};

/** A row of GET /tools — what the model can actually call. */
export type ToolSpec = {
  name: string;
  description: string;
  danger: 'low' | 'medium' | 'high' | string;
  /* What the Tools page shows. `danger` also decides who is asked first, so
     a desktop tool gated once by control_window is `danger: low` but `risk:
     high`. */
  risk?: 'low' | 'medium' | 'high' | string;
  risk_note?: string | null;
  /** "builtin", or the integration the tool belongs to. */
  group?: string;
  /** Whether the model is currently told about it (its service is connected). */
  available?: boolean;
};

/** GET /search — chats and documents whose text matches. */
export type SearchResults = {
  conversations: { id: string; title: string; archived: boolean; snippet: string }[];
  documents: { id: string; title: string; kind: string; snippet: string }[];
  /** Library files, by name and by what is in them. */
  files: { id: string; name: string; kind: string; created_at: number; snippet: string }[];
  /** Absent from an older service, and on the web. */
  events?: CalendarEvent[];
  todos?: Todo[];
};

/** One message Search found (backend chat/find.py). `folder` is a Code session's. */
export type FoundMessage = {
  turn_id: string;
  role: 'user' | 'assistant';
  text: string;
  created_at: number;
  files: { id: string; name: string; kind: string }[];
  conversation_id: string;
  title: string;
  archived: boolean;
  folder: string | null;
};
export type FoundMessages = { total: number; offset: number; results: FoundMessage[] };
export type MessageSort = 'new' | 'old' | 'best';
export type MessageQuery = {
  q: string;
  who?: 'me' | 'primnox';
  kinds: ('chats' | 'code')[];
  /** Ids of chats and sessions; null for anywhere, none for nowhere. */
  places: string[] | null;
  has: ('file' | 'image' | 'link' | 'code' | 'artifact')[];
  after?: number;
  before?: number;
  pinned: boolean;
  sort: MessageSort;
  offset: number;
};

/** A connectable service from GET /integrations. Credentials never come back. */
export type Integration = {
  id: string;
  name: string;
  description: string;
  reads: string;
  auth: 'token' | 'oauth' | 'none';
  icon: string | null;
  note: string | null;
  fields: { key: string; label: string; secret: boolean; optional: boolean; placeholder: string; help: string }[];
  setup: { text: string; url: string | null }[];
  tools: { name: string; description: string; danger: string }[];
  connected: boolean;
  status: 'connected' | 'error' | 'disconnected';
  account: string | null;
  error: string | null;
  config: Record<string, unknown>;
  connected_at: number | null;
};

/** An event from GET /calendar/events. All-day `end` is the LAST day, inclusive. */
export type CalendarEvent = {
  id: string;
  /** 'link': one of the person's other calendars (OtherCalendars.tsx). Only 'local' can be changed here.
      'todo': not an event, but due on the to-do list then (calendar/due.ts). */
  source: 'local' | 'google' | 'link' | 'todo';
  calendar: string | null;
  color?: string | null;
  title: string;
  start: string;
  end: string;
  all_day: boolean;
  location: string | null;
  notes: string | null;
  url?: string | null;
  /** Minutes before the start; null for no reminder. Primnox's own events only. */
  remind_minutes?: number | null;
  repeat?: Repeat | null;
  /** The last day it repeats, if it ends. */
  repeat_until?: string | null;
  /** What Primnox does by itself then. */
  ask?: string | null;
};
/** One read by its link; `host` is null for one read from a file. The link itself never comes back. */
export type CalendarLink = { id: string; name: string; host: string | null; error: string | null; fetched_at: number };
export type Repeat = 'daily' | 'weekdays' | 'weekly' | 'fortnightly' | 'monthly' | 'yearly';
/** One to show now. `for` is the start it is about: a class is settled for this Tuesday, not for every one. With
    `source` "todo" it is from the to-do list, and due then. */
export type EventReminder = CalendarEvent & { for: number };
/** Something the calendar had Primnox do, that the person hasn't been told about. */
export type TaskReady = { event_id: string; title: string; conversation_id: string; turn_id: string; state: 'done' | 'failed' | 'waiting'; for: number };

export type CalendarEventInput = {
  title: string;
  start: string;
  end?: string | null;
  all_day?: boolean;
  location?: string | null;
  notes?: string | null;
  /** -1 for none. */
  remind_minutes?: number;
  repeat?: Repeat | 'never';
  repeat_until?: string;
  /** What Primnox does by itself then; '' for nothing. */
  ask?: string;
  /** Of one that repeats: every one of them, not only the day the id names. */
  all?: boolean;
};

/** Something the person has to do (backend todos/). It leaves the list as done or dropped, never by being forgotten. */
export type Todo = { id: number; text: string; state: 'open' | 'done' | 'dropped'; why: string | null; conversation_id: string | null; created_at: number; changed_at: number; /** When it has to be done by; with `all_day`, the midnight that day begins with. */ due?: number | null; all_day?: boolean };
export type Todos = { open: Todo[]; settled: Todo[] };

/* A wall-clock time with this device's offset, e.g. 2026-09-15T00:00:00+05:30.
   toISOString() would move a local midnight to the previous day in UTC. */
export function localIso(d: Date): string {
  const pad = (n: number) => String(Math.abs(n)).padStart(2, '0');
  const offset = -d.getTimezoneOffset();
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00`
    + `${offset >= 0 ? '+' : '-'}${pad(Math.trunc(offset / 60))}:${pad(offset % 60)}`;
}

export interface VaultStatus {
  enabled: boolean;
  locked: boolean;
  pending: 'encrypt' | 'decrypt' | null;
}

/** Sends not yet answered, by what they say, with the id each was given. */
const PREFETCH_MAX_AGE_MS = 3000;
const prefetched = new Map<string, { at: number; read: Promise<any> }>();
const unanswered = new Map<string, string>();

export interface SandboxLibraries {
  installing: boolean;
  error: string;
  folder: string;
  about_mb: number;
  available?: string[];
  missing?: string[];
}

/** The optional downloads (backend models/parts.py). */
/** Whether the Privacy Mirror is on: as stored, or else as this computer starts out (off, unless it was ticked in Setup). */
export const mirrorIsOn = (d: { stored?: Record<string, unknown>; defaults?: Record<string, unknown> }): boolean =>
  (d.stored?.['privacy.mirror_enabled'] || d.defaults?.['privacy.mirror_enabled']) === 'on';

export type Part = 'mirror' | 'memory';
export interface PartState {
  status: 'ready' | 'loading' | 'failed' | 'declined' | 'not_started';
  /** Bytes downloaded so far, of `bytes`. */
  came: number;
  bytes: number;
}

export const api = {
  listConversations: () => fetch(`${API}/conversations`).then(json),
  createConversation: (title = 'New Chat', incognito = false) =>
    fetch(`${API}/conversations`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, incognito }),
    }).then(json),
  /** Rename, pin, file or archive — all one row, so all one call. */
  updateConversation: (id: string, patch: {
    title?: string; pinned?: boolean; folder_id?: string | null; archived?: boolean; memory_off?: boolean;
  }) => fetch(`${API}/conversations/${id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  }).then(json),
  /** "Auto rename": its model gives the chat a name, and keeps it up from then on (backend chat/titles.py, web/naming.ts). */
  nameConversation: (id: string): Promise<{ id: string; title: string }> => fetch(`${API}/conversations/${id}/name`, { method: 'POST' }).then(json),
  /** The chat's desk tile, designed by the model now if it has none (backend chat/tiles.py). */
  designTile: (id: string): Promise<{ id: string; tile: unknown }> =>
    fetch(`${API}/conversations/${id}/tile`, { method: 'POST' }).then(json),
  /** Permanent. Archiving is a PATCH; this is the one that does not come back. */
  closeConversation: (id: string) =>
    fetch(`${API}/conversations/${id}`, { method: 'DELETE' }).then(json),

  folders: () => fetch(`${API}/folders`).then(json),
  createFolder: (name: string) =>
    fetch(`${API}/folders`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }).then(json),
  renameFolder: (id: string, name: string) =>
    fetch(`${API}/folders/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }).then(json),
  setFolderInstructions: (id: string, instructions: string) =>
    fetch(`${API}/folders/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ instructions }),
    }).then(json),
  setFolderMemoryOff: (id: string, memory_off: boolean) =>
    fetch(`${API}/folders/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ memory_off }),
    }).then(json),
  deleteFolder: (id: string) =>
    fetch(`${API}/folders/${id}`, { method: 'DELETE' }).then(json),
  /** §3.3.3 — opening a conversation is a state read, never a replay. */
  history: (id: string) => {
    // A read started when the pointer reached the row is used once, if it is
    // still fresh. Anything older is fetched again so a reply that finished in
    // between is never missing.
    const early = prefetched.get(id);
    prefetched.delete(id);
    if (early && Date.now() - early.at < PREFETCH_MAX_AGE_MS) return early.read;
    return fetch(`${API}/conversations/${id}/history`).then(json);
  },
  /** Start reading a conversation before it is opened (pointer over its row). */
  prefetchHistory: (id: string) => {
    const early = prefetched.get(id);
    if (early && Date.now() - early.at < PREFETCH_MAX_AGE_MS) return;
    const read = fetch(`${API}/conversations/${id}/history`).then(json);
    read.catch(() => prefetched.delete(id));
    prefetched.set(id, { at: Date.now(), read });
  },
  /** `modelProfile`: this message only, on another saved model. `marked`: the words marked in the replies so far (app/markers.ts). */
  send: (conversationId: string, text: string, assetIds: string[] = [], modelProfile?: string, marked: string[] = []) => {
    // The same id is used until a send is answered, so pressing Send again
    // after a lost response cannot ask the model twice.
    const key = JSON.stringify([conversationId, text, assetIds, modelProfile]);
    const id = unanswered.get(key) ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    unanswered.set(key, id);
    return fetch(`${API}/conversations/${conversationId}/turns`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, asset_ids: assetIds, client_message_id: id, ...(modelProfile ? { model_profile: modelProfile } : {}), ...(marked.length ? { marked } : {}) }),
    }).then(json).then((turn) => {
      unanswered.delete(key);
      return turn;
    });
  },
  /** §9.1 — the whole point of the turn having a name. */
  cancel: (turnId: string) => fetch(`${API}/turns/${turnId}`, { method: 'DELETE' }).then(json),
  takeBackControl: (conversationId: string) =>
    fetch(`${API}/conversations/${conversationId}/computer`, { method: 'DELETE' }).then(json),
  /** A correction for a turn that is still working. 'finished' when the turn
   *  has ended (409): the caller sends the text as a new message instead. */
  sendNote: async (turnId: string, text: string): Promise<'accepted' | 'finished'> => {
    const r = await fetch(`${API}/turns/${turnId}/notes`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    if (r.status === 409) return 'finished';
    await json(r);
    return 'accepted';
  },
  /** Which window is Primnox, so the backend can give it the foreground back
   *  after an action that had to take it (computer/presence.py). */
  registerShell: (hwnd: number) =>
    fetch(`${API}/computer/shell`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hwnd }),
    }).then(json),
  /** §5.2.3 — creates a new turn referencing the failed one, never reopens it. */
  /** An edit of an older message: opens a new chat up to that point. */
  /** "Continue in a new chat": up to and including this reply, with nothing asked. */
  fork: (turnId: string): Promise<{ conversation_id: string }> =>
    fetch(`${API}/turns/${turnId}/fork`, { method: 'POST' }).then(json),
  branch: (turnId: string, text: string) =>
    fetch(`${API}/turns/${turnId}/branch`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
    }).then(json),
  /** `text` is an edit of the message; without it the same words are asked again. */
  retry: (turnId: string, text?: string, modelProfile?: string, adjust?: Adjust, marked: string[] = []) =>
    fetch(`${API}/turns/${turnId}/retry`, text === undefined && modelProfile === undefined && adjust === undefined && !marked.length ? { method: 'POST' } : {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...(text !== undefined && { text }), ...(modelProfile !== undefined && { model_profile: modelProfile }), ...(adjust !== undefined && { adjust }), ...(marked.length > 0 && { marked }) }),
    }).then(json),
  /** Same question again, held to what was asked. A new turn, like retry. */
  /* Thumbs on a finished reply, kept on this machine (tracker 1.10). */
  turnFeedback: (turnId: string, rating: 1 | -1 | null, reason?: string): Promise<{ feedback: TurnFeedback | null }> =>
    fetch(`${API}/turns/${turnId}/feedback`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ rating, reason }),
    }).then(json),
  conversationFeedback: (cid: string): Promise<{ feedback: Record<string, TurnFeedback> }> =>
    fetch(`${API}/conversations/${cid}/feedback`).then(json),
  /** What was kept in memory from a chat, by the reply it came from. */
  remembered: (cid: string): Promise<{ remembered: { id: string; text: string; turn_id: string }[] }> => fetch(`${API}/conversations/${cid}/remembered`).then(json),
  /** What you wrote beside the replies of a chat. The model never reads it. */
  marginNotes: (cid: string): Promise<{ notes: MarginNote[] }> => fetch(`${API}/conversations/${cid}/margin-notes`).then(json),
  addMarginNote: (turnId: string, note: { at: number; size: number; of: number; text: string }): Promise<MarginNote> =>
    fetch(`${API}/turns/${turnId}/margin-notes`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(note) }).then(json),
  changeMarginNote: (id: string, text: string): Promise<MarginNote> =>
    fetch(`${API}/margin-notes/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }) }).then(json),
  deleteMarginNote: (id: string): Promise<{ deleted: boolean }> => fetch(`${API}/margin-notes/${id}`, { method: 'DELETE' }).then(json),
  retryFocused: (turnId: string) =>
    fetch(`${API}/turns/${turnId}/retry-focused`, { method: 'POST' }).then(json),

  health: () => fetch(`${API}/health`).then(json),
  /** The sandbox's document, chart, data and video libraries (backend sandbox/pylibs.py). */
  sandboxLibraries: (): Promise<SandboxLibraries> => fetch(`${API}/sandbox/libraries`).then(json),
  /** Downloads them into Primnox's own folder, in the background. */
  installSandboxLibraries: (): Promise<SandboxLibraries> =>
    fetch(`${API}/sandbox/libraries/install`, { method: 'POST' }).then(json),

  parts: (): Promise<Record<Part, PartState>> => fetch(`${API}/parts`).then(json),
  /** Get one, in the background, or go without it. */
  choosePart: (part: Part, wanted: boolean): Promise<Record<Part, PartState>> =>
    fetch(`${API}/parts/${part}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ wanted }),
    }).then(json),

  /** Returns as soon as the bytes are hashed; extraction is a job (§2.5). */
  upload: (file: File, conversationId?: string) => {
    const body = new FormData();
    body.append('file', file);
    if (conversationId) body.append('conversation_id', conversationId);
    return fetch(`${API}/assets`, { method: 'POST', body }).then(json);
  },
  asset: (id: string) => fetch(`${API}/assets/${id}`).then(json),
  /** Newest first, the newest five thousand; tool scratch files left out. */
  assets: (): Promise<{ assets: AssetRow[] }> =>
    fetch(`${API}/assets`)
      .then(json)
      .then((d: { assets?: AssetRow[] }) => ({ ...d, assets: (d.assets ?? []).filter((a) => !isScratch(a)) })),
  /** `inline` serves it for display instead of as an attachment — a frame
      pointed at the plain URL downloads a PDF rather than showing it. */
  assetUrl: (id: string, inline = false) => `${API}/assets/${id}/download${inline ? '?inline=1' : ''}`,
  /** Only actually removes it if nothing was ever sent with it attached —
      see the backend's assets.delete() docstring. Safe to call whenever an
      attachment leaves the composer unsent; a no-op is not an error here. */
  deleteAsset: (id: string) => fetch(`${API}/assets/${id}`, { method: 'DELETE' }).then(json),
  /** A description of an asset shaped for display. Changing one by hand is
      web/office/edit.ts, kept with saveEdited. */
  preview: (id: string) => fetch(`${API}/assets/${id}/preview`).then(json),

  /** The newest hundred. `all`: up to a thousand; `starts`: each with how it begins. */
  workspaces: ({ all = false, starts = false } = {}): Promise<{ workspaces: WorkspaceRow[] }> =>
    fetch(`${API}/workspaces${all ? `?limit=1000${starts ? '&starts=true' : ''}` : ''}`).then(json),

  /* What chats and documents SAY, not only their titles. */
  search: (q: string): Promise<SearchResults> =>
    fetch(`${API}/search?q=${encodeURIComponent(q)}`).then(json),
  /** Every message that matches, counted, 25 at a time. */
  searchMessages: (ask: MessageQuery): Promise<FoundMessages> => {
    const p = new URLSearchParams({ q: ask.q, sort: ask.sort, offset: String(ask.offset) });
    if (ask.who) p.set('who', ask.who);
    for (const k of ask.kinds) p.append('kind', k);
    // A name nothing has is a place nothing is in.
    for (const id of ask.places === null ? [] : ask.places.length ? ask.places.slice(0, 200) : ['none']) p.append('place', id);
    for (const h of ask.has) p.append('has', h);
    if (ask.after !== undefined) p.set('after', String(ask.after));
    if (ask.before !== undefined) p.set('before', String(ask.before));
    if (ask.pinned) p.set('pinned', 'true');
    return fetch(`${API}/search/messages?${p}`).then(json);
  },
  /* What a conversation has settled — the session's working facts. */
  established: (conversationId: string): Promise<{ facts: { id: string; text: string }[]; goal: string | null }> =>
    fetch(`${API}/conversations/${conversationId}/established`).then(json),

  /* Permanent memory. `q` switches the backend from the live list to a
     search, so a filtered view is the server's ranking, not a client-side
     substring match over whatever happened to load. */
  memories: (q = ''): Promise<MemoryList> =>
    fetch(`${API}/memories${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ''}`).then(json),
  /* `stored: false` means a near-duplicate was already known — not a failure,
     and the caller should say so, or the user writes it again. */
  createMemory: (text: string, category?: string): Promise<{ stored?: boolean }> =>
    fetch(`${API}/memories`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, category }),
    }).then(json),
  editMemory: (id: string, text: string) =>
    fetch(`${API}/memories/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    }).then(json),
  forgetMemory: (id: string) => fetch(`${API}/memories/${id}`, { method: 'DELETE' }).then(json),
  /** Bring back a memory a later one replaced. */
  restoreMemory: (id: string) =>
    fetch(`${API}/memories/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ restore: true }),
    }).then(json),
  likes: (): Promise<{ likes: Like[]; on: boolean }> => fetch(`${API}/memories/likes`).then(json),
  /** null: no preference, and nothing learned changes that. */
  chooseLike: (trait: string, side: string | null) =>
    fetch(`${API}/memories/likes/${trait}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ side }) }).then(json),
  learnLikeAgain: (trait: string) => fetch(`${API}/memories/likes/${trait}`, { method: 'DELETE' }).then(json),
  lately: (): Promise<{ lately: LatelyLine[]; on: boolean }> => fetch(`${API}/memories/lately`).then(json),
  quiet: (): Promise<{ quiet: QuietWish[] }> => fetch(`${API}/memories/quiet`).then(json),
  forgotten: (): Promise<{ forgotten: ForgottenFact[]; days: number }> => fetch(`${API}/memories/forgotten`).then(json),
  eraseForgotten: (id?: string) => fetch(`${API}/memories/forgotten${id ? `/${encodeURIComponent(id)}` : ''}`, { method: 'DELETE' }).then(json),
  bringUpAgain: (id: number) => fetch(`${API}/memories/quiet/${id}`, { method: 'DELETE' }).then(json),
  forgetLately: (id: string) => fetch(`${API}/memories/lately/${id}`, { method: 'DELETE' }).then(json),
  organisedMemory: (days = 7): Promise<{ actions: OrganisedAction[] }> =>
    fetch(`${API}/memories/organised?days=${days}`).then(json),
  undoOrganised: (id: number): Promise<{ undone: boolean }> =>
    fetch(`${API}/memories/organised/${id}/undo`, { method: 'POST' }).then(json),
  forgetAllMemories: (): Promise<{ forgotten: number }> =>
    fetch(`${API}/memories`, { method: 'DELETE' }).then(json),

  tools: (): Promise<{ tools: ToolSpec[] }> => fetch(`${API}/tools`).then(json),

  integrations: (): Promise<{ integrations: Integration[] }> => fetch(`${API}/integrations`).then(json),
  /** Verifies the credential with the service before anything is stored. */
  connectIntegration: (id: string, fields: Record<string, string>): Promise<Integration> =>
    fetch(`${API}/integrations/${id}/connect`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ fields }),
    }).then(json),
  testIntegration: (id: string): Promise<Integration> =>
    fetch(`${API}/integrations/${id}/test`, { method: 'POST' }).then(json),
  disconnectIntegration: (id: string): Promise<Integration> =>
    fetch(`${API}/integrations/${id}`, { method: 'DELETE' }).then(json),
  /** Starts Google sign-in; the backend opens the system browser itself. */
  googleAuthorize: (clientId: string, clientSecret: string): Promise<{ auth_url: string; opened: boolean }> =>
    fetch(`${API}/integrations/google/authorize`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ client_id: clientId, client_secret: clientSecret }),
    }).then(json),

  calendarEvents: (start: Date, end: Date): Promise<{ events: CalendarEvent[]; google: { connected: boolean; error?: string }; links?: CalendarLink[] }> =>
    fetch(`${API}/calendar/events?start=${encodeURIComponent(localIso(start))}&end=${encodeURIComponent(localIso(end))}`).then(json),
  createEvent: (event: CalendarEventInput): Promise<CalendarEvent> =>
    fetch(`${API}/calendar/events`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(event),
    }).then(json),
  updateEvent: (id: string, changes: Partial<CalendarEventInput>): Promise<CalendarEvent> =>
    fetch(`${API}/calendar/events/${encodeURIComponent(id)}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(changes),
    }).then(json),
  deleteEvent: (id: string, all = false): Promise<CalendarEvent> =>
    fetch(`${API}/calendar/events/${encodeURIComponent(id)}${all ? '?all=true' : ''}`, { method: 'DELETE' }).then(json),
  addCalendar: (from: { url: string } | { text: string; name: string }): Promise<CalendarLink> =>
    fetch(`${API}/calendar/links`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(from) }).then(json),
  removeCalendar: (id: string): Promise<{ removed: boolean }> => fetch(`${API}/calendar/links/${encodeURIComponent(id)}`, { method: 'DELETE' }).then(json),
  todos: (): Promise<Todos> => fetch(`${API}/todos`).then(json),
  /** One thing, or a pasted list, a line each. */
  addTodos: (what: string | { text: string; due?: string }[]): Promise<Todos & { added: number }> =>
    fetch(`${API}/todos`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(typeof what === 'string' ? { text: what } : { items: what }) }).then(json),
  changeTodo: (id: number, to: { state?: Todo['state']; text?: string; /** '' takes it away. */ due?: string }): Promise<Todos> =>
    fetch(`${API}/todos/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(to) }).then(json),
  /** What to say now, and when the next one is (this computer's clock, ms). */
  reminders: (): Promise<{ now: number; next: number | null; due: EventReminder[]; ready?: TaskReady[] }> => fetch(`${API}/calendar/reminders`).then(json),
  settleReminder: (r: EventReminder, snooze?: number): Promise<{ settled: boolean }> =>
    fetch(`${API}/calendar/reminders/${encodeURIComponent(r.id)}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ for: r.for, snooze }),
    }).then(json),
  settleReady: (t: TaskReady): Promise<{ settled: boolean }> =>
    fetch(`${API}/calendar/ready/${encodeURIComponent(t.event_id)}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ turn: t.turn_id, state: t.state }),
    }).then(json),

  /** A note written outside a chat: a one-file markdown workspace. */
  createNote: (title: string, content: string) =>
    fetch(`${API}/workspaces`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, content }),
    }).then(json),
  /** Saves as a new version, so an edit is as reversible as the model's. */
  saveWorkspaceFiles: (id: string, files: Record<string, string>, title?: string) =>
    fetch(`${API}/workspaces/${id}/files`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ files, title }),
    }).then(json),
  workspace: (id: string, version?: number) =>
    fetch(`${API}/workspaces/${id}${version ? `?version=${version}` : ''}`).then(json),
  /* Artifacts (phase 1): list, read, step through versions, restore, rename, delete. */
  artifacts: (opts: { q?: string; conversationId?: string | null; pinned?: boolean } = {}): Promise<{ artifacts: ArtifactRow[] }> => {
    const qs = new URLSearchParams();
    if (opts.q?.trim()) qs.set('q', opts.q.trim());
    if (opts.conversationId) qs.set('conversation_id', opts.conversationId);
    if (opts.pinned) qs.set('pinned', 'true');
    const tail = qs.toString();
    return fetch(`${API}/artifacts${tail ? `?${tail}` : ''}`).then(json);
  },
  artifact: (id: string, version?: number): Promise<ArtifactFull> =>
    fetch(`${API}/artifacts/${encodeURIComponent(id)}${version ? `?version=${version}` : ''}`).then(json),
  /** Restoring copies the old version forward as a new one; nothing is lost. */
  restoreArtifact: (id: string, version: number): Promise<{ id: string; version: number }> =>
    fetch(`${API}/artifacts/${encodeURIComponent(id)}/restore`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ version }),
    }).then(json),
  /** A copy of the current version as a new artifact in the same chat. */
  duplicateArtifact: (id: string): Promise<ArtifactRow> =>
    fetch(`${API}/artifacts/${encodeURIComponent(id)}/duplicate`, { method: 'POST' }).then(json),
  /** Chats with a reply waiting on the person (permission or question). */
  /** A message has been begun in this chat: what it will need gets ready (the Privacy Mirror's model). */
  writing: (id: string): Promise<unknown> =>
    fetch(`${API}/conversations/${encodeURIComponent(id)}/writing`, { method: 'POST' }).catch(() => undefined),
  waitingConversations: (): Promise<{ waiting: string[] }> =>
    fetch(`${API}/conversations/waiting`).then(json),
  /** A document artifact as a Word (.docx) or PowerPoint (.pptx) file. */
  exportArtifact: async (id: string, format: 'docx' | 'pptx'): Promise<Blob> => {
    const r = await fetch(`${API}/artifacts/${id}/export?format=${format}`);
    if (!r.ok) await json(r);           // throws the backend's sentence
    return r.blob();
  },
  /** Keep something a reply drew as an artifact of this chat. */
  saveAsArtifact: (conversationId: string, title: string, kind: string, content: string): Promise<{ id: string; title: string }> =>
    fetch(`${API}/conversations/${conversationId}/artifacts`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, kind, content }),
    }).then(json),
  /** A new file the person starts: a blank page, sheet or board in this chat. */
  startArtifact: (conversationId: string, title: string, kind: string, content: string): Promise<ArtifactRow> =>
    fetch(`${API}/conversations/${conversationId}/artifacts`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, kind, content, started: true }),
    }).then(json),
  /** What has been typed so far in version `base`. Null when something else changed the file meanwhile. */
  saveArtifactLive: async (id: string, content: string, base: number): Promise<{ version: number } | null> => {
    const r = await fetch(`${API}/artifacts/${id}/content`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content, base }),
    });
    return r.status === 409 ? null : json(r);
  },
  /** The person's own edit of a document, saved as a new version. */
  saveArtifactContent: (id: string, content: string): Promise<{ version: number; unchanged: boolean }> =>
    fetch(`${API}/artifacts/${id}/content`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content }),
    }).then(json),
  /** What an artifact's page saved in localStorage, kept between visits. */
  artifactData: (id: string): Promise<{ data: Record<string, string> }> =>
    fetch(`${API}/artifacts/${id}/data`).then(json),
  putArtifactData: (id: string, data: Record<string, string>): Promise<{ bytes: number }> =>
    fetch(`${API}/artifacts/${id}/data`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ data }),
    }).then(json),
  renameArtifact: (id: string, title: string): Promise<ArtifactRow> =>
    fetch(`${API}/artifacts/${encodeURIComponent(id)}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title }),
    }).then(json),
  /** Keep it in the sidebar, or stop. */
  pinArtifact: (id: string, pinned: boolean): Promise<ArtifactRow> =>
    fetch(`${API}/artifacts/${encodeURIComponent(id)}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pinned }),
    }).then(json),
  deleteArtifact: (id: string): Promise<{ id: string; deleted: boolean }> =>
    fetch(`${API}/artifacts/${encodeURIComponent(id)}`, { method: 'DELETE' }).then(json),

  /** Undo as a forward move — the reverted version is never destroyed. */
  revert: (id: string, version: number) =>
    fetch(`${API}/workspaces/${id}/revert`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ version }),
    }).then(json),

  /* Assets get the same two calls documents have had all along. `versions` is
     empty for anything never regenerated, which is most files — the caller
     draws nothing rather than a one-entry history. `retention` comes back with
     it so Revert is only offered when the bytes are actually still there. */
  assetVersions: (id: string): Promise<AssetVersions> =>
    fetch(`${API}/assets/${id}/versions`).then(json),
  /** A document changed by hand in the viewer, kept as the newest version of it. */
  saveEdited: (id: string, bytes: Uint8Array, name: string): Promise<{ asset_id: string; version: number }> => {
    const body = new FormData();
    body.append('file', new Blob([bytes as unknown as BlobPart]), name);
    return fetch(`${API}/assets/${id}/edited`, { method: 'POST', body }).then(json);
  },
  revertAsset: (id: string, version: number) =>
    fetch(`${API}/assets/${id}/revert`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ version }),
    }).then(json),

  /* The Code tab (backend primnox2/coding): conversations bound to a project
     folder, where the code_* tools read, edit and run in that folder. */
  /** Code sessions put away; the chats' archive leaves them out (coding/routes.py). */
  archivedCodeSessions: (): Promise<{ sessions: (CodeSessionRow & { archived_at: number })[] }> =>
    fetch(`${API}/code/sessions/archived`).then(json),
  codeSessions: (): Promise<{
    sessions: CodeSessionRow[];
    recent_folders: string[];
    projects?: CodeProject[];
    editors?: { vscode: boolean };
  }> =>
    fetch(`${API}/code/sessions`).then(json),
  codeGit: (id: string): Promise<CodeGitStatus> => fetch(`${API}/code/sessions/${id}/git`).then(json),
  codeGitDiff: (id: string, path: string): Promise<CodeFileDiff> =>
    fetch(`${API}/code/sessions/${id}/git/diff?path=${encodeURIComponent(path)}`).then(json),
  /* A Code session's terminal tabs that exist now (tracker 9.5). */
  codeTerminals: (id: string): Promise<{ tabs: { tab: number; exited: boolean; program?: 'claude' }[]; max: number }> =>
    fetch(`${API}/code/sessions/${encodeURIComponent(id)}/terminals`).then(json),
  /* "# a line": added to the project's instructions file; says which. */
  /** `!npm test`: runs the command in the project and keeps its output in the session (coding/routes.py). */
  codeShell: (id: string, command: string): Promise<{ turn_id: string; status: string; summary: string; exit_code?: number }> =>
    postJson(`${API}/code/sessions/${encodeURIComponent(id)}/shell`, { command }),
  /** The person's own status line for a Code session; line null when no command is set. */
  codeStatusLine: (id: string): Promise<{ line: string | null; error: string }> =>
    fetch(`${API}/code/sessions/${encodeURIComponent(id)}/status-line`).then(json),
  codeRemember: (id: string, text: string): Promise<{ file: string }> =>
    postJson(`${API}/code/sessions/${encodeURIComponent(id)}/remember`, { text }),
  /* The project's check after changes, and commands it already has. */
  codeCheck: (id: string): Promise<{ command: string | null; suggestions: string[] }> =>
    fetch(`${API}/code/sessions/${encodeURIComponent(id)}/check`).then(json),
  codeSetCheck: (id: string, command: string): Promise<{ command: string | null }> =>
    fetch(`${API}/code/sessions/${encodeURIComponent(id)}/check`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command }),
    }).then(json),
  /* Commands Code left running (dev servers, watchers), newest first. */
  codeBackground: (id: string): Promise<{ jobs: BackgroundJob[] }> =>
    fetch(`${API}/code/sessions/${encodeURIComponent(id)}/background`).then(json),
  /* Stop one; with forget, take it off the list too. */
  codeStopBackground: (id: string, job: string, forget = false): Promise<{ jobs: BackgroundJob[] }> =>
    fetch(`${API}/code/sessions/${encodeURIComponent(id)}/background/${encodeURIComponent(job)}${forget ? '?forget=true' : ''}`, {
      method: 'DELETE',
    }).then(json),
  /* Stop one terminal tab and whatever runs in it. */
  codeCloseTerminal: (id: string, tab: number): Promise<{ closed: number }> =>
    fetch(`${API}/code/sessions/${encodeURIComponent(id)}/terminals/${tab}`, { method: 'DELETE' }).then(json),
  /* Reject one hunk: put it back as in the last commit (tracker 9.4). `seen`
     is the diff's hash as shown; 409 if the file changed since. */
  codeRevertHunk: (id: string, path: string, hunk: number, seen: string): Promise<CodeFileDiff> =>
    fetch(`${API}/code/sessions/${id}/git/revert-hunk`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path, hunk, seen }),
    }).then(json),
  /* Opens the session's folder in File Explorer or VS Code on this PC. */
  openCodeFolder: (id: string, target: 'explorer' | 'vscode'): Promise<{ ok: boolean }> =>
    fetch(`${API}/code/sessions/${id}/open`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target }),
    }).then(json),
  createCodeSession: (
    folder: string,
    opts: NewCodeSession = {},
  ): Promise<CodeSessionRow> =>
    postJson(`${API}/code/sessions`, {
      folder,
      mode: opts.mode,
      worktree: opts.worktree || undefined,
      worktree_name: opts.worktreeName,
      branch: opts.branch || undefined,
      engine: opts.engine,
      model: opts.model,
      thinking: opts.thinking,
    }),
  /** Who else can work in a session. `fresh` asks again now: the answer is kept for two minutes. */
  codeEngines: (fresh = false): Promise<{ engines: CodeEngine[] }> => fetch(`${API}/code/engines${fresh ? '?fresh=true' : ''}`).then(json),
  /** The models and thinking levels it offers, before there is a session. `ask` starts it to find out. */
  codeEngineOptions: (id: CodeEngine['id'], ask = false): Promise<{ engine: CodeEngineId; options: EngineOption[] }> =>
    fetch(`${API}/code/engines/${id}/options${ask ? '?ask=true' : ''}`).then(json),
  codeEngineAction: (id: CodeEngine['id'], action: 'install' | 'sign-in'): Promise<{ opened: boolean }> => postJson(`${API}/code/engines/${id}/${action}`, {}),
  /** `ask` starts the engine when it isn't running, to learn what it offers. */
  codeSessionEngine: (id: string, ask = false): Promise<{ engine: CodeEngineId; options: EngineOption[] }> =>
    fetch(`${API}/code/sessions/${id}/engine${ask ? '?ask=true' : ''}`).then(json),
  setCodeSessionEngine: (id: string, option: string, value: string): Promise<{ engine: CodeEngineId; options: EngineOption[] }> =>
    fetch(`${API}/code/sessions/${id}/engine`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ option, value }),
    }).then(json),
  /** A folder's branches before a session exists (the start screen's Branch menu). */
  codeFolderBranches: (folder: string): Promise<{ branches: string[]; current: string | null; repo: boolean }> =>
    fetch(`${API}/code/folder-branches?folder=${encodeURIComponent(folder)}`).then(json),
  /** Start from scratch: a new empty folder under ~/Primnox projects. */
  newCodeProject: (name = ''): Promise<{ folder: string }> => postJson(`${API}/code/new-project`, { name }),
  /* How hard the session's model thinks (tracker 9.16). */
  setCodeEffort: (id: string, effort: CodeEffort): Promise<{ id: string; mode: CodeMode; effort: CodeEffort }> =>
    fetch(`${API}/code/sessions/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ effort }),
    }).then(json),
  setCodeMode: (id: string, mode: CodeMode): Promise<{ id: string; mode: CodeMode }> =>
    fetch(`${API}/code/sessions/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode }),
    }).then(json),
  /* Files in the folder for quick open and @-mentions, and one file's text. */
  codeFiles: (id: string, q: string, limit = 50): Promise<{ files: string[]; truncated: boolean }> =>
    fetch(`${API}/code/sessions/${id}/files?q=${encodeURIComponent(q)}&limit=${limit}`).then(json),
  codeFile: (id: string, path: string): Promise<{ path: string; text: string; binary: boolean; too_large?: boolean; size: number }> =>
    fetch(`${API}/code/sessions/${id}/file?path=${encodeURIComponent(path)}`).then(json),
  /** An address on this PC for a web page in the folder (backend coding/site.py). */
  codePage: (id: string, path: string): Promise<{ url: string }> => postJson(`${API}/code/sessions/${id}/page`, { path }),
  /* The browser beside the session, which Primnox drives and the person watches and uses too (coding/browser.py). */
  codeBrowser: (id: string): Promise<SessionBrowser> => fetch(`${API}/code/sessions/${encodeURIComponent(id)}/browser`).then(json),
  /** Answers when something is different from `after`, with the picture when it isn't `have`. */
  codeBrowserLive: (id: string, at: { after: number; have: number; width: number; height: number; ratio: number }, signal?: AbortSignal): Promise<SessionBrowser> =>
    fetch(`${API}/code/sessions/${encodeURIComponent(id)}/browser/live?${new URLSearchParams(Object.entries(at).map(([k, v]) => [k, String(v)]))}`, { signal }).then(json),
  codeBrowserDo: (id: string, body: { do: 'open' | 'back' | 'forward' | 'reload' | 'close' | 'answer'; url?: string; yes?: boolean; text?: string }): Promise<SessionBrowser> =>
    postJson(`${API}/code/sessions/${encodeURIComponent(id)}/browser`, body),
  codeBrowserHands: (id: string, events: BrowserHand[]): Promise<{ cursor?: string; copied?: string; menu?: BrowserMenu }> =>
    postJson(`${API}/code/sessions/${encodeURIComponent(id)}/browser/hands`, { events }),
  codeInstructions: (id: string): Promise<{ file: string | null; candidates: string[]; files?: { name: string; chars: number }[]; limit?: number }> =>
    fetch(`${API}/code/sessions/${id}/instructions`).then(json),
  /* Git the person starts from the Changes panel. */
  codeBranches: (id: string): Promise<{ branches: string[]; current: string | null; gh: boolean; git: boolean }> =>
    fetch(`${API}/code/sessions/${id}/git/branches`).then(json),
  codeCommits: (id: string): Promise<{ commits: { sha: string; short: string; subject: string; author: string; when: string }[] }> =>
    fetch(`${API}/code/sessions/${id}/git/commits`).then(json),
  codeCheckout: (id: string, branch: string, create = false): Promise<{ ok: boolean; branch: string }> =>
    postJson(`${API}/code/sessions/${id}/git/checkout`, { branch, create }),
  /** `git init` in the session's folder; answers with its git status afterwards. */
  codeGitInit: (id: string): Promise<CodeGitStatus> => postJson(`${API}/code/sessions/${id}/git/init`, {}),
  codeCommit: (id: string, message: string, paths?: string[]): Promise<{ ok: boolean; sha: string; output: string }> =>
    postJson(`${API}/code/sessions/${id}/git/commit`, { message, paths }),
  /** A suggested commit message for the uncommitted change; commits nothing. */
  codeDraftMessage: (id: string, paths?: string[]): Promise<{ message: string; reason?: string }> =>
    postJson(`${API}/code/sessions/${id}/git/draft-message`, { paths }),
  /* coding/pr_message.py: a title and description for the branch's PR. A
     400 says why there's nothing to describe (no commits ahead, no base). */
  codeDraftPr: (id: string): Promise<{ title: string; body: string; base: string; reason?: string }> =>
    postJson(`${API}/code/sessions/${id}/git/draft-pr`),
  codePush: (id: string): Promise<{ ok: boolean; branch: string; output: string }> =>
    postJson(`${API}/code/sessions/${id}/git/push`),
  codePr: (id: string, title: string, body: string, draft = false): Promise<{ ok: boolean; url: string; output: string }> =>
    postJson(`${API}/code/sessions/${id}/git/pr`, { title, body, draft }),
  /* The project's own slash commands (.claude/commands, skills). */
  codeCommands: (id: string): Promise<{ commands: import('../app/code/customCommands').ProjectCommand[] }> =>
    fetch(`${API}/code/sessions/${id}/commands`).then(json),
  /* Commands this session runs without asking ("Always allow"). */
  codeRules: (id: string): Promise<{ rules: string[] }> => fetch(`${API}/code/sessions/${id}/rules`).then(json),
  /* Project setup (coding/hooks.py, mcp/, agents.py, schedules.py, plugins.py). */
  codeHooks: (id: string): Promise<CodeHooks> => fetch(`${API}/code/sessions/${id}/hooks`).then(json),
  trustCodeHooks: (id: string): Promise<CodeHooks> => postJson(`${API}/code/sessions/${id}/hooks/trust`),
  revokeCodeHooks: (id: string): Promise<CodeHooks> =>
    fetch(`${API}/code/sessions/${id}/hooks/trust`, { method: 'DELETE' }).then(json),
  codeMcp: (id: string): Promise<CodeMcp> => fetch(`${API}/code/sessions/${id}/mcp`).then(json),
  trustCodeMcp: (id: string): Promise<CodeMcp> => postJson(`${API}/code/sessions/${id}/mcp/trust`),
  revokeCodeMcp: (id: string): Promise<CodeMcp> =>
    fetch(`${API}/code/sessions/${id}/mcp/trust`, { method: 'DELETE' }).then(json),
  restartCodeMcp: (id: string, name: string): Promise<CodeMcp> =>
    postJson(`${API}/code/sessions/${id}/mcp/${encodeURIComponent(name)}/restart`),
  codeAgents: (id: string): Promise<{ agents: CodeAgent[]; folders: string[] }> =>
    fetch(`${API}/code/sessions/${id}/agents`).then(json),
  codeSchedules: (id: string): Promise<{ schedules: CodeSchedule[] }> =>
    fetch(`${API}/code/sessions/${id}/schedules`).then(json),
  createCodeSchedule: (id: string, body: { prompt: string; every?: string; watch?: string; until?: string; times?: number; start_now?: boolean }): Promise<CodeSchedule> =>
    postJson(`${API}/code/sessions/${id}/schedules`, body),
  updateCodeSchedule: (taskId: string, body: { enabled?: boolean; run_now?: boolean }): Promise<CodeSchedule> =>
    fetch(`${API}/code/schedules/${taskId}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(json),
  deleteCodeSchedule: (taskId: string): Promise<{ ok: boolean }> =>
    fetch(`${API}/code/schedules/${taskId}`, { method: 'DELETE' }).then(json),
  codeWorktree: (id: string): Promise<{ worktree: CodeWorktree | null }> =>
    fetch(`${API}/code/sessions/${id}/worktree`).then(json),
  mergeCodeWorktree: (id: string): Promise<CodeWorktree & { merged: boolean; output: string }> =>
    postJson(`${API}/code/sessions/${id}/worktree/merge`),
  removeCodeWorktree: (id: string, deleteBranch: boolean, force = false): Promise<{ ok: boolean; removed: string }> =>
    fetch(`${API}/code/sessions/${id}/worktree?delete_branch=${deleteBranch}&force=${force}`, { method: 'DELETE' }).then(json),
  codeDirs: (id: string): Promise<CodeDirs> => fetch(`${API}/code/sessions/${id}/dirs`).then(json),
  addCodeDir: (id: string, folder: string): Promise<CodeDirs> => postJson(`${API}/code/sessions/${id}/dirs`, { folder }),
  removeCodeDir: (id: string, folder: string): Promise<CodeDirs> =>
    fetch(`${API}/code/sessions/${id}/dirs?folder=${encodeURIComponent(folder)}`, { method: 'DELETE' }).then(json),
  codeStyles: (id: string): Promise<CodeStyles> => fetch(`${API}/code/sessions/${id}/style`).then(json),
  setCodeStyle: (id: string, style: string): Promise<CodeStyles> => putJson<CodeStyles>(`${API}/code/sessions/${id}/style`, { style }),
  codeAllow: (id: string): Promise<CodeAllow> => fetch(`${API}/code/sessions/${id}/allow`).then(json),
  setCodeAllow: (id: string, rules: string[]): Promise<CodeAllow> => putJson<CodeAllow>(`${API}/code/sessions/${id}/allow`, { rules }),
  codeDoctor: (id: string): Promise<CodeDoctor> => fetch(`${API}/code/sessions/${id}/doctor`).then(json),
  codeInsights: (days: number): Promise<CodeInsights> => fetch(`${API}/code/insights?days=${days}`).then(json),
  codeImportScan: (): Promise<CodeImport> => fetch(`${API}/code/import`).then(json),
  codeImport: (ids: string[]): Promise<{ done: { name: string }[]; skipped: { name: string; why: string }[] }> => postJson(`${API}/code/import`, { ids }),
  codeBatches: (id: string): Promise<{ batches: CodeBatch[] }> => fetch(`${API}/code/sessions/${id}/batches`).then(json),
  mergeCodeBatch: (batch: string, part?: string): Promise<CodeBatch & { problems?: { title: string; why: string }[] }> => postJson(`${API}/code/batches/${batch}/merge`, { conversation_id: part }),
  discardCodeBatch: (batch: string, part?: string): Promise<{ batch: CodeBatch | null }> => postJson(`${API}/code/batches/${batch}/discard`, { conversation_id: part }),
  codeGoal: (id: string): Promise<{ goal: CodeGoal | null }> => fetch(`${API}/code/sessions/${id}/goal`).then(json),
  setCodeGoal: (id: string, body: { condition?: string; resume?: boolean }): Promise<{ goal: CodeGoal; text: string }> =>
    fetch(`${API}/code/sessions/${id}/goal`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(json),
  clearCodeGoal: (id: string): Promise<{ goal: null }> => fetch(`${API}/code/sessions/${id}/goal`, { method: 'DELETE' }).then(json),
  codeAside: (id: string, body: { question?: string; recap?: boolean }): Promise<{ answer: string }> =>
    postJson(`${API}/code/sessions/${id}/aside`, body),
  codeContext: (id: string): Promise<CodeContext> => fetch(`${API}/code/sessions/${id}/context`).then(json),
  codeMemory: (id: string, scope: 'project' | 'user'): Promise<CodeMemory> =>
    fetch(`${API}/code/sessions/${id}/memory?scope=${scope}`).then(json),
  saveCodeMemory: (id: string, scope: 'project' | 'user', text: string): Promise<CodeMemory> =>
    fetch(`${API}/code/sessions/${id}/memory`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scope, text }),
    }).then(json),
  codePlugins: (): Promise<{ plugins: CodePlugin[] }> => fetch(`${API}/code/plugins`).then(json),
  installCodePlugin: (source: string, subdir?: string): Promise<CodePlugin> =>
    postJson(`${API}/code/plugins`, { source, subdir }),
  setCodePlugin: (name: string, body: { enabled?: boolean; update?: boolean }): Promise<CodePlugin> =>
    fetch(`${API}/code/plugins/${encodeURIComponent(name)}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(json),
  removeCodePlugin: (name: string): Promise<{ ok: boolean }> =>
    fetch(`${API}/code/plugins/${encodeURIComponent(name)}`, { method: 'DELETE' }).then(json),
  searchCodeSessions: (q: string): Promise<{ results: CodeSearchHit[] }> =>
    fetch(`${API}/code/sessions/search?q=${encodeURIComponent(q)}`).then(json),
  /* Race: the same request to 2-4 models, each in a worktree of its own. */
  startCodeRace: (body: { folder: string; prompt: string; models: string[]; mode?: 'edits' | 'ask' }): Promise<CodeRace> =>
    postJson(`${API}/code/race`, body),
  codeRaces: (folder?: string): Promise<{ races: CodeRaceRow[] }> =>
    fetch(`${API}/code/race${folder ? `?folder=${encodeURIComponent(folder)}` : ''}`).then(json),
  codeRace: (id: string): Promise<CodeRace> => fetch(`${API}/code/race/${id}`).then(json),
  pickCodeRace: (id: string, conversationId: string, message?: string): Promise<{ ok: boolean; merged: boolean | null; removed: string[] }> =>
    postJson(`${API}/code/race/${id}/pick`, { conversation_id: conversationId, message }),
  discardCodeRace: (id: string): Promise<{ ok: boolean }> => fetch(`${API}/code/race/${id}`, { method: 'DELETE' }).then(json),
  /* Skills: Primnox's own, the ones the user added, and finding more in known collections. */
  skills: (): Promise<{ all?: Skill[]; skills: { name: string; description: string }[]; downloaded: DownloadedSkill[]; collections: string[] }> =>
    fetch(`${API}/skills`).then(json),
  skill: (name: string): Promise<SkillDetail> => fetch(`${API}/skills/${encodeURIComponent(name)}`).then(json),
  designSkill: (ask: string, current?: SkillDraft): Promise<SkillDraft> => postJson(`${API}/skills/design`, { ask, current }),
  saveSkill: (draft: SkillDraft, name?: string): Promise<SkillDraft & { name: string }> => postJson(`${API}/skills/mine`, { ...draft, name }),
  switchSkill: (name: string, on: boolean): Promise<{ ok: boolean }> => postJson(`${API}/skills/${encodeURIComponent(name)}/switch`, { on }),
  searchSkills: (q: string): Promise<FoundSkills> =>
    fetch(`${API}/skills/search?q=${encodeURIComponent(q)}`).then(json),
  previewSkill: (url: string): Promise<{ name: string; description: string; body: string; source: string; url: string; files: string[]; scripts?: { name: string; text: string }[] }> =>
    postJson(`${API}/skills/preview`, { url }),
  installSkill: (url: string): Promise<{ name: string; files: number; source: string }> => postJson(`${API}/skills/install`, { url }),
  removeSkill: (name: string): Promise<{ ok: boolean }> => fetch(`${API}/skills/${encodeURIComponent(name)}`, { method: 'DELETE' }).then(json),
  deleteCodeRule: (id: string, prefix: string): Promise<{ rules: string[] }> =>
    fetch(`${API}/code/sessions/${id}/rules?prefix=${encodeURIComponent(prefix)}`, { method: 'DELETE' }).then(json),
  /* Rewind: which requests changed files, what rewinding to one would do, and doing it. */
  codeCheckpoints: (id: string): Promise<{ turns: string[] }> => fetch(`${API}/code/sessions/${id}/checkpoints`).then(json),
  codeRewindPreview: (id: string, turnId: string): Promise<{ files: { path: string; action: 'restore' | 'delete'; conflict: boolean }[] }> =>
    fetch(`${API}/code/sessions/${id}/rewind?turn_id=${encodeURIComponent(turnId)}`).then(json),
  codeRewind: (id: string, turnId: string, force = false): Promise<{ restored: string[]; skipped: string[] }> =>
    postJson(`${API}/code/sessions/${id}/rewind`, { turn_id: turnId, force }),
  /* A new session carrying this one's conversation, up to a request or all of it. */
  codeFork: (id: string, turnId?: string): Promise<CodeSessionRow> => postJson(`${API}/code/sessions/${id}/fork`, { turn_id: turnId }),
  codeOpenFile: (id: string, path: string, line?: number): Promise<{ ok: boolean }> =>
    postJson(`${API}/code/sessions/${id}/open-file`, { path, line }),
  /* Whether the real terminal (pseudo-console) works on this machine, and Claude Code is there to open in it. */
  codeTerminalSupport: (): Promise<{ pty: boolean; claude?: boolean }> => fetch(`${API}/code/terminal`).then(json),
  /* A command the person runs themselves in the folder (the terminal pane). */
  codeTerminal: (id: string, command: string): Promise<{ exit_code: number | null; output: string; secs: number; timed_out: boolean }> =>
    postJson(`${API}/code/sessions/${id}/terminal`, { command }),
  /* Opens the native folder dialog on this machine; null when cancelled. */
  pickCodeFolder: (): Promise<{ folder: string | null }> =>
    fetch(`${API}/code/pick-folder`, { method: 'POST' }).then(json),
  codeEvents: (id: string): Promise<{ events: CrsEvent[]; head: number; truncated: boolean }> =>
    fetch(`${API}/code/sessions/${id}/events`).then(json),

  /** `text` only with choice `__text__`: a question answered in the person's own words. */
  resolvePermission: (requestId: string, choice: string, text?: string) =>
    fetch(`${API}/permissions/${requestId}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(text === undefined ? { choice } : { choice, text }),
    }).then(json),

  executions: (turnId: string) => fetch(`${API}/turns/${turnId}/executions`).then(json),
  trace: (turnId: string) => fetch(`${API}/turns/${turnId}/trace`).then(json),
  /** Record this one turn even while tracing is otherwise off. */
  watchTrace: (turnId: string) => fetch(`${API}/turns/${turnId}/trace`, { method: 'POST' }).then(json),

  /* Declared tunables. The backend already returns each knob's bounds, type,
     resolved value, where that value came from, and a sentence on what moving
     it costs — so the UI renders the registry rather than restating it. */
  tunables: (): Promise<{ tunables: Tunable[] }> =>
    fetch(`${API}/tunables`).then(json),
  setTunables: (values: Record<string, number>) =>
    fetch(`${API}/tunables`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tunables: values }),
    }).then(json),
  resetTunable: (key?: string) =>
    fetch(`${API}/tunables/reset`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(key ? { key } : {}),
    }).then(json),

  /* What routing currently believes. `chain` is the order this instant — the
     active provider first, then the fallbacks ranked by health — and
     `circuits` is what has actually been observed of each endpoint. Read-only
     apart from the reset, which is what "I just fixed it, try again now"
     means to a breaker that is still counting down. */
  modelHealth: (): Promise<ModelHealth> =>
    fetch(`${API}/models/health`).then(json),

  subscriptionClis: (): Promise<{ clis: SubscriptionCli[] }> =>
    fetch(`${API}/models/clis`).then(json),
  subscriptionCliAction: (id: string, action: 'sign-in' | 'install' | 'use' | 'disconnect'): Promise<{ clis?: SubscriptionCli[] }> =>
    fetch(`${API}/models/clis/${encodeURIComponent(id)}/${action}`, { method: 'POST' }).then(json),
  models: (): Promise<any> => fetch(`${API}/models`).then(json),
  useModel: (name: string, model: string) =>
    fetch(`${API}/models/${encodeURIComponent(name)}/model`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model }),
    }).then(json),
  /* The one call that actually changes what the next turn talks to — see
     model_profiles.activate(). Global, not scoped to a conversation or turn
     (it writes os.environ server-side), which is exactly why the composer's
     picker has to say so rather than read like a per-message choice. */
  activateModel: (name: string): Promise<any> =>
    fetch(`${API}/models/${encodeURIComponent(name)}/activate`, { method: 'POST' }).then(json),

  /* Stored settings, keyed as the backend keys them ("privacy.mirror_enabled",
     "provider.active_profile", …). Read returns everything under `stored`;
     writes PATCH only the keys handed in, so a caller editing one toggle can
     never blank the rest by round-tripping a stale copy. */
  settings: (): Promise<{ stored: Record<string, any>; defaults?: Record<string, any> }> => fetch(`${API}/settings`).then(json),
  /* The body nests under `settings` — a flat map is accepted with 200 and then
     silently ignored, which for a privacy toggle means the UI reports a change
     that never happened. Confirmed against backend/tests/test_settings.py.
     Returns { stored, rejected }: a value outside a setting's allowed set is
     reported in `rejected`, not raised, so callers must check it. */
  writeSettings: (settings: Record<string, unknown>): Promise<{ stored: Record<string, any>; rejected: Record<string, string> }> =>
    fetch(`${API}/settings`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ settings }),
    }).then(json),

  /* Probe an endpoint and key WITHOUT saving them. Finding out a credential is
     wrong should not cost a saved profile and a failed conversation. */
  testConnection: (base_url: string, api_key = ''): Promise<ConnectionTest> =>
    fetch(`${API}/models/test`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ base_url, api_key }),
    }).then(json),
  testProfile: (name: string): Promise<ConnectionTest> =>
    fetch(`${API}/models/${encodeURIComponent(name)}/test`, { method: 'POST' }).then(json),

  /* Guides ship with the backend as markdown rather than living on a website:
     everything they describe is state on this machine, and a website cannot
     see any of it. The index carries no bodies — it renders as a menu. */
  /* Mission Control's header. Measured values only — see
     settings/telemetry.py for what is deliberately absent and why. */
  telemetry: (): Promise<Telemetry> => fetch(`${API}/models/telemetry`).then(json),
  capabilities: (): Promise<{ providers: Capability[] }> =>
    fetch(`${API}/models/capabilities`).then(json),
  testAllProfiles: (): Promise<{ results: (ConnectionTest & { profile: string })[] }> =>
    fetch(`${API}/models/test-all`, { method: 'POST' }).then(json),

  /* The computer-use benchmark — primnox2/benchmark/service.py. A run is a
     separate process driving real applications; these only start, stop and
     read it. */
  benchmark: (): Promise<BenchmarkStatus> => fetch(`${API}/benchmark`).then(json),
  startBenchmark: (agent: BenchmarkAgent, scope: BenchmarkScope): Promise<BenchmarkLive> =>
    fetch(`${API}/benchmark/runs`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ agent, scope }),
    }).then(json),
  stopBenchmark: (): Promise<{ current: BenchmarkLive | null }> =>
    fetch(`${API}/benchmark/stop`, { method: 'POST' }).then(json),
  benchmarkRun: (id: string): Promise<BenchmarkRunDetail> =>
    fetch(`${API}/benchmark/runs/${encodeURIComponent(id)}`).then(json),
  benchmarkReportUrl: (id: string) => `${API}/benchmark/runs/${encodeURIComponent(id)}/report`,

  guides: (): Promise<{ guides: GuideMeta[] }> => fetch(`${API}/guides`).then(json),
  guide: (slug: string): Promise<Guide> =>
    fetch(`${API}/guides/${encodeURIComponent(slug)}`).then(json),
  /* Returns `{cleared, circuits}` — not the chain — so a caller showing the
     chain re-reads /models/health afterwards rather than trusting this shape. */
  resetModelHealth: (key?: string): Promise<{ cleared: number; circuits: Circuit[] }> =>
    fetch(`${API}/models/health/reset`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(key ? { key } : {}),
    }).then(json),

  /* ── Model profiles ─────────────────────────────────────────────────────
     Every write returns the full describe() payload, so the caller replaces
     its list with the answer rather than patching a copy. The key travels in
     `saveProfile` only, is split out server-side into the OS keyring, and is
     never read back — `has_key` is the whole surface. */
  saveProfile: (profile: {
    name: string; base_url: string; api_type: 'anthropic' | 'openai'; model?: string;
    kind?: string; api_key?: string; activate?: boolean;
  }): Promise<ModelProfiles> =>
    fetch(`${API}/models`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile),
    }).then(json),
  deleteProfile: (name: string): Promise<ModelProfiles> =>
    fetch(`${API}/models/${encodeURIComponent(name)}`, { method: 'DELETE' }).then(json),
  /** `keep`: only its list is wanted; the model in use stays, whatever the provider lists. */
  discoverModels: (name: string, keep = false): Promise<ModelProfiles & { found: string[] }> =>
    fetch(`${API}/models/${encodeURIComponent(name)}/discover${keep ? '?keep=true' : ''}`, { method: 'POST' }).then(json),
  discoverAllModels: (): Promise<ModelProfiles> =>
    fetch(`${API}/models/discover-all`, { method: 'POST' }).then(json),
  favouriteProfile: (name: string, pinned: boolean): Promise<{ favourites: string[] }> =>
    fetch(`${API}/models/${encodeURIComponent(name)}/favourite`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pinned }),
    }).then(json),
  noteProfile: (name: string, note: string): Promise<{ notes: Record<string, string> }> =>
    fetch(`${API}/models/${encodeURIComponent(name)}/note`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ note }),
    }).then(json),
  /** Deliberately keyless — an export is a file that gets mailed and committed. */
  exportProfiles: (): Promise<unknown> => fetch(`${API}/models/export`).then(json),
  importProfiles: (payload: unknown): Promise<ModelProfiles> =>
    fetch(`${API}/models/import`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then(json),

  /* ── Settings that carry a secret ──────────────────────────────────────
     The manual provider key goes to v2/.env, never the database, and is only
     sent when typed: an empty field must not read as "clear the key". */
  describeSettings: (): Promise<SettingsDescription> => fetch(`${API}/settings`).then(json),
  writeSettingsWithKey: (settings: Record<string, string>, apiKey?: string): Promise<SettingsDescription & { rejected?: Record<string, string> }> =>
    fetch(`${API}/settings`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(apiKey ? { settings, api_key: apiKey } : { settings }),
    }).then(json),

  /* ── Vault ─────────────────────────────────────────────────────────────
     `setup` returns the mnemonic exactly once; nothing can reproduce it. */
  /** `pending`: what the next start will do to the database. Turning
      encryption on or off converts primnox.db then, not while it is open. */
  vault: (): Promise<VaultStatus> => fetch(`${API}/vault`).then(json),
  /** A phrase to show, not yet in use — encryption is only switched on once
      the person confirms they wrote it down (see newVaultPhrase + setupVault). */
  newVaultPhrase: (): Promise<{ mnemonic: string }> =>
    fetch(`${API}/vault/phrase`, { method: 'POST' }).then(json),
  setupVault: (mnemonic?: string): Promise<{ mnemonic: string }> =>
    fetch(`${API}/vault/setup`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(mnemonic ? { mnemonic } : {}),
    }).then(json),
  disableVault: () => fetch(`${API}/vault/disable`, { method: 'POST' }).then(json),

  /* ── Account ─────────────────────────────────────────────────────────────
     GET never reaches the network, so it answers instantly offline — it is
     what the sign-in gate asks on every launch. */
  account: (): Promise<Account> => fetch(`${API}/account`).then(json),

  webSync: (): Promise<WebSync> => fetch(`${API}/sync`).then(json),
  setWebSync: (on: boolean): Promise<WebSync> => postJson(`${API}/sync/${on ? 'on' : 'off'}`),
  webSyncNow: (): Promise<WebSync> => postJson(`${API}/sync/now`),
  unlockWebSync: (words: string): Promise<WebSync> => postJson(`${API}/sync/unlock`, { words }),
  webSyncGone: (hereToo: boolean): Promise<WebSync> => postJson(`${API}/sync/gone`, { here_too: hereToo }),

  remoteControl: (): Promise<RemoteControl> => fetch(`${API}/remote`).then(json),
  setRemoteControl: (on: boolean): Promise<RemoteControl> => postJson(`${API}/remote/${on ? 'enable' : 'disable'}`),
  renameRemotePc: (name: string): Promise<RemoteControl> => postJson(`${API}/remote/name`, { name }),
  disconnectRemoteBrowsers: (): Promise<RemoteControl> => postJson(`${API}/remote/disconnect`),
  /* The password goes to the local backend and on to Supabase over TLS; the
     backend never stores it and no response carries it back. */
  signinPassword: (email: string, password: string) => post('/account/signin/password', { email, password }),
  signupPassword: (email: string, password: string) => post('/account/signup/password', { email, password }),
  forgotPassword: (email: string) => post('/account/signin/forgot', { email }),
  signinGithub: () => post('/account/signin/github'),
  signinCancel: () => post('/account/signin/cancel'),
  signout: () => post('/account/signout'),
  /** Opens their old backup, or what GitHub lets Primnox do, in their own browser: a named page, never a URL. */
  openFormerBackup: (target: 'repo' | 'revoke') => post('/account/former-backup/open', { target }),
  dismissFormerBackup: () => post('/account/former-backup/dismiss'),
  /** The two beta switches. Turning escrow on uploads the keys and turning it
      off deletes them before this answers, so what comes back is what is
      actually true, not what was asked for. */
  setBeta: (change: { checkin?: boolean; stats?: boolean; escrow?: boolean; words?: string }) => post('/account/beta', change),

  /* ── Knowledge ─────────────────────────────────────────────────────────── */
  knowledgeScopes: (): Promise<{ scopes: KnowledgeScope[] }> => fetch(`${API}/knowledge/scopes`).then(json),
  /** A page, not data: Graphify's own self-contained viewer, for a frame's srcDoc. Fetched rather than
      framed by its address, because a frame can't say the key (lib/localKey.ts). */
  knowledgeView: (scope: string, all = false): Promise<string> =>
    fetch(`${API}/knowledge/view?scope=${encodeURIComponent(scope)}${all ? '&limit=0' : ''}`).then(async (r) => (r.ok ? r.text() : json(r))),
  indexFolder: (target: string): Promise<{ job_id: string; scope: string; target: string }> =>
    fetch(`${API}/knowledge/index`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target }),
    }).then(json),
  /** Resolves to the rendered HTML, or rejects when the source is not a
      flowchart the renderer understands (422). */
  flowchartHtml: (source: string): Promise<string> =>
    fetch(`${API}/knowledge/flowchart`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source }),
    }).then(async r => {
      if (!r.ok) throw new Error(`${r.status}`);
      return r.text();
    }),
  contradictions: (conversationId: string): Promise<{ contradictions: Contradiction[] }> =>
    fetch(`${API}/conversations/${conversationId}/contradictions`).then(json),

  /* ── Housekeeping ──────────────────────────────────────────────────────── */
  archivedConversations: (): Promise<{ conversations: any[] }> =>
    fetch(`${API}/conversations?archived=true`).then(json),
  reprocessAssets: (): Promise<Record<string, unknown>> =>
    fetch(`${API}/assets/reprocess`, { method: 'POST' }).then(json),
  workspaceDiff: (id: string, a: number, b: number): Promise<{ created: string[]; modified: string[]; deleted: string[] }> =>
    fetch(`${API}/workspaces/${id}/diff?a=${a}&b=${b}`).then(json),

  /* ── Study (backend/primnox2/study/routes.py) ──────────────────────────── */
  lessons: (): Promise<{ lessons: LessonSummary[]; built_in: { key: string; title: string }[]; recent_answers: number[] }> =>
    fetch(`${API}/lessons`).then(json),
  createLesson: (body: { topic: string; depth?: LessonDepth; style?: StudyStyle; quick?: boolean; course_id?: string | null }): Promise<LessonDetail> =>
    fetch(`${API}/lessons`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(json),
  /* A chat's "Open as a lesson" (study/chat_offers.py): opened resets the
     decline count, "Not now" adds one; three in a row and that chat stops offering. */
  acceptChatOffer: (conversationId: string): Promise<{ declines: number }> =>
    fetch(`${API}/chat-offers/${encodeURIComponent(conversationId)}/accept`, { method: 'POST' }).then(json),
  declineChatOffer: (conversationId: string): Promise<{ declines: number }> =>
    fetch(`${API}/chat-offers/${encodeURIComponent(conversationId)}/decline`, { method: 'POST' }).then(json),
  lesson: (id: string): Promise<LessonDetail> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}`).then(json),
  setLessonStep: (id: string, step: number): Promise<LessonDetail> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/step`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ step }),
    }).then(json),
  setLessonStyle: (id: string, style: StudyStyle): Promise<LessonDetail> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/settings`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ style }),
    }).then(json),
  lessonState: (id: string): Promise<LessonState> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/state`).then(json),
  editLessonState: (id: string, key: string, text: string): Promise<LessonState> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/state/edit`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key, text }),
    }).then(json),
  removeLessonState: (id: string, key: string): Promise<LessonState> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/state/remove`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key }),
    }).then(json),
  restoreLessonState: (id: string, key: string): Promise<LessonState> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/state/restore`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key }),
    }).then(json),
  answerPrediction: (id: string, step: number, choice: number): Promise<{ correct: boolean; answer: number; answer_text: string; explanation: string; memory_entry_id: string | null }> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/predict`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ step, choice }),
    }).then(json),
  deleteLesson: (id: string): Promise<{ deleted: boolean }> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}`, { method: 'DELETE' }).then(json),
  courses: (): Promise<{ courses: StudyCourse[]; subjects: { key: string; label: string }[] }> =>
    fetch(`${API}/courses`).then(json),
  createCourse: (body: CourseInput): Promise<StudyCourse> =>
    fetch(`${API}/courses`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(json),
  updateCourse: (id: string, body: CourseInput): Promise<StudyCourse> =>
    fetch(`${API}/courses/${encodeURIComponent(id)}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(json),
  deleteCourse: (id: string): Promise<{ deleted: boolean }> =>
    fetch(`${API}/courses/${encodeURIComponent(id)}`, { method: 'DELETE' }).then(json),
  courseSources: (id: string): Promise<{ sources: CourseSource[] }> =>
    fetch(`${API}/courses/${encodeURIComponent(id)}/sources`).then(json),
  addCourseSource: (id: string, assetId: string): Promise<{ sources: CourseSource[] }> =>
    fetch(`${API}/courses/${encodeURIComponent(id)}/sources`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ asset_id: assetId }),
    }).then(json),
  /** The document leaves the course; it stays in the Library. */
  removeCourseSource: (id: string, assetId: string): Promise<{ sources: CourseSource[] }> =>
    fetch(`${API}/courses/${encodeURIComponent(id)}/sources/${encodeURIComponent(assetId)}`, { method: 'DELETE' }).then(json),
  setLessonCourse: (id: string, courseId: string | null): Promise<LessonDetail> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/course`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ course_id: courseId }),
    }).then(json),
  askLesson: (id: string, body: { question: string; selected: string[]; step: number }): Promise<LessonBranch> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/ask`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(json),
  tryLessonValue: (id: string, value: string): Promise<LessonDetail> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/insert`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ value }),
    }).then(json),
  saveLessonObjects: (id: string, objects: Partial<LessonCanvasObject>[]): Promise<LessonDetail> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/objects`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ objects }),
    }).then(json),
  deleteLessonObject: (id: string, objectId: string): Promise<{ deleted: boolean }> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/objects/${encodeURIComponent(objectId)}`, {
      method: 'DELETE',
    }).then(json),
  deleteLessonBranch: (id: string, branchId: string): Promise<{ deleted: boolean }> =>
    fetch(`${API}/lessons/${encodeURIComponent(id)}/branches/${encodeURIComponent(branchId)}`, {
      method: 'DELETE',
    }).then(json),
};

// ── Study lessons ────────────────────────────────────────────────────────────
export type LessonStatus = 'generating' | 'ready' | 'partial' | 'fallback' | 'failed';
export type LessonDepth = 'beginner' | 'detailed';

/** A row of GET /lessons. Snake case, as the backend sends it. */
export type LessonSummary = {
  id: string;
  title: string;
  topic: string;
  depth: LessonDepth;
  style: StudyStyle;
  status: LessonStatus;
  current_step: number;
  beats: number;
  reason: string | null;
  /** Today's money for paid models ran out before it was all written (models/spend.py). */
  /** The engine that draws it ("avl", "search", ...), or null for a plain lesson. */
  engine: string | null;
  /** Reading time left from the current step, by each step's timing. */
  minutes_left: number;
  predictions: number;
  /** First answers only: a retry doesn't change what the learner first thought. */
  answered: number;
  right: number;
  missed_steps: number[];
  /** The current step asks a prediction that hasn't been answered. */
  waiting_at_prediction: boolean;
  /** The course the lesson belongs to, if any (study/courses.py). */
  course_id: string | null;
  created_at: number;
  updated_at: number;
};

/** A course: lessons grouped under a name and code, with a subject and an exam date. */
export type StudyCourse = {
  id: string;
  name: string;
  code: string;
  subject: string;
  subject_label: string;
  exam_at: number | null;
  /** How many Library documents the course's lessons can quote. */
  documents?: number;
  created_at: number;
  updated_at: number;
};

export type CourseInput = { name: string; code?: string; subject?: string; exam_at?: number | null };

/** A Library document a course holds, so its lessons quote it (study/material.py). */
export type CourseSource = {
  asset_id: string;
  name: string;
  kind: string;
  /** What a citation of it counts: a PDF's pages, a deck's slides, or parts of about a page. */
  unit: 'page' | 'slide' | 'part';
  /** waiting: the Library is still reading the file; reading: it is being split into pages;
      no_text: it has nothing to quote (a scan, say); failed: the Library couldn't read it. */
  state: 'waiting' | 'reading' | 'ready' | 'no_text' | 'failed';
  pages: number;
  added_at: number;
};

/** A question asked about the drawing and its answer (study/ask.py). */
export type LessonBranch = {
  id: string;
  step: number;
  question: string;
  selected: string[];
  answer: string;
  refers_to: string[];
  on_topic: boolean;
  /** False when the model's answers failed the checks and these are the board's facts. */
  checked: boolean;
  created_at: number;
};

/** Something the learner put on the canvas: a sticky note, for now. */
export type LessonCanvasObject = {
  id: string;
  kind: 'note';
  x: number;
  y: number;
  w: number;
  h: number;
  data: { text?: string; links?: string[] };
  created_by: 'user' | 'plan';
};

/** One thing a lesson is working from, as "Lesson notes" shows it. */
export type LessonStateItem = {
  key: string;
  kind: 'goal' | 'focus' | 'question' | 'fact' | 'level';
  text: string;
  /** 'user', 'lesson', 'lesson:step N' or 'engine:<name>'. */
  origin: string;
  /** 'open' | 'answered' for questions; 'edited' once the learner changed the wording. */
  status: string;
  /** The wording Primnox first read, when the learner has edited the item. */
  replaces?: string;
};

export type LessonState = {
  items: LessonStateItem[];
  removed: LessonStateItem[];
  step: number;
};

export type LessonDetail = LessonSummary & {
  lesson: StudyLesson | null;
  attempts: { step: number; choice: number; correct: boolean; created_at: number; memory_entry_id?: string | null }[];
  branches: LessonBranch[];
  objects: LessonCanvasObject[];
  /** The label of the lesson's "try your own value" box, or null when its engine takes none. */
  try_value: string | null;
};

export type ModelProfileRow = {
  name: string;
  base_url: string;
  api_type: 'anthropic' | 'openai';
  model: string;
  models?: string[];
  kind: string;
  has_key: boolean;
  active: boolean;
};

/** GET /models — settings/models.py::describe(). */
export type ModelProfiles = {
  profiles: ModelProfileRow[];
  active: string | null;
  keyring: boolean;
  ollama?: { running: boolean; host: string; models: string[] };
  notes: Record<string, string>;
  favourites: string[];
};

/** GET /settings — settings/service.py::describe(). */
export type SettingsDescription = {
  stored: Record<string, any>;
  effective: Record<string, string>;
  /* What a setting does when nothing is stored and no variable is set. */
  defaults?: Record<string, string>;
  allowed: Record<string, string[]>;
  api_key_present: boolean;
  env_file: string;
  status: { model: string; sandbox: string; database: string; schema_version: number; privacy_model: string };
};

export type KnowledgeScope = {
  scope: string;
  label?: string;
  nodes: number;
  kind?: 'facts' | 'conversation' | 'corpus';
  by_kind?: Record<string, number>;
  updated_at: number | null;
};

/** A working fact this conversation holds that disagrees with a live memory. */
export type Contradiction = {
  fact_id: string;
  fact_text: string;
  memory_id: string;
  memory_text: string;
};

/** One endpoint's observed history — mirrors health.Circuit.as_dict(). */
export type Circuit = {
  key: string;
  /** `half_open` means the next call is a probe. */
  state: 'closed' | 'open' | 'half_open';
  open: boolean;
  opens_in_s: number;
  trips: number;
  calls: number;
  failures: number;
  consecutive_failures: number;
  error_rate: number;
  success_rate: number | null;
  latency_ms: number | null;
  /** The penalty score: state, not success rate. See models/health.py. */
  health_score: number;
  /** The last failure was one time does not fix — a dead key, an empty balance. */
  terminal: boolean;
  reason: string;
  last_error: string;
};

/** One candidate in the chain, scored — mirrors routing.Explanation. */
export type RouteStep = {
  provider: string;
  model: string;
  key: string;
  score: number;
  eligible: boolean;
  reasons: string[];
  factors: Record<string, number>;
  origin: 'active' | 'profile';
  local: boolean;
  error?: string;
};

export type SubscriptionCliState = 'not_installed' | 'needs_sign_in' | 'ready' | 'in_use' | 'problem';
export type SubscriptionCli = {
  id: 'codex';
  name: string;
  vendor: string;
  state: SubscriptionCliState;
  version: string | null;
  install_command: string;
  sign_in_command: string;
  profile: string;
  models?: string[];
  model?: string;
  problem: { kind: string; message: string } | null;
};

/** Mission Control's header — mirrors settings.telemetry.snapshot().
 *  No tokens-per-second and no quality score: neither is measured, and a
 *  dashboard number nobody measured is a number nobody should act on. */
export type Telemetry = {
  providers: number;
  local_loaded: number;
  loaded_models: { name: string; vram_gb: number; expires_at: string }[];
  requests_today: number;
  turns: { today: number; completed: number; failed: number; cancelled: number; live: number };
  success_rate: number | null;
  latency_ms: number | null;
  open_circuits: number;
  active: string | null;
  local_active: boolean;
  scrubbing: boolean;
  healthy: boolean;
};

/** What a configured provider can do — from the capability registry the
 *  gateway consults, never from a benchmark Primnox has not run. */
export type Capability = {
  name: string;
  model: string;
  local: boolean;
  tool_calling: 'native' | 'emulated' | 'none';
  vision: 'native' | 'emulated' | 'none';
  json_mode: boolean;
  streaming: boolean;
  context_window: number;
  max_output: number;
  parallel_tool_calls: boolean;
  latency_ms: number | null;
  calls: number;
};

/** A guide's front matter, without its body — mirrors guides.index(). */
export type TurnFeedback = { rating: 1 | -1; reason: string | null };
/** `at`, `size`, `of`: the words it is about, as a place in the reply (lib/marks.ts). */
export type MarginNote = { id: string; turn_id: string; at: number; size: number; of: number; text: string; created_at: number; updated_at: number };

export type GuideMeta = {
  slug: string;
  title: string;
  summary: string;
  order: number;
};

export type Guide = GuideMeta & { body: string };

/** One probe of an endpoint — mirrors settings.connections.probe(). */
export type ConnectionTest = {
  ok: boolean;
  /** A failure type from the ported classifier, or 'not_json' / 'no_endpoint'. */
  reason: string;
  error: string;
  latency_ms: number;
  models: string[];
  status: number | null;
  /** Null when the probe tested an endpoint that is not a saved profile. */
  profile?: string | null;
  /** Whether the route keeps what it is sent (backend models/memory_probe.py). */
  memory?: { keeps_history?: boolean; keeps_system?: boolean; served_by?: string | null; error?: string };
};

export type ModelHealth = {
  circuits: Circuit[];
  chain: RouteStep[];
  attempts_allowed: number;
};

/** One row of `GET /tunables` — mirrors tunables.describe() exactly. */
export type Tunable = {
  key: string;
  value: number;
  default: number;
  min: number;
  max: number;
  /** Python's type name: `int` or `float`. Decides the control's step. */
  type: 'int' | 'float';
  /** Where the live value came from. `environment` outranks a stored value, so
   *  a knob resolved that way cannot be changed from this screen. */
  source: 'default' | 'saved' | 'environment';
  env: string;
  summary: string;
  cost: string;
};

/** Rehydrate turns from a history read (state tables), not from events. */
export function turnsFromHistory(rows: any[]): Turn[] {
  return rows.map(r => {
    const turn = turnFromHistory(r);
    return { ...turn, ...fromBlocks(r.assistant_message?.blocks ?? [], turn) };
  });
}

/* What the turn showed while it ran, stored with its reply (chat/turns.py).
   Without it a reopened chat lost every tool step, the reasoning, the record
   of what was allowed automatically, and why a turn stopped. */
function fromBlocks(blocks: any[], turn: Turn): Partial<Turn> {
  if (!Array.isArray(blocks) || blocks.length === 0) return {};
  const pick = (type: string) => blocks.filter(b => b && b.type === type);
  const stored = pick('permission').map((b: any) => ({
    id: b.id, action: b.action, detail: b.detail ?? '', code: b.code || undefined,
    options: b.options ?? [], auto: !!b.auto, resolved: b.resolved ?? null,
  }));
  return {
    thinking: pick('thinking').map((b: any) => b.text).join('\n\n'),
    toolCalls: pick('tool_call').map((b: any) => ({
      name: b.name, status: b.status ?? 'done', arguments: b.arguments, summary: b.summary,
      // A reopened chat keeps the pages its web steps found (tracker 1.15).
      ...(Array.isArray(b.links) ? { links: b.links } : {}),
      ...(Array.isArray(b.todos) ? { todos: b.todos } : {}),
      ...(b.code ? { code: b.code } : {}),
    })),
    // A question still parked comes from the history row itself; keep it.
    permissions: [...stored, ...turn.permissions.filter(p => !stored.some(s => s.id === p.id))],
    notices: pick('notice').map((b: any) => ({ code: b.code, message: b.message })),
    ...(pick('hidden').length ? { hidden: pick('hidden').flatMap((b: any) => b.spans ?? []) } : {}),
  };
}

/* What the person said while the reply was being made (backend chat/told.py): the answer to a question on a card,
   or a note sent while it worked. A reopened chat had lost both. */
function saidMeanwhile(r: any): Partial<Turn> {
  const said: any[] = Array.isArray(r.said) ? r.said : [];
  const asked = said.filter((s) => s?.question != null);
  const notes = said.filter((s) => s && s.question == null);
  return {
    ...(asked.length ? { questions: asked.map((s, i) => ({
      id: `${r.turn_id}:q${i}`, question: String(s.question), options: [], answered: '__text__', answeredText: String(s.text ?? ''),
    })) } : {}),
    ...(notes.length ? { notes: notes.map((s, i) => ({ id: `${r.turn_id}:n${i}`, text: String(s.text ?? ''), status: 'delivered' as const })) } : {}),
  };
}

function turnFromHistory(r: any): Turn {
  return ({
    ...emptyTurn(r.turn_id, r.user_message?.text ?? '', r.user_message?.created_at ?? 0),
    status: r.status as TurnStatus,
    retryOf: r.retry_of ?? null,
    assistantText: r.assistant_message?.text ?? '',
    partial: !!r.assistant_message?.partial,
    error: r.error,
    // Durable, unlike the tool rows around them — so a reopened conversation
    // still offers the documents it produced.
    assets: (r.assets ?? []).map((a: any) => ({
      id: a.id, name: a.name, kind: a.kind, ...(a.bytes ? { bytes: a.bytes } : {}), ...(typeof a.sent === 'boolean' ? { sent: a.sent } : {}),
    })),
    // Durable for the same reason, and missed for years because nothing
    // rendered them: a document the model authored is a row in
    // `turn_workspaces`, so it survives a reload and the canvas comes back
    // with the turn that made it.
    workspaces: (r.workspaces ?? []).map((w: any) => ({
      id: w.id, title: w.title, kind: w.kind, version: w.version,
    })),
    // Artifacts are rows too (backend artifacts/service.for_turn), so the card
    // comes back after a reload, at the version this turn left.
    artifacts: (r.artifacts ?? []).map((a: any) => ({
      id: a.id, title: a.title, kind: a.kind, language: a.language ?? null, version: a.version,
    })),
    // A question this turn is still parked on. The `permission.request` event
    // that announced it is behind our cursor after a reload, so the history
    // read carries it instead — otherwise the turn shows "waiting for you"
    // with no way to answer.
    permissions: r.permission
      ? [{
          id: r.permission.id, action: r.permission.action,
          detail: r.permission.detail, options: r.permission.options ?? [],
          auto: false, resolved: null,
        }]
      : [],
    ...saidMeanwhile(r),
  });
}
