/* The signed-in web build's chats and keys: web/client's encrypted runtime,
 * seen through the desktop interface's shapes.
 *
 * PrimnoxClient (web/client/src/client.ts) owns sign-in, the vault, the sealed
 * event log on Render and the live feed. This adapter is the narrow surface
 * WebBackend uses: a snapshot of every synced chat, a way to send a turn, and
 * the vault's provider list. WebBackend never sees a key it didn't put there
 * or a ciphertext; the client never sees a desktop shape.
 */
import type { PrimnoxClient } from '../../../web/client/src/client';
import type { ConversationMetaPatch, TurnError, TurnStatus } from '../../../web/client/src/runtime/events';
import type { LocalTurnEvent, RunTurnResult } from '../../../web/client/src/runtime/turn';
import type { Profile, ProfileInput } from '../../../web/client/src/vault/keys';
import type { ProfileRow } from './store';
import { toModelProfile } from './profiles';

export type { ConversationMetaPatch };

export type SyncedTurn = {
  id: string;
  seq: number;
  retryOf: string | null;
  status: TurnStatus;
  userText: string;
  assistantText: string;
  error: TurnError | null;
  createdAt: number;
};

export type SyncedConversation = {
  id: string;
  title: string | null;
  pinnedAt: number | null;
  archivedAt: number | null;
  deleted: boolean;
  memoryOff: boolean;
  folderId: string | null;
  createdAt: number;
  updatedAt: number;
  turns: SyncedTurn[];
};

export type SyncSend = {
  conversationId: string;
  turnId: string;
  text: string;
  retryOf: string | null;
  history: { role: 'user' | 'assistant'; text: string }[];
  profileName: string | null;
  systemPrompt: string;
  onEvent: (e: LocalTurnEvent) => void;
};

export interface ChatSync {
  /** Every chat in the account, oldest event first within each. */
  snapshot(): SyncedConversation[];
  /** Called after the snapshot changes: this device's turns and other devices'. */
  subscribe(fn: () => void): () => void;
  setMeta(conversationId: string, patch: ConversationMetaPatch): Promise<void>;
  send(a: SyncSend): Promise<RunTurnResult>;
  cancel(turnId: string): void;
  profiles(): { rows: ProfileRow[]; active: string | null };
  saveProfiles(rows: ProfileRow[], active: string | null): Promise<void>;
  account(): { email: string | null };
  signOut(): Promise<void>;
}

/** Where each provider's own API lives, for the desktop's profile rows. */
const BASE: Record<Profile['provider'], string> = {
  openrouter: 'https://openrouter.ai/api/v1',
  anthropic: 'https://api.anthropic.com',
  gemini: 'https://generativelanguage.googleapis.com/v1beta/openai',
  groq: 'https://api.groq.com/openai/v1',
};

export function rowFromProfile(p: Profile): ProfileRow {
  return {
    name: p.name,
    base_url: p.baseUrl ?? BASE[p.provider] ?? '',
    api_type: p.provider === 'anthropic' ? 'anthropic' : 'openai',
    model: p.model,
    kind: 'cloud',
    api_key: p.apiKey,
    models: p.models ?? [],
  };
}

export function profileFromRow(r: ProfileRow): ProfileInput {
  const m = toModelProfile(r);
  return {
    name: r.name,
    provider: m.provider,
    model: r.model,
    apiKey: r.api_key,
    ...(m.baseUrl ? { baseUrl: m.baseUrl } : {}),
    ...(r.models?.length ? { models: r.models } : {}),
  };
}

export function syncFrom(client: PrimnoxClient): ChatSync {
  let cachedFor: unknown = null;
  let cached: SyncedConversation[] = [];
  // Stop pressed before the server had the turn: the client has no handle for
  // it yet, so it's cancelled as soon as it starts.
  const stopEarly = new Set<string>();

  const snapshot = (): SyncedConversation[] => {
    const state = client.runtime.getState();
    if (state === cachedFor) return cached;
    cachedFor = state;
    cached = Object.values(state.conversations).map((c) => ({
      id: c.id,
      title: c.meta.title ?? null,
      pinnedAt: c.meta.pinned ? (c.meta.pinnedAt ?? c.createdAt) : null,
      archivedAt: c.meta.archived ? (c.meta.archivedAt ?? c.updatedAt) : null,
      deleted: !!c.meta.deleted,
      memoryOff: !!c.meta.memory_off,
      folderId: c.meta.folder_id ?? null,
      createdAt: c.createdAt,
      updatedAt: c.updatedAt || c.createdAt,
      turns: c.turnOrder
        .map((id) => c.turns[id]!)
        .filter((t) => t.userText !== null)
        .map((t, i) => ({
          id: t.id,
          seq: t.seqInConversation || i + 1,
          retryOf: t.retryOf,
          status: t.status,
          userText: t.userText ?? '',
          assistantText: t.assistantText,
          error: t.error,
          createdAt: t.createdAt,
        })),
    }));
    return cached;
  };

  return {
    snapshot,
    subscribe: (fn) => client.runtime.subscribe(fn),
    setMeta: (id, patch) => client.setConversationMeta(id, patch),
    send: (a) => {
      const named = a.profileName ? client.listProfiles().find((p) => p.name === a.profileName) : undefined;
      return client.send(a.conversationId, a.text, {
        profileId: named?.id,
        history: a.history,
        turnId: a.turnId,
        retryOf: a.retryOf,
        systemPrompt: a.systemPrompt,
        onEvent: (e) => {
          if (stopEarly.delete(a.turnId)) client.cancel(a.turnId);
          a.onEvent(e);
        },
      });
    },
    cancel: (turnId) => {
      stopEarly.add(turnId);
      client.cancel(turnId);
    },
    profiles: () => {
      const list = client.listProfiles();
      const active = list.find((p) => p.id === client.activeProfileId())?.name ?? list[0]?.name ?? null;
      return { rows: list.map(rowFromProfile), active };
    },
    saveProfiles: async (rows, active) => {
      await client.replaceProfiles(rows.map(profileFromRow), active);
    },
    account: () => ({ email: client.auth.getSnapshot().session?.email ?? null }),
    signOut: async () => {
      client.lock();
      await client.auth.signOut();
    },
  };
}
