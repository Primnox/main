/* Opening a tester's chats for an admin (Admin › person › Chats), in the
 * admin's own browser. The server hands over only what it keeps: the person's
 * sealed vault and sealed records (web/server/src/admin.ts, which checks the
 * admin's role and that the person was shown the beta condition, and logs it).
 *
 * The vault opens with the built-in passphrase, as the person's own browser
 * does for an account without a passphrase of its own. For someone who chose
 * their own passphrase it doesn't open, and nothing can be read. */
import { unlockVault } from '../../../web/client/src/crypto';
import { toBlob, type WireVault } from '../../../web/client/src/vault/remote';
import { STANDARD_PASSPHRASE } from './engine/session';
import { openRecord } from './engine/seal';
import { AdminError, type SealedChats } from './admin';
import type { TurnRow } from './store';

export type OpenedChat = {
  id: string;
  title: string;
  created_at: number;
  turns: { id: string; at: number; question: string; answer: string; status: string; model: string | null; error: string | null }[];
};

export const OWN_PASSPHRASE =
  'This person turned on their own passphrase, so their chats can\u2019t be opened by anyone else. That\u2019s working as intended.';

export async function openChats(sealed: SealedChats): Promise<OpenedChat[]> {
  if (!sealed.vault) return [];
  let dek: CryptoKey;
  try {
    dek = await unlockVault(STANDARD_PASSPHRASE, toBlob(sealed.vault as unknown as WireVault));
  } catch {
    throw new AdminError(409, OWN_PASSPHRASE);
  }
  const chats = new Map<string, OpenedChat>();
  const turns: { cid: string; t: TurnRow }[] = [];
  await Promise.all(
    sealed.records.map(async (r) => {
      if (!r.body || r.deleted) return;
      try {
        if (r.kind === 'conv') {
          const c = await openRecord<{ title: string; created_at: number }>(dek, 'conv', r.id, r.body);
          chats.set(r.id, { id: r.id, title: c.title || 'Untitled', created_at: c.created_at, turns: [] });
        } else if (r.conversation_id) {
          turns.push({ cid: r.conversation_id, t: await openRecord<TurnRow>(dek, 'turn', r.id, r.body) });
        }
      } catch {
        /* a record that doesn't open is left out */
      }
    }),
  );
  for (const { cid, t } of turns) {
    const c = chats.get(cid);
    if (!c) continue;
    c.turns.push({
      id: t.turn_id,
      at: t.user_message.created_at,
      question: t.user_message.text,
      answer: t.assistant_message?.text ?? '',
      status: t.status,
      model: t.model ?? null,
      error: t.error?.message ?? null,
    });
  }
  const list = [...chats.values()];
  for (const c of list) c.turns.sort((a, b) => a.at - b.at);
  const lastAt = (c: OpenedChat) => c.turns[c.turns.length - 1]?.at ?? c.created_at;
  return list.sort((a, b) => lastAt(b) - lastAt(a));
}
