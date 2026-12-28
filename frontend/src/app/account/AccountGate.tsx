import { useEffect, useRef, useState, type ReactNode } from 'react';
import { MessageBar, MessageBarBody, MessageBarTitle, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { FluentTitleBar, SplashLoader } from '@primnox/ui';
import { ApiError, api, friendlyError, type Account } from '../../lib/crs';
import { IS_REMOTE } from '../../lib/platform';
import { BackupSetup } from './BackupSetup';
import { ChooseModel } from './ChooseModel';
import { ACCOUNT_POLL_MS, AccountContext, needsPolling } from './context';
import { SignInScreen } from './SignInScreen';
import { UpdateButton } from '../updates/UpdateButton';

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
/* As long as the start screen's way out (fluid-loaders.css, pnx-splash-open). */
const OPENING_MS = 720;
/* Dev builds only: `?guest=1` opens the app without signing in, for local runs
   on a machine with no account set up. Production builds drop this branch. */
const GUEST = import.meta.env.DEV && new URLSearchParams(window.location.search).has('guest');

/* "Later" on the first screen's question about a model holds for this account of Windows. */
const LATER = 'primnox.modelLater';
const saidLater = () => {
  try {
    return localStorage.getItem(LATER) === '1';
  } catch {
    return false;
  }
};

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
  const [askModel, setAskModel] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);
  const everSignedOut = useRef(false);
  /* The start screen opens into the app when the engine answers. The app is there underneath from the first moment:
     nobody waits for the drawing. */
  const [opening, setOpening] = useState(false);
  const answered = account !== null;
  useEffect(() => {
    if (!answered) return;
    setOpening(true);
    const t = window.setTimeout(() => setOpening(false), OPENING_MS);
    return () => window.clearTimeout(t);
  }, [answered]);
  /* Bumped whenever a person's own action sets the account. A poll that was
     already in flight then lands with a stale answer, and must be ignored —
     otherwise Cancel is undone a second later. */
  const epoch = useRef(0);
  const adopt = (next: Account) => {
    epoch.current += 1;
    setAccount(next);
  };

  useEffect(() => {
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
  }, []);

  useEffect(() => {
    if (!account) return;
    if (account.state !== 'signed_in') everSignedOut.current = true;
    else if (everSignedOut.current) {
      everSignedOut.current = false;
      if (account.backup.state === 'off') setOfferBackup(true);
    }
  }, [account]);

  /* Nothing can answer: the engine is on its stand-in. Asked after a sign-in and at every start, until there is a
     model or they said "Later". From a browser using this PC it is the PC's to choose. */
  const signedIn = account?.state === 'signed_in';
  useEffect(() => {
    if (!signedIn || GUEST || IS_REMOTE || saidLater()) return;
    let live = true;
    api.health().then((h: { model?: { base_url?: string } }) => live && setAskModel(h.model?.base_url === 'local://echo'), () => undefined);
    return () => {
      live = false;
    };
  }, [signedIn]);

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
          ) : (
            <SplashLoader label="Starting Primnox…" />
          )}
        </div>
      </div>
    );
  }

  const gated = !GUEST && (account.state !== 'signed_in' || offerBackup || askModel);
  return (
    <AccountContext.Provider value={{ account, setAccount: adopt }}>
      {opening && <SplashLoader leaving />}
      {gated ? (
        <div className={styles.frame}>
          <FluentTitleBar trailing={<UpdateButton />} />
          <main className={mergeClasses('pnx-aurora', styles.stage)}>
            {account.state !== 'signed_in' ? (
              <SignInScreen />
            ) : askModel ? (
              <ChooseModel
                onDone={() => {
                  try {
                    localStorage.setItem(LATER, '1');
                  } catch {
                    /* asked again at the next start */
                  }
                  setAskModel(false);
                }}
              />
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
