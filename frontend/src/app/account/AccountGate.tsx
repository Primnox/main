import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Spinner, makeStyles, tokens } from '@fluentui/react-components';
import { FluentTitleBar } from '@primnox/ui';
import { api, type Account } from '../../lib/crs';
import { BackupSetup } from './BackupSetup';
import { ACCOUNT_POLL_MS, AccountContext, needsPolling } from './context';
import { SignInScreen } from './SignInScreen';

const useStyles = makeStyles({
  frame: {
    display: 'flex',
    flexDirection: 'column',
    height: '100vh',
    width: '100%',
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
    overflow: 'hidden',
  },
  stage: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    display: 'flex',
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXL}`,
  },
  card: {
    /* Auto margins, not align-items: center. Centred flex content taller than
       its container overflows upward too, where it can't be scrolled to — on a
       short window the top of the card (and the logo) would be unreachable. */
    margin: 'auto',
    width: 'min(560px, 100%)',
    padding: tokens.spacingHorizontalXXXL,
    borderRadius: tokens.borderRadiusXLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow16,
  },
});

/* How long to wait between asks while the backend is still starting. Tauri
   shows the window before the sidecar is listening, so the first few asks
   fail by design; backing off keeps a slow machine from being hammered. */
const BOOT_RETRY_START_MS = 250;
const BOOT_RETRY_MAX_MS = 4000;

/* Who is using Primnox, decided before anything else mounts.
 *
 * Three rules. "The backend isn't up yet" is not "signed out" — that shows a
 * neutral spinner, never the sign-in screen, or every cold start would flash
 * it at people who signed in months ago. The answer comes from a local file
 * (GET /account never reaches GitHub), so offline is instant. And the backup
 * offer appears only straight after a sign-in in this window, never on an
 * ordinary launch. */
export function AccountGate({ children }: { children: ReactNode }) {
  const styles = useStyles();
  const [account, setAccount] = useState<Account | null>(null);
  const [offerBackup, setOfferBackup] = useState(false);
  const everSignedOut = useRef(false);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    let delay = BOOT_RETRY_START_MS;
    const ask = () => {
      api
        .account()
        .then((a) => {
          if (!cancelled) setAccount(a);
        })
        .catch(() => {
          if (cancelled) return;
          timer = window.setTimeout(ask, delay);
          delay = Math.min(delay * 2, BOOT_RETRY_MAX_MS);
        });
    };
    ask();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    if (!account) return;
    if (account.state !== 'signed_in') everSignedOut.current = true;
    else if (everSignedOut.current) {
      everSignedOut.current = false;
      if (account.backup.state === 'off') setOfferBackup(true);
    }
  }, [account]);

  useEffect(() => {
    if (!account || !needsPolling(account)) return;
    const id = window.setInterval(() => {
      api.account().then(setAccount).catch(() => {
        /* a missed poll is retried on the next tick */
      });
    }, ACCOUNT_POLL_MS);
    return () => window.clearInterval(id);
  }, [account]);

  if (!account) {
    return (
      <div className={styles.frame}>
        <FluentTitleBar />
        <div className={styles.stage}>
          <Spinner size="medium" label="Starting Primnox…" />
        </div>
      </div>
    );
  }

  const gated = account.state !== 'signed_in' || offerBackup;
  return (
    <AccountContext.Provider value={{ account, setAccount }}>
      {gated ? (
        <div className={styles.frame}>
          <FluentTitleBar />
          <main className={styles.stage}>
            <div className={styles.card}>
              {account.state !== 'signed_in' ? (
                <SignInScreen />
              ) : (
                <BackupSetup variant="first-run" onClose={() => setOfferBackup(false)} />
              )}
            </div>
          </main>
        </div>
      ) : (
        children
      )}
    </AccountContext.Provider>
  );
}
