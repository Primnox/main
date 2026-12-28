/* Settings › Account and Settings › Models, AI credits: Primnox pays for the replies. Whether this account has them, what became of a request,
 * and a way to ask (app/account/credits.ts; answered in Admin › Requests). No amounts: nobody is shown what they have
 * used or what is left. A break is said, with when it ends, because replies stop for it. */
import { useState } from 'react';
import { Body1, Button, Caption1, Field, MessageBar, MessageBarActions, MessageBarBody, Text, Textarea, makeStyles, tokens } from '@fluentui/react-components';
import { PnxCheckCircleFilled } from '@primnox/ui';
import { IS_WEB } from '../lib/platform';
import { onAnotherPc, useAiCredits } from '../app/account/credits';
import { Section } from '../app/settings/shared';
import { BETA_CONDITION } from './BetaNotice';
import { whenFree } from '../../../web/client/src/model/testerCredit';

const useStyles = makeStyles({
  /* The condition stands on its own: run into the line above it was
     six grey lines nobody read. */
  condition: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS, marginTop: tokens.spacingVerticalS, maxWidth: '76ch' },
  dim: { color: tokens.colorNeutralForeground3 },
  ask: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalM, maxWidth: '64ch' },
  note: { width: '100%' },
  row: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: tokens.spacingHorizontalM },
});

const day = (iso: string) => new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'long' });

/** `onUsed`: this app answers on them from now on, so what lists the models can look again. */
export function BetaCreditSection({ onUsed }: { onUsed?: () => void } = {}) {
  const s = useStyles();
  const { credits, busy, error, ask, use } = useAiCredits();
  const [note, setNote] = useState('');
  // Nothing to say and nothing to ask: signed out, or the server didn't answer.
  if (!credits || (!credits.has && !credits.can_ask && !credits.request)) return null;
  const now = Date.now();
  const paused = credits.paused_until !== null && credits.paused_until > now;
  // An admin's own break lasts until they end it, kept as a date nobody will see.
  const forNow = paused && new Date(credits.paused_until!).getFullYear() < 2900;
  const waiting = credits.request?.state === 'pending';
  const no = !credits.has && credits.request?.state === 'declined';
  return (
    <Section
      title="AI credits"
      lead={
        !credits.has ? 'With AI credits, Primnox pays for your replies. You need no key and no model of your own.'
          : IS_WEB ? 'You have them: Primnox pays for your replies on the beta credit model.'
            : credits.in_use ? 'You have them, and this app is using them: Primnox pays for your replies.'
              : 'You have them: Primnox can pay for your replies in this app too.'
      }
    >
      {error && (
        <MessageBar intent={onAnotherPc(error) ? 'info' : 'error'} layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
          {onAnotherPc(error) && (
            <MessageBarActions>
              <Button size="small" disabled={busy !== null} onClick={() => void use(true).then((ok) => ok && onUsed?.())}>Use them here</Button>
            </MessageBarActions>
          )}
        </MessageBar>
      )}
      {credits.has && !credits.in_use && !onAnotherPc(error) && (
        <div className={s.row}>
          <Button appearance="primary" disabled={busy !== null} onClick={() => void use().then((ok) => ok && onUsed?.())}>
            {busy === 'use' ? 'Setting up…' : 'Use them here'}
          </Button>
          <Caption1 className={s.dim}>What you write goes to the model through OpenRouter, after the Privacy Mirror if it is on.</Caption1>
        </div>
      )}
      {paused && (
        <Body1 role="status">
          They’re taking a break.{' '}
          {forNow ? <>Replies on them start again: {whenFree(credits.paused_until!, now)}.</> : 'The Primnox team will turn them back on.'}
        </Body1>
      )}
      {waiting && (
        <div className={s.row} role="status">
          <PnxCheckCircleFilled />
          <Body1>You asked on {day(credits.request!.at)}. The answer shows up here.</Body1>
        </div>
      )}
      {no && <Body1>The answer was no this time.{!credits.can_ask && ' You can ask again a week after it.'}</Body1>}
      {credits.can_ask && (
        <div className={s.ask}>
          <Field label="What would you use them for? (optional)" className={s.note}>
            <Textarea value={note} maxLength={500} resize="vertical" onChange={(_, d) => setNote(d.value)} />
          </Field>
          <Button appearance={credits.has ? 'secondary' : 'primary'} disabled={busy !== null} onClick={() => void ask(note.trim()).then((sent) => sent && setNote(''))}>
            {busy === 'ask' ? 'Sending…' : credits.has ? 'Ask for more' : 'Ask for AI credits'}
          </Button>
          <Caption1 className={s.dim}>The Primnox team reads this and sees your email address.</Caption1>
        </div>
      )}
      {IS_WEB && credits.has && (
        <div className={s.condition}>
          <Text weight="semibold">Who can read your chats</Text>
          <Caption1 className={s.dim}>{BETA_CONDITION}</Caption1>
        </div>
      )}
    </Section>
  );
}
