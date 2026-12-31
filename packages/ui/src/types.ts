/* The conversation shapes these components render — CRS/1.0 §8.4.
 *
 * Lifted out of the desktop app's runtime client so the components can be
 * shared. Only the vocabulary comes across: the types and the two constant
 * sets that are read as part of them. The client that fetches, folds and holds
 * a socket open stays with the app that owns a backend, because there is more
 * than one backend now and only one of them is a loopback HTTP server.
 */

export type TurnStatus =
  | 'queued' | 'building_context' | 'thinking' | 'streaming' | 'tool_running'
  | 'awaiting_input' | 'completed' | 'failed' | 'cancelled';

export const TERMINAL: TurnStatus[] = ['completed', 'failed', 'cancelled'];

/** `attempt` counts deliberate presses of Retry, 1 being the original ask. It
 *  has no ceiling — a user retry makes a new turn (§5.2.3) and nothing caps how
 *  many — so there is no companion max. It is optional because an older backend
 *  will not send it, and a missing count must render as no count rather than
 *  as one. */
export type TurnError = {
  code: string;
  message: string;
  retryable: boolean;
  attempt?: number;
};

export type ToolCall = {
  name: string;
  status: string;
  arguments?: any;
  summary?: string;
  /** "ask_first": nothing broke, that is for the person to say (backend memory/whose_words.py). */
  code?: string;
  /** Pages a web tool searched or opened, for the context panel's Links. */
  /** Web pages a tool searched or opened; a search result carries its snippet. */
  links?: { title: string; url: string; snippet?: string }[];
  /** What the `todo` tool put on the person's list, ticked or took off. */
  todos?: { id: number; text: string; state: 'open' | 'done' | 'dropped'; why?: string; due?: number; all_day?: boolean }[];
  /** When the call arrived, in seconds, live only: lets the computer-use panel
   *  put it in order with the window actions, which carry their own time. */
  at?: number;
};

/** One entry in an asset's lineage. `asset_id` repeats once a version has been
 *  reverted to, because reverting appends rather than rewrites. */
export type AssetVersion = {
  version: number;
  asset_id: string;
  summary: string | null;
  created_by_turn_id: string | null;
  created_at: number;
  original_name: string;
  bytes: number;
  sha256: string;
  status: string;
};

export type AssetVersions = {
  versions: AssetVersion[];
  head: string;
  /** 'keep' means superseded bytes are retained and Revert will work.
   *  'history' means the record survives but the file may not. */
  retention: 'keep' | 'history';
};

/* One reveal from the Privacy Mirror: the real value, the placeholder the model
   saw in its place, and what kind of thing it was. */
export type ScrubItem = { original: string; placeholder: string; label: string };

/** A part of your own message that the model never saw: where it is, in UTF-16 units, and what was
 *  sent in its place. Positions only, from what was really sent (backend privacy/mirror.py). */
export type HiddenSpan = { start: number; end: number; label: string; placeholder: string };

/** One sandbox run. A turn may own several (§ExecutionSession). */
export type Artifact = { asset_id: string; name: string; path: string; bytes: number };

export type Execution = {
  id: string;
  runtime: string;
  status: string;
  summary: string;
  output: string[];
  changes: { created: string[]; modified: string[]; deleted: string[] } | null;
  artifacts: Artifact[];
};

export type PermissionRequest = {
  id: string;
  action: string;
  detail: string;
  /* The program being approved, when there is one — shown as code. */
  code?: string;
  options: { id: string; label: string }[];
  auto: boolean;
  resolved: string | null;
};

/* A question the model asked mid-turn. Separate from PermissionRequest on
   purpose — see the reducer case for why they must not be conflated. */
export type UserQuestion = {
  id: string;
  question: string;
  options: { id: string; label: string; description?: string }[];
  answered: string | null;
  /** What the person typed, when they answered in their own words (`__text__`). */
  answeredText?: string | null;
};

/* Desktop tools, whose calls are rendered by ComputerBlock's timeline rather
   than as generic tool rows. Named here rather than in the component so the
   list sits next to the types it belongs to — and so adding a tool to the
   backend has exactly one place to be reflected. */
export const COMPUTER_TOOLS = new Set([
  'list_windows', 'control_window', 'read_window', 'click_element',
  'type_into', 'click_at', 'scroll_window', 'press_keys', 'end_control',
  'undo_last', 'record_workflow', 'replay_workflow',
]);

/* One thing the agent did to an application that is not Primnox.

   Kept apart from ToolCall even though every one of these arrives as a tool
   call too, because the two answer different questions. A tool call says what
   the model asked the runtime for; this says what happened on the user's
   desktop. The distinction matters here in a way it does not for a sandbox
   execution: nothing in this list can be rolled back by Primnox, so the list
   is the record of an irreversible thing rather than a progress indicator. */
export type ComputerAction = {
  id: string;
  kind: 'read' | 'capture' | 'click' | 'type' | 'scroll' | 'keys' | 'undo';
  description: string;
  status: 'running' | 'done' | 'failed';
  detail: string;
  at: number;
};

