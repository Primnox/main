import { useState } from 'react';
import { Body1, Button, Caption1, MessageBar, MessageBarBody, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { api, friendlyError } from '../../lib/crs';
import { useAccount } from './context';

const useStyles = makeStyles({
  panel: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL },
  title: { margin: 0 },
  words: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  lead: { color: tokens.colorNeutralForeground2 },
  fine: { color: tokens.colorNeutralForeground3 },
  list: { margin: 0, paddingLeft: tokens.spacingHorizontalXL, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground2 },
  actions: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS },
  wide: { flexDirection: 'column', '& > button': { width: '100%' } },
});

/* Chats and memory are in the person's Primnox account, and so on every device they sign in on (the owner's decision of 2026-12-31;
 * until then it was a question, and before 2026-12-30 two separate stores). It is told before anything goes, once to each person,
 * because these are private chats: who could open them, what stays on this PC, and that deleting works in both places. Nothing is sent
 * until they go on from here, and whoever doesn't want it says so in the same place. Who had said no is not asked again.
 * Said here in full, and again in Settings. */
export function WhatGoes() {
  const styles = useStyles();
  return (
    <div className={styles.words}>
      <Body1 className={styles.lead}>
        Your chats, projects, artifacts and memory are the same on this PC and in Primnox Web, in any browser you sign in on. What you delete in
        one place is deleted in the other.
      </Body1>
      <ul className={styles.list}>
        <li>An encrypted copy is kept on Primnox’s server. Primnox could open it, unless you set your own passphrase in Primnox Web.</li>
        <li>Incognito chats, chats with a model on this PC, Code sessions and the files themselves stay here.</li>
        <li>The Privacy Mirror works only here. In Primnox Web, names and numbers go to the model as you write them.</li>
      </ul>
    </div>
  );
}

export function OnTheWebAnswer({ onDone, wide }: { onDone?: () => void; wide?: boolean }) {
  const styles = useStyles();
  const { account, setAccount } = useAccount();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const say = async (on: boolean) => {
    setBusy(true);
    setError(null);
    try {
      await api.setWebSync(on);
      onDone?.();
      setAccount({ ...account, sync_asked: true });
    } catch (e) {
      setError(friendlyError(e));
      setBusy(false);
    }
  };
  return (
    <>
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      <div className={wide ? `${styles.actions} ${styles.wide}` : styles.actions}>
        <Button appearance="primary" size={wide ? 'large' : 'medium'} disabled={busy} onClick={() => void say(true)}>
          Continue
        </Button>
        <Button appearance="subtle" size={wide ? 'large' : 'medium'} disabled={busy} onClick={() => void say(false)}>
          Keep them only on this PC
        </Button>
      </div>
    </>
  );
}

/** For who has used Primnox before; the first screens ask new people (setup/Setup.tsx). */
export function OnTheWeb() {
  const styles = useStyles();
  return (
    <div className={styles.panel}>
      <Title2 as="h1" className={styles.title}>Your chats go where you go</Title2>
      <WhatGoes />
      <Body1>When you continue, the chats that are already on this PC are added to your account.</Body1>
      <OnTheWebAnswer />
      <Caption1 className={styles.fine}>You can change this in Settings, under Account.</Caption1>
    </div>
  );
}
