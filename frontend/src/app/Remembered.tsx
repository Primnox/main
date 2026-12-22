/* "Remembered: Lives in Pune." What an exchange put into permanent memory, said where it happened, in
 * memory's own colour, with a way to take it out again. Primnox had always announced it and never
 * shown it: things were remembered without a word. */
import { useEffect, useState } from 'react';
import { Button, Caption1, Link } from '@fluentui/react-components';
import { PnxMemory } from '@primnox/ui';
import { api, errorText } from '../lib/crs';
import { IS_WEB } from '../lib/platform';

export type Kept = { id: string; text: string };

/** What the replies of a chat had put into memory before it was opened. */
export function useRemembered(chatId: string | null, incognito: boolean): Record<string, Kept[]> {
  const [by, setBy] = useState<Record<string, Kept[]>>({});
  useEffect(() => {
    setBy({});
    if (!chatId || incognito || IS_WEB) return undefined;
    let live = true;
    api.remembered(chatId).then((r) => {
      if (!live || !Array.isArray(r?.remembered)) return;
      const next: Record<string, Kept[]> = {};
      for (const m of r.remembered) (next[m.turn_id] ??= []).push({ id: m.id, text: m.text });
      setBy(next);
    }, () => undefined);
    return () => {
      live = false;
    };
  }, [chatId, incognito]);
  return by;
}

export function Remembered({ before, now, onOpenMemory }: { before?: Kept[]; now?: Kept[]; onOpenMemory: () => void }) {
  const [gone, setGone] = useState<ReadonlySet<string>>(new Set());
  const [failed, setFailed] = useState<string | null>(null);
  const kept = [...new Map([...(before ?? []), ...(now ?? [])].map((m) => [m.id, m])).values()];
  const still = kept.filter((m) => !gone.has(m.id));
  if (!kept.length) return null;
  if (!still.length) return <Caption1 className="pnx-kept" role="status">Forgotten.</Caption1>;
  const forget = async (m: Kept) => {
    setFailed(null);
    try {
      await api.forgetMemory(m.id);
      setGone((g) => new Set([...g, m.id]));
    } catch (e) {
      setFailed(errorText(e, 'That could not be forgotten.'));
    }
  };
  return (
    <div className="pnx-kept">
      {still.map((m) => (
        <div key={m.id} className="pnx-kept-one">
          <PnxMemory fontSize={16} aria-hidden="true" />
          <Caption1>
            <Link as="button" className="pnx-kept-word" onClick={onOpenMemory} title="Open Memory">Remembered</Link>: {m.text}
          </Caption1>
          <Button className="pnx-kept-forget" appearance="transparent" size="small" aria-label={`Forget: ${m.text}`} onClick={() => void forget(m)}>Forget</Button>
        </div>
      ))}
      {failed && <Caption1 role="alert">{failed}</Caption1>}
    </div>
  );
}
