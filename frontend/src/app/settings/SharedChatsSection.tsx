/* Settings › Privacy & Security › Shared chats: every link that works now, and stopping it (lib/shareChat.ts). Which chat it is, is known
 * here and not to Primnox's server, which has only its number. */
import { useCallback, useEffect, useState } from 'react';
import { Body1, Button, Caption1, makeStyles, tokens } from '@fluentui/react-components';
import { API } from '../../lib/crs';
import { linkOf, listShares, shareError, stopShare, type Share } from '../../lib/shareChat';
import { pageHere, untilWords } from '../ShareChat';
import { Section } from './shared';

const useStyles = makeStyles({
  row: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, padding: `${tokens.spacingVerticalS} 0` },
  words: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', overflowWrap: 'anywhere' },
  dim: { color: tokens.colorNeutralForeground3 },
});

export function SharedChatsSection() {
  const s = useStyles();
  const [list, setList] = useState<Share[] | null>(null);
  const [names, setNames] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const load = useCallback(() => {
    listShares().then((l) => (setList(l), setError(null)), (e) => setError(shareError(e)));
    fetch(`${API}/conversations`).then((r) => r.json()).then((d: { conversations?: { id: string; title: string }[] }) => setNames(Object.fromEntries((d.conversations ?? []).map((c) => [c.id, c.title]))), () => undefined);
  }, []);
  useEffect(load, [load]);
  const stop = async (id: string) => {
    setBusy(id);
    try {
      await stopShare(id);
      setList((l) => l?.filter((x) => x.id !== id) ?? null);
      setError(null);
    } catch (e) {
      setError(shareError(e));
    }
    setBusy(null);
  };
  return (
    <Section title="Shared chats" lead="Chats that anybody with the link can read. A link that is stopped doesn’t open any more, for anybody. Share one from its name at the top of the chat.">
      {error && <Caption1 className={s.dim}>{error}</Caption1>}
      {list?.length === 0 && !error && <Caption1 className={s.dim}>You haven’t shared any chat.</Caption1>}
      {list?.map((x) => (
        <div key={x.id} className={s.row}>
          <div className={s.words}>
            <Body1>{names[x.conversation_id] || 'A chat that isn’t in your list'}</Body1>
            <Caption1 className={s.dim}>Shared {new Date(x.created_at).toLocaleDateString(undefined, { day: 'numeric', month: 'long' })}, {untilWords(x.expires_at)}</Caption1>
          </div>
          {x.key && (
            <Button size="small" aria-label={`Copy the link to ${names[x.conversation_id] || 'this chat'}`} onClick={() => void navigator.clipboard.writeText(linkOf({ id: x.id, key: x.key! }, pageHere())).then(() => setCopied(x.id), () => setError('The link couldn’t be copied. Open the chat, press Share, and copy it there.'))}>
              {copied === x.id ? 'Copied' : 'Copy link'}
            </Button>
          )}
          <Button size="small" disabled={busy !== null} onClick={() => void stop(x.id)} aria-label={`Stop sharing ${names[x.conversation_id] || 'this chat'}`}>{busy === x.id ? 'Stopping…' : 'Stop sharing'}</Button>
        </div>
      ))}
    </Section>
  );
}
