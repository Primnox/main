/* Settings › Account › Chats on the web too, on the PC: the same chats and memory here and in Primnox Web (backend sync/).
 *
 * The switch, what it is doing in words, and the three things only a person can settle: their own passphrase, an account
 * that is full, and many chats deleted on the web at once. */
import { useCallback, useEffect, useState } from 'react';
import { Button, Caption1, Input, MessageBar, MessageBarActions, MessageBarBody, Switch, Text, makeStyles, tokens } from '@fluentui/react-components';
import { api, friendlyError, type WebSync } from '../../lib/crs';
import { isComposing } from '../../lib/keys';
import { WhatGoes } from '../account/OnTheWeb';
import { Section, StatusDot, useSettingsStyles, type Tone } from './shared';

const LOOK_MS = 3000;

const useStyles = makeStyles({
  rows: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, marginTop: tokens.spacingVerticalM },
  status: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  words: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  input: { minWidth: '220px', maxWidth: '420px', flexGrow: 1 },
});

const many = (n: number, one: string, more: string) => `${n.toLocaleString()} ${n === 1 ? one : more}`;

/** What it is doing, in words, and the dot beside it. */
export function describeSync(v: WebSync): { tone: Tone; text: string } {
  if (!v.on) return { tone: 'idle', text: 'Off. New chats and what Primnox learns stay on this PC.' };
  const there = `${many(v.counts.chats, 'chat', 'chats')} and ${many(v.counts.facts, 'fact', 'facts')}`;
  switch (v.state) {
    case 'ok':
      return { tone: 'ok', text: `The same in both places: ${there}.` };
    case 'sending':
      return { tone: 'ok', text: `Sending ${many(v.left, 'thing', 'things')} to Primnox Web…` };
    case 'needs_passphrase':
      return { tone: 'warn', text: 'You set a passphrase of your own in Primnox Web. Type it once, so that this PC can open your chats there.' };
    case 'signed_out':
      return { tone: 'bad', text: 'Your sign-in has ended. Sign out above and in again to go on.' };
    case 'offline':
      return { tone: 'warn', text: 'Primnox Web can’t be reached right now. This PC goes on by itself, and catches up when it can.' };
    case 'full':
      return { tone: 'bad', text: `Your account on the web is full. ${many(v.left, 'change', 'changes')} stay on this PC until there is room. Deleting old chats makes some.` };
    case 'resting':
      return { tone: 'warn', text: 'Primnox’s team has paused this for a moment. Nothing is lost: it goes on by itself.' };
    case 'many_gone':
      return { tone: 'warn', text: 'Waiting for your answer below.' };
    case 'locked':
      return { tone: 'warn', text: 'Waiting until your data on this PC is unlocked.' };
    default:
      return { tone: 'warn', text: 'Connecting to Primnox Web…' };
  }
}

export function WebSyncSection() {
  const s = useSettingsStyles();
  const styles = useStyles();
  const [v, setV] = useState<WebSync | null>(null);
  const [words, setWords] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    const load = () => api.webSync().then((x) => live && setV(x)).catch(() => undefined);
    void load();
    const timer = setInterval(load, LOOK_MS);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, []);

  const act = useCallback(async (p: Promise<WebSync>) => {
    setBusy(true);
    setError(null);
    try {
      setV(await p);
      setWords('');
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setBusy(false);
    }
  }, []);

  if (!v) return null;
  const said = describeSync(v);
  const stays = [
    v.counts.here && `${many(v.counts.here, 'chat stays', 'chats stay')} on this PC, because a model on it answered in them or they are Code sessions.`,
    v.counts.large && `${many(v.counts.large, 'message is', 'messages are')} too long for the web.`,
  ].filter(Boolean);
  return (
    <Section
      title="Chats on the web too"
      lead="The same chats, projects, artifacts and memory on this PC and in Primnox Web."
      control={
        <Switch
          checked={v.on}
          disabled={busy || !v.signed_in}
          onChange={(_, d) => void act(api.setWebSync(d.checked))}
          aria-label="Chats on the web too"
        />
      }
    >
      <div className={styles.rows}>
        <div className={styles.status} role="status">
          <StatusDot tone={said.tone} />
          <Text>{said.text}</Text>
        </div>
        {v.on && stays.length > 0 && <Caption1 className={s.sub}>{stays.join(' ')}</Caption1>}
        {v.state === 'needs_passphrase' && (
          <div className={styles.words}>
            <Input
              className={styles.input}
              type="password"
              value={words}
              onChange={(_, d) => setWords(d.value)}
              onKeyDown={(e) => e.key === 'Enter' && !isComposing(e) && words.trim() && void act(api.unlockWebSync(words))}
              aria-label="Your passphrase, or the 24 recovery words"
              placeholder="Your passphrase, or the 24 recovery words"
            />
            <Button disabled={busy || !words.trim()} onClick={() => void act(api.unlockWebSync(words))}>
              Open
            </Button>
          </div>
        )}
        {v.state === 'many_gone' && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              {many(v.going, 'chat was', 'chats were')} deleted in Primnox Web at once. Delete them on this PC too? That can’t be undone. If it wasn’t you, keep
              them and change your password.
            </MessageBarBody>
            <MessageBarActions>
              <Button disabled={busy} onClick={() => void act(api.webSyncGone(false))}>
                Keep them, in both places
              </Button>
              <Button disabled={busy} onClick={() => void act(api.webSyncGone(true))}>
                Delete them here too
              </Button>
            </MessageBarActions>
          </MessageBar>
        )}
        {error && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{error}</MessageBarBody>
          </MessageBar>
        )}
        <WhatGoes />
        {v.on && <Caption1 className={s.sub}>Switched off, nothing more goes to the web or comes from it. What is there already stays there until you delete it there.</Caption1>}
      </div>
    </Section>
  );
}
