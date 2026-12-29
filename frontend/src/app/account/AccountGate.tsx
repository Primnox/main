import { useEffect, useRef, useState, type ReactNode } from 'react';
import { MessageBar, MessageBarBody, MessageBarTitle, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { FluentTitleBar, SplashLoader } from '@primnox/ui';
import { ApiError, api, friendlyError, type Account } from '../../lib/crs';
import { IS_REMOTE } from '../../lib/platform';
import { BackupSetup } from './BackupSetup';
import { ChooseModel } from './ChooseModel';
import { ACCOUNT_POLL_MS, AccountContext, needsPolling } from './context';
import { SignInScreen, useSignInStyles } from './SignInScreen';
import { COLOURS } from '../desk/colours';
import { doneHere, isNewHere, showSetup, useSetupAsked } from '../setup/state';
import { Setup } from '../setup/Setup';
import { Tile, useWelcomeStage } from './Welcome';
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
  /* Around the app: no box, so its own height goes on counting from the window. */
  app: { display: 'contents' },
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

const later = () => {
  try {
    localStorage.setItem(LATER, '1');
  } catch {
    /* asked again at the next start */
  }
};
/** Not known by then, somebody waits for a question about them: into the app. */
const NEW_WITHIN_MS = 4000;
const COPY = { said: 'Keep a copy only you can open', made: 'Twelve words are its key, and nobody else has them', picture: 'home', colour: COLOURS[0] } as const;

/* Who is using Primnox, decided before anything else mounts.
 *
 * Three rules. "The backend isn't up yet" is not "signed out" — that shows a
 * neutral spinner, never the sign-in screen, or every cold start would flash
 * it at people who signed in months ago. The answer comes from a local file
 * (GET /account never reaches GitHub), so offline is instant. And the backup
 * offer appears only straight after a sign-in in this window, never on an
 * ordinary launch.
 *
 * Somebody with nothing in Primnox yet gets the first screens (setup/Setup.tsx) instead of the two questions that
 * others are asked here, about a model and a backup: both are among them. */
export function AccountGate({ children }: { children: ReactNode }) {
  const styles = useStyles();
  const [account, setAccount] = useState<Account | null>(null);
  const [offerBackup, setOfferBackup] = useState(false);
  const [askModel, setAskModel] = useState(false);
  /* 'ask' for the moment it takes to know whether they are new. A PC used from a browser was set up at the PC. */
  const [setup, setSetup] = useState<'ask' | 'up' | 'leaving' | 'no'>(() => (GUEST || IS_REMOTE || doneHere() ? 'no' : 'ask'));
  const again = useSetupAsked();
  const [bootError, setBootError] = useState<string | null>(null);
  const everSignedOut = useRef(false);
  /* Its form stays while it is found out whether they are new: the start screen would only flash by. */
  const [fromForm, setFromForm] = useState(false);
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
      setFromForm(true);
      if (account.backup.state === 'off') setOfferBackup(true);
    }
  }, [account]);

  /* Nothing can answer: the engine is on its stand-in. Asked after a sign-in and at every start, until there is a
     model or they said "Later". From a browser using this PC it is the PC's to choose. */
  const signedIn = account?.state === 'signed_in';
  useEffect(() => {
    if (!signedIn || setup !== 'ask') return;
    let live = true;
    // Whatever goes wrong here, the app opens: these screens are a help, not a gate.
    const t = window.setTimeout(() => live && setSetup('no'), NEW_WITHIN_MS);
    isNewHere().catch(() => false).then((yes) => live && setSetup(yes ? 'up' : 'no'));
    return () => {
      live = false;
      window.clearTimeout(t);
    };
  }, [signedIn, setup]);
  useEffect(() => {
    if (!signedIn || setup !== 'no' || GUEST || IS_REMOTE || saidLater()) return;
    let live = true;
    api.health().then((h: { model?: { base_url?: string } }) => live && setAskModel(h.model?.base_url === 'local://echo'), () => undefined);
    return () => {
      live = false;
    };
  }, [signedIn, setup]);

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

  const asking = signedIn && setup === 'ask';
  const settingUp = signedIn && (setup === 'up' || setup === 'leaving');
  const gated = !GUEST && !settingUp && (!signedIn || asking || offerBackup || askModel);
  const setupOver = () => {
    if (settingUp) {
      setOfferBackup(false);       // among its screens, and answered there
      setSetup('no');
      // Home came up under it, where nothing could take the keyboard.
      requestAnimationFrame(() => {
        if (!document.querySelector('[role="dialog"], [role="alertdialog"]')) document.querySelector<HTMLElement>('[data-pnx-app] .pnx-composer textarea')?.focus();
      });
    }
    showSetup(false);
  };
  return (
    <AccountContext.Provider value={{ account, setAccount: adopt }}>
      {opening && <SplashLoader leaving />}
      {gated ? (
        <div className={styles.frame}>
          <FluentTitleBar trailing={<UpdateButton />} />
          <main className={mergeClasses('pnx-aurora', styles.stage)}>
            {!signedIn || (asking && (everSignedOut.current || fromForm)) ? (
              <SignInScreen />
            ) : asking ? (
              <SplashLoader label="Starting Primnox…" />
            ) : askModel ? (
              <ChooseModel
                onDone={() => {
                  later();
                  setAskModel(false);
                }}
              />
            ) : (
              <BackupOffer onClose={() => setOfferBackup(false)} />
            )}
          </main>
        </div>
      ) : (
        (!settingUp || setup === 'leaving') && (
          <div className={styles.app} data-pnx-app="" {...(settingUp || again ? { inert: '' } : {})}>
            {children}
          </div>
        )
      )}
      {(settingUp || (again && signedIn && !gated)) && (
        <Setup
          first={settingUp}
          onLeave={() => {
            if (!settingUp) return;
            later();
            setSetup('leaving');
          }}
          onDone={setupOver}
        />
      )}
    </AccountContext.Provider>
  );
}

/** Signed in again, with chats here and no copy of them: the same two halves as the sign-in they come from. */
function BackupOffer({ onClose }: { onClose: () => void }) {
  const s = useSignInStyles();
  return (
    <div className={s.panel}>
      <section className={useWelcomeStage()} aria-hidden="true">
        <Tile ask={COPY} />
      </section>
      <div className={s.side}>
        <BackupSetup variant="first-run" onClose={onClose} />
      </div>
    </div>
  );
}