/* A window the user approved, and everything done to it under that approval. */
export type ComputerSession = {
  id: string;
  handle: string;
  label: string;
  process: string;
  scope: 'read' | 'act';
  ttlS: number;
  startedAt: number;
  endedAt: number | null;
  endReason: string | null;
  actions: ComputerAction[];
};

export type Turn = {
  id: string;
  status: TurnStatus;
  userText: string;
  assistantText: string;
  /* The model's reasoning, when the provider sends it — Anthropic's extended
     thinking (opt-in, since it's a real request change) or a reasoning
     model's unprompted `reasoning_content`. Kept apart from `assistantText`
     rather than prefixed onto it: it renders in its own collapsed block, so
     mixing the two here would mean re-splitting them in every component that
     reads this field instead of once, in the reducer, where the runtime
     already told them apart. */
  thinking: string;
  partial: boolean;
  error: TurnError | null;
  /* The failed turn this one retries (CRS §5.2.3 — a retry is a new turn). Lets
     the screen stop offering Retry on a failure that has already been retried. */
  retryOf?: string | null;
  plan: string | null;
  toolCalls: ToolCall[];
  executions: Execution[];
  workspaces: { id: string; title: string; kind: string; version: number }[];
  /* Artifacts this turn made or changed, each at the version THIS turn left it
     (backend artifacts/service.py). Optional so a host that has none ignores it. */
  artifacts?: { id: string; title: string; kind: string; language?: string | null; version: number }[];
  /** `sent`: attached by the person, not made by the reply. */
  assets: { id: string; name: string; kind: string; bytes?: number; sent?: boolean }[];
  /* Every question this turn asked, in the order it asked them. */
  permissions: PermissionRequest[];
  questions: UserQuestion[];
  /* Windows this turn took control of. Several can be live at once — driving
     a browser and a spreadsheet in one task is ordinary — and each renders
     its own timeline, because interleaving two applications into one list
     would make it impossible to see which one an action happened in. */
  computer: ComputerSession[];
  /* What the Privacy Mirror replaced before this turn left the device, and what
     each placeholder stood for. Emitted as `privacy.scrub` only when something
     was actually scrubbed, and only over this socket — the map itself never
     leaves the machine. Empty means nothing matched, which is a different
     statement from "the mirror was off"; the composer badge carries that one. */
  privacyScrub: ScrubItem[];
  /** What this exchange put into permanent memory, in the words it was kept in. */
  remembered?: { id: string; text: string }[];
  /** The bars over your message (app/HiddenWords.tsx); absent when nothing in it was hidden. */
  hidden?: HiddenSpan[];
  /* How the turn ended when that is not the reply itself — it hit the step
     limit, or stopped a repeated tool call. Said beside the reply rather than
     inside it, so it is not copied as the assistant's words. */
  notices?: TurnNotice[];
  /* The lesson topic when this turn asked plainly to be taught and Study should
     open on it (backend study/chat_offers.py). Set only from the live event,
     never from history, so a reopened chat doesn't open Study again. */
  studyOpen?: string;
  /* Corrections the user sent while this turn was working, delivered into it
     with its next tool result (backend kernel/steering.py). Events only, so a
     reload drops them from view; the model already had them. */
  notes?: TurnNote[];
  /* Set when the anti-drift check judged the finished reply may not answer what
     was asked. Said beside the reply and offered a focused retry; the reply
     itself is never rewritten, and nothing here is persisted, so a reload
     drops it. */
  driftNotice?: DriftNotice | null;
  /* Replies ahead of this one while it waits for a free slot on the local
     model (Ollama serves a fixed number at once); 0 or absent once sent. */
  waitingAhead?: number;
  /* How far the Privacy Mirror is, in percent, while it reads a long request
     before it goes to a hosted model; absent the rest of the time. */
  checking?: number;
  /* How much of the chat this reply could see (context.used): older turns sent
     as a running summary, or left out when even that did not fit. */
  contextUsed?: { summarized: number; dropped: number };
  createdAt: number;
};

export type TurnNotice = { code: string; message: string };

/* pending: sent, not read yet. delivered: in front of the model. missed: the
   turn ended first, and the note goes out as an ordinary message instead. */
export type TurnNote = { id: string; text: string; status: 'pending' | 'delivered' | 'missed' };

/* `checks` names the failed checks (format, grounded, focus, convention,
   citation, answers, contradiction); `reasons` says what each one found. */
export type DriftNotice = { message: string; checks: string[]; reasons: string[] };

export type ConversationState = {
  id: string | null;
  turns: Turn[];
  /** Global cursor — one number, not a map of per-conversation cursors (§3.1). */
  cursor: number;
  connected: boolean;
  synced: boolean;
  /** Nothing in this conversation is written to disk (§11.2). */
  incognito: boolean;
  /** An incognito conversation the runtime no longer holds. §11.2.3 requires
      this to be said out loud rather than shown as an empty transcript. */
  gone: boolean;
  /** Started with memory off: this chat neither reads nor writes memory. Fixed
      after the first message. */
  memoryOff?: boolean;
  /** Files in this conversation the backend couldn't read: asset id → why.
      `asset.failed` carries no turn when the file was attached before sending. */
  failedAssets?: Record<string, string>;
};
