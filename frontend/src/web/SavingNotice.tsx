/* Says when chats aren't reaching the account (engine.ts onSaving). Saving is
 * behind the scenes, so a server that had been down for an hour looked exactly
 * like one that was fine, until you opened another device. */
import { useEffect, useState } from 'react';
import { Caption1, makeStyles, tokens } from '@fluentui/react-components';

const useStyles = makeStyles({
  note: {
    position: 'fixed',
    top: tokens.spacingVerticalM,
    left: '50%',
    transform: 'translateX(-50%)',
    zIndex: 60,
    maxWidth: 'calc(100vw - 32px)',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}`,
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
    boxShadow: tokens.shadow16,
    pointerEvents: 'none',
  },
});

export function SavingNotice() {
  const styles = useStyles();
  const [saving, setSaving] = useState<'ok' | 'waiting' | 'full'>('ok');
  useEffect(() => {
    const on = (e: Event) => setSaving((e as CustomEvent<'ok' | 'waiting' | 'full'>).detail);
    window.addEventListener('primnox:saving', on);
    return () => window.removeEventListener('primnox:saving', on);
  }, []);
  // The region is always there: one that arrives with its words isn't read out.
  return (
    <div role="status">
      {saving !== 'ok' && (
        <div className={styles.note}>
          <Caption1>
            {saving === 'full'
              ? 'Your account’s storage is full, so new messages are kept only in this browser. Delete chats you don’t need to make room.'
              : 'Not saved to your account yet. Your chats are safe in this browser, and Primnox keeps trying.'}
          </Caption1>
        </div>
      )}
    </div>
  );
}
