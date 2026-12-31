import { useEffect, useMemo, useState } from 'react';
import {
  Body1, Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Dropdown, Field, Input, MessageBar, MessageBarBody, Option, Radio, RadioGroup,
  makeStyles, tokens,
} from '@fluentui/react-components';
import { PnxCopy, PnxCheck } from '@primnox/ui';
import { IS_WEB } from '../lib/platform';
import { chatToShare, linkOf, listShares, makeShare, renewShare, shareError, stopShare, WEB_APP, type Share, type What } from '../lib/shareChat';
import { Dialog } from './Dialog';

const useStyles = makeStyles({
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL },
  dim: { color: tokens.colorNeutralForeground3 },
  link: { display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center' },
  grow: { flex: 1, minWidth: 0 },
  whole: { whiteSpace: 'nowrap' },
  had: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, flexWrap: 'wrap' },
});
const HOW_LONG: [string, number | null][] = [['1 day', 1], ['7 days', 7], ['30 days', 30], ['90 days', 90], ['Until I stop it', null]];
export const untilWords = (iso: string | null): string => (iso ? `until ${new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'long' })}` : 'until you stop it');
/** The page a link opens: this one on the web, so that a copy of Primnox Web elsewhere makes links to itself. */
export const pageHere = () => (IS_WEB ? `${window.location.origin}${window.location.pathname}` : WEB_APP);

/** One link for a chat. Without one: what others will see, before anything goes. With one: the link, to copy, renew or stop. */
export function ShareChat({ open, onClose, conversationId, title, turns }: { open: boolean; onClose: () => void; conversationId: string; title: string; turns: Parameters<typeof chatToShare>[1] }) {
  const s = useStyles();
  const all = useMemo(() => (open ? chatToShare(title, turns) : null), [open, title, turns]);
  const [what, setWhat] = useState<What>('all');
  const [days, setDays] = useState<number | null>(30);
  const [here, setHere] = useState<(Share & { key: string }) | null>(null);
  const [elsewhere, setElsewhere] = useState<Share[]>([]);
  const [looking, setLooking] = useState(false);
  const [said, setSaid] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    let gone = false;
    setHere(null);
    setElsewhere([]);
    setSaid(null);
    setError(null);
    setWhat('all');
    setLooking(true);
    listShares()
      .then((l) => {
        if (gone) return;
        const its = l.filter((x) => x.conversation_id === conversationId);
        const mine = its.find((x): x is Share & { key: string } => !!x.key) ?? null;
        setHere(mine);
        setWhat(mine?.what ?? 'all');
        setElsewhere(its.filter((x) => !x.key));
      }, (e) => !gone && setError(shareError(e)))
      .finally(() => !gone && setLooking(false));
    return () => {
      gone = true;
    };
  }, [open, conversationId]);

  const chat = all && what === 'last' ? { ...all, turns: all.turns.slice(-1) } : all;
  const doing = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    setSaid(null);
    await fn().catch((e) => setError(shareError(e)));
    setBusy(false);
  };
  const copy = async (x: { id: string; key: string }) => setSaid(await navigator.clipboard.writeText(linkOf(x, pageHere())).then(() => 'Copied.', () => 'Select the link and copy it.'));
  const make = () => doing(async () => {
    const made = await makeShare(conversationId, chat!, days, what);
    setHere(made);
    await copy(made);
  });
  const renew = () => doing(async () => {
    await renewShare(here!, chat!, what);
    setHere({ ...here!, what });
    setSaid('Updated. The same link shows the chat as it is now.');
  });
  const stop = (some: Share[]) => doing(async () => {
    for (const x of some) await stopShare(x.id);
    setHere((h) => (some.some((x) => x.id === h?.id) ? null : h));
    setElsewhere((l) => l.filter((x) => !some.includes(x)));
    setSaid('Stopped. Nobody can open that link any more.');
  });
  const n = all?.turns.length ?? 0;
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{here ? 'This chat is shared' : 'Share this chat'}</DialogTitle>
          <DialogContent className={s.form}>
            {error && <MessageBar intent="error" layout="multiline"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
            {here && (
              <div className={s.link}>
                <Input className={s.grow} readOnly value={linkOf(here, pageHere())} aria-label="Link to this chat" onFocus={(e) => e.target.select()} />
                <Button icon={said === 'Copied.' ? <PnxCheck /> : <PnxCopy />} onClick={() => void copy(here)}>{said === 'Copied.' ? 'Copied' : 'Copy'}</Button>
              </div>
            )}
            <Body1>
              {here
                ? `Anybody with this link can read a copy of the chat, ${untilWords(here.expires_at)}. What you write later is only in it once you update it.`
                : 'Anybody who has the link can read a copy of the chat, without an account. What you write later isn’t in it until you update it, and your files, artifacts, memory and name never are.'}
            </Body1>
            <Field label="What to share">
              <RadioGroup value={what} onChange={(_, d) => setWhat(d.value === 'last' ? 'last' : 'all')}>
                <Radio value="all" label={`The whole chat, ${n === 1 ? '1 message' : `${n} messages`} and the answers`} />
                <Radio value="last" label="Only the last message and its answer" />
              </RadioGroup>
            </Field>
            {!here && (
              <>
                <Field label="The link works for">
                  <Dropdown value={HOW_LONG.find(([, d]) => d === days)![0]} selectedOptions={[String(days)]} onOptionSelect={(_, d) => setDays(d.optionValue === 'null' ? null : Number(d.optionValue))}>
                    {HOW_LONG.map(([name, d]) => <Option key={name} value={String(d)}>{name}</Option>)}
                  </Dropdown>
                </Field>
                <Caption1 className={s.dim}>Look through the chat first for anything private. The copy is locked before it leaves {IS_WEB ? 'this browser' : 'this PC'}, and Primnox’s server can’t read it.</Caption1>
              </>
            )}
            {elsewhere.length > 0 && (
              <div className={s.had}>
                <Caption1 className={s.grow}>
                  {elsewhere.length === 1 ? 'A link to this chat was made on another device. It can be copied and updated there.' : `${elsewhere.length} links to this chat were made on other devices. They can be copied and updated there.`}
                </Caption1>
                <Button size="small" disabled={busy} onClick={() => void stop(elsewhere)}>{elsewhere.length === 1 ? 'Stop that link' : 'Stop them'}</Button>
              </div>
            )}
            {said && said !== 'Copied.' && <Caption1 className={s.dim} role="status">{said}</Caption1>}
          </DialogContent>
          {here && (
            <DialogActions position="start">
              <Button className={s.whole} disabled={busy} onClick={() => void stop([here])}>Stop sharing</Button>
            </DialogActions>
          )}
          <DialogActions>
            <Button onClick={onClose}>{here ? 'Done' : 'Cancel'}</Button>
            {here
              ? <Button className={s.whole} appearance="primary" disabled={busy || n === 0} onClick={() => void renew()}>{busy ? 'One moment…' : 'Update link'}</Button>
              : <Button appearance="primary" disabled={busy || looking || n === 0} onClick={() => void make()}>{busy ? 'Making the link…' : 'Make a link'}</Button>}
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
