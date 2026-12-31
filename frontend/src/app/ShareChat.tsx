import { useEffect, useMemo, useState } from 'react';
import {
  Body1, Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Dropdown, Field, Input, MessageBar, MessageBarBody, Option, Radio, RadioGroup,
  makeStyles, tokens,
} from '@fluentui/react-components';
import { PnxCopy, PnxCheck } from '@primnox/ui';
import { IS_WEB } from '../lib/platform';
import { listShares, makeShare, shareError, stopShare, WEB_APP, chatToShare, type Share } from '../lib/shareChat';
import { Dialog } from './Dialog';

const useStyles = makeStyles({
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL },
  dim: { color: tokens.colorNeutralForeground3 },
  link: { display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center' },
  grow: { flex: 1, minWidth: 0 },
  had: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, flexWrap: 'wrap' },
});
const HOW_LONG: [string, number | null][] = [['1 day', 1], ['7 days', 7], ['30 days', 30], ['90 days', 90], ['Until I stop it', null]];
export const untilWords = (iso: string | null): string => (iso ? `until ${new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'long' })}` : 'until you stop it');
const pageHere = () => (IS_WEB ? `${window.location.origin}${window.location.pathname}` : WEB_APP);

/** Says what others will see before anything goes, and then gives the link, once. */
export function ShareChat({ open, onClose, conversationId, title, turns }: { open: boolean; onClose: () => void; conversationId: string; title: string; turns: Parameters<typeof chatToShare>[1] }) {
  const s = useStyles();
  const all = useMemo(() => (open ? chatToShare(title, turns) : null), [open, title, turns]);
  const [what, setWhat] = useState<'all' | 'last'>('all');
  const [days, setDays] = useState<number | null>(30);
  const [had, setHad] = useState<Share[]>([]);
  const [link, setLink] = useState<{ link: string; expires_at: string | null } | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    setLink(null);
    setCopied(false);
    setError(null);
    setWhat('all');
    // Not known is not worth an error here: Settings has the whole list.
    listShares().then((l) => setHad(l.filter((x) => x.conversation_id === conversationId)), () => setHad([]));
  }, [open, conversationId]);

  const chat = all && what === 'last' ? { ...all, turns: all.turns.slice(-1) } : all;
  const make = async () => {
    if (!chat) return;
    setBusy(true);
    setError(null);
    try {
      const made = await makeShare(conversationId, chat, days, pageHere());
      setLink(made);
      setCopied(await navigator.clipboard.writeText(made.link).then(() => true, () => false));
    } catch (e) {
      setError(shareError(e));
    }
    setBusy(false);
  };
  const stop = async () => {
    setBusy(true);
    try {
      for (const x of had) await stopShare(x.id);
      setHad([]);
    } catch (e) {
      setError(shareError(e));
    }
    setBusy(false);
  };
  const n = all?.turns.length ?? 0;
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{link ? 'Your link is ready' : 'Share this chat'}</DialogTitle>
          <DialogContent className={s.form}>
            {error && <MessageBar intent="error" layout="multiline"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
            {link ? (
              <>
                <div className={s.link}>
                  <Input className={s.grow} readOnly value={link.link} aria-label="Link to this chat" onFocus={(e) => e.target.select()} />
                  <Button icon={copied ? <PnxCheck /> : <PnxCopy />} onClick={() => void navigator.clipboard.writeText(link.link).then(() => setCopied(true), () => setCopied(false))}>
                    {copied ? 'Copied' : 'Copy'}
                  </Button>
                </div>
                <Body1>Anybody with this link can read the chat, {untilWords(link.expires_at)}. You can stop it in Settings › Privacy &amp; Security.</Body1>
                <Caption1 className={s.dim}>Keep the link if you need it again. Primnox can’t show it a second time: the key to the chat is in it and nowhere else.</Caption1>
              </>
            ) : (
              <>
                {had.length > 0 && (
                  <div className={s.had}>
                    <Body1 className={s.grow}>
                      {had.length === 1 ? `This chat has a link already, ${untilWords(had[0]!.expires_at)}.` : `This chat has ${had.length} links already.`} What was written since isn’t in it.
                    </Body1>
                    <Button size="small" disabled={busy} onClick={() => void stop()}>{had.length === 1 ? 'Stop that link' : 'Stop them'}</Button>
                  </div>
                )}
                <Body1>
                  Anybody who has the link can read it, without an account. It is a copy: what you write later isn’t in it, and neither are your files, artifacts, memory or name.
                </Body1>
                <Field label="What to share">
                  <RadioGroup value={what} onChange={(_, d) => setWhat(d.value === 'last' ? 'last' : 'all')}>
                    <Radio value="all" label={`The whole chat, ${n === 1 ? '1 message' : `${n} messages`} and the answers`} />
                    <Radio value="last" label="Only the last message and its answer" />
                  </RadioGroup>
                </Field>
                <Field label="The link works for">
                  <Dropdown value={HOW_LONG.find(([, d]) => d === days)![0]} selectedOptions={[String(days)]} onOptionSelect={(_, d) => setDays(d.optionValue === 'null' ? null : Number(d.optionValue))}>
                    {HOW_LONG.map(([name, d]) => <Option key={name} value={String(d)}>{name}</Option>)}
                  </Dropdown>
                </Field>
                <Caption1 className={s.dim}>Look through the chat first for anything private. The copy is locked before it leaves {IS_WEB ? 'this browser' : 'this PC'}, and Primnox’s server can’t read it.</Caption1>
              </>
            )}
          </DialogContent>
          <DialogActions>
            <Button onClick={onClose}>{link ? 'Done' : 'Cancel'}</Button>
            {!link && <Button appearance="primary" disabled={busy || n === 0} onClick={() => void make()}>{busy ? 'Making the link…' : 'Make a link'}</Button>}
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
