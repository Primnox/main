/* What comes with AI credits, said once to people whose replies are on them.
 *
 * On a PC: how each of those replies went is noted for the Primnox team, never the words, and it can be switched off. The
 * app sends nothing of it before this was seen (backend/primnox2/account/reply_stats.py). Its chats are never asked for.
 *
 * On the web, the beta condition:
 * Primnox pays for their replies during the beta; in return the Primnox team
 * can read their chats to find and fix problems. Until someone has seen this,
 * no admin can open their chats (web/server/src/admin.ts checks beta_notice).
 * Anyone who'd rather nobody could read them turns on their own passphrase:
 * then the chats can't be opened by anyone else at all. */
import { useEffect, useState } from 'react';
import { Body1, Button, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle } from '@fluentui/react-components';
import { Dialog } from '../app/Dialog';
import { API } from '../lib/crs';
import { IS_WEB } from '../lib/platform';
import { CREDITS_USED } from '../app/account/credits';
import { useSetupUp } from '../app/setup/state';

export const BETA_CONDITION =
  'While the beta runs, the Primnox team can read your chats to find and fix problems. We also note how each reply went (which model, how long it took, how many tokens), never what you wrote. If you\u2019d rather no one else could read your chats, turn on your own passphrase in Settings, then Privacy & Security: then no one but you can open them.';

export const PC_CONDITION =
  'So that problems get found, the Primnox team sees how each of those replies went: which model, how long it took, how many tokens, and whether it failed. Never what you wrote, and never the answer. You can switch this off in Settings, then Account, under Beta.';

/** `onSettings`: to where it is chosen, Privacy & Security on the web and Account on a PC. */
export function BetaNotice({ onSettings }: { onSettings?: () => void }) {
  const [open, setOpen] = useState(false);
  // After the first screens, not over the last of them.
  const settingUp = useSetupUp();
  useEffect(() => {
    let live = true;
    const ask = () =>
      void fetch(`${API}/web/beta/notice`)
        .then((r) => (r.ok ? r.json() : { show: false }))
        .then((j: { show?: boolean }) => live && setOpen(!!j.show))
        .catch(() => undefined);
    ask();
    window.addEventListener(CREDITS_USED, ask); // on a PC they are taken into use while the app runs
    return () => {
      live = false;
      window.removeEventListener(CREDITS_USED, ask);
    };
  }, []);
  const seen = () => {
    setOpen(false);
    void fetch(`${API}/web/beta/notice`, { method: 'POST' }).catch(() => undefined);
  };
  return (
    <Dialog open={open && !settingUp} modalType="alert">
      <DialogSurface aria-describedby="pnx-beta-condition">
        <DialogBody>
          <DialogTitle>About your AI credits</DialogTitle>
          <DialogContent>
            <Body1 id="pnx-beta-condition" as="p" block>
              Primnox pays for your replies during the beta. {IS_WEB ? BETA_CONDITION : PC_CONDITION}
            </Body1>
          </DialogContent>
          <DialogActions>
            {onSettings && (
              <Button
                appearance="secondary"
                onClick={() => {
                  seen();
                  onSettings();
                }}
              >
                {IS_WEB ? 'Privacy settings' : 'Account settings'}
              </Button>
            )}
            <Button appearance="primary" onClick={seen}>
              Got it
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
