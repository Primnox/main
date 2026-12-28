import { useEffect, useRef, useState, type ReactNode } from 'react';
import { MessageBar, MessageBarBody, MessageBarTitle, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { FluentTitleBar, SplashLoader } from '@primnox/ui';
import { ApiError, api, friendlyError, type Account } from '../../lib/crs';
import { BackupSetup } from './BackupSetup';
import { ACCOUNT_POLL_MS, AccountContext, needsPolling } from './context';
import { SignInScreen } from './SignInScreen';
import { UpdateButton } from '../updates/UpdateButton';
import { IS_REMOTE } from '../../lib/platform';
import { RemoteBar, useUsedPc } from '../../web/remote/RemoteBar';

const useStyles = makeStyles({
  frame: {
    display: 'flex',
    flexDirection: 'column',
    height: ['100vh', '100dvh'],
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
/* After this long with no answer, stop implying it is about to start. The
   retries continue underneath, so it recovers on its own if the backend
   eventually comes up. */
const BOOT_PATIENCE_MS = 15_000;
/* Dev builds only: `?guest=1` opens the app without signing in, for local runs
   on a machine with no account set up. Production builds drop this branch. */
const GUEST = import.meta.env.DEV && new URLSearchParams(window.location.search).has('guest');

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
  const [bootError, setBootError] = useState<string | null>(null);
  const everSignedOut = useRef(false);
  const pc = useUsedPc()?.status.state ?? null;
  const pcThere = pc === 'online';
  /* Bumped whenever a person's own action sets the account. A poll that was
     already in flight then lands with a stale answer, and must be ignored —
     otherwise Cancel is undone a second later. */
  const epoch = useRef(0);
  const adopt = (next: Account) => {
    epoch.current += 1;
    setAccount(next);
  };

  const known = useRef(false);
  known.current = account !== null;
  useEffect(() => {
    if (known.current) return;   // the PC came back to a page that is already open
    let cancelled = false;
    let timer: number | undefined;
    let delay = BOOT_RETRY_START_MS;
    const startedAt = Date.now();
    const ask = () => {
      api
        .account()
        .then((a) => {
          if (cancelled) return;
          setBootError(null);
          adopt(a);
        })
        .catch((e) => {
          if (cancelled) return;
          // A tab using a PC that can't be reached yet: the page's own 503 (web/remote/backend.ts), not an
          // answer. Taken for one, a tab opened while the PC was off said "couldn't start" for good, with no
          // way back to Primnox Web. The bar says what is wrong, and this goes on asking.
          if (IS_REMOTE && e instanceof ApiError && e.status === 503) {
            timer = window.setTimeout(ask, delay);
            delay = Math.min(delay * 2, BOOT_RETRY_MAX_MS);
            return;
          }
          // An answer, but an unhappy one: the backend is up and has something
          // to say. Retrying silently would hide it behind a spinner for ever.
          if (e instanceof ApiError) {
            setBootError(friendlyError(e));
            return;
          }
          if (Date.now() - startedAt > BOOT_PATIENCE_MS) setBootError(friendlyError(e));
          timer = window.setTimeout(ask, delay);
          delay = Math.min(delay * 2, BOOT_RETRY_MAX_MS);
        });
    };
    ask();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [pcThere]);   // and at once when the PC is there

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
      const seen = epoch.current;
      api.account().then((next) => {
        if (seen === epoch.current) setAccount(next);   // still the same state we polled for
      }).catch(() => {
        /* a missed poll is retried on the next tick */
      });
    }, ACCOUNT_POLL_MS);
    return () => window.clearInterval(id);
  }, [account]);

  if (!account) {
    return (
      <div className={styles.frame}>
        <FluentTitleBar trailing={<UpdateButton />} />
        {IS_REMOTE && <RemoteBar />}
        <div className={styles.stage}>
          {bootError ? (
            <div className={styles.card}>
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>
                  <MessageBarTitle>Primnox couldn't start</MessageBarTitle>
                  {bootError}
                </MessageBarBody>
              </MessageBar>
            </div>
          ) : pc === 'sent-off' ? null : (
            <SplashLoader label={IS_REMOTE ? 'Waiting for your PC…' : 'Starting Primnox…'} />
          )}
        </div>
      </div>
    );
  }

  const gated = !GUEST && (account.state !== 'signed_in' || offerBackup);
  return (
    <AccountContext.Provider value={{ account, setAccount: adopt }}>
      {gated ? (
        <div className={styles.frame}>
          <FluentTitleBar trailing={<UpdateButton />} />
          <main className={mergeClasses('pnx-aurora', styles.stage)}>
            {account.state !== 'signed_in' ? (
              <SignInScreen />
            ) : (
              <div className={styles.card}>
                <BackupSetup variant="first-run" onClose={() => setOfferBackup(false)} />
              </div>
            )}
          </main>
        </div>
      ) : (
        children
      )}
    </AccountContext.Provider>
  );
}
