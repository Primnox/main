/* The beta condition, shown once to people on beta credit (web only).
 *
 * Primnox pays for their replies during the beta; in return the Primnox team
 * can read their chats to find and fix problems. Until someone has seen this,
 * no admin can open their chats (web/server/src/admin.ts checks beta_notice).
 * Anyone who'd rather nobody could read them turns on their own passphrase:
 * then the chats can't be opened by anyone else at all. */
import { useEffect, useState } from 'react';
import { Body1, Button, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle } from '@fluentui/react-components';
import { Dialog } from '../app/Dialog';
import { API } from '../lib/crs';

export const BETA_CONDITION =
  'While the beta runs, the Primnox team can read your chats to find and fix problems. We also note how each reply went (which model, how long it took, how many tokens), never what you wrote. If you\u2019d rather no one else could read your chats, turn on your own passphrase in Settings, then Privacy & Security: then no one but you can open them.';

export function BetaNotice({ onPrivacy }: { onPrivacy?: () => void }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let live = true;
    fetch(`${API}/web/beta/notice`)
      .then((r) => (r.ok ? r.json() : { show: false }))
      .then((j: { show?: boolean }) => live && setOpen(!!j.show))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);
  const seen = () => {
    setOpen(false);
    void fetch(`${API}/web/beta/notice`, { method: 'POST' }).catch(() => undefined);
  };
  return (
    <Dialog open={open} modalType="alert">
      <DialogSurface aria-describedby="pnx-beta-condition">
        <DialogBody>
          <DialogTitle>About your beta credit</DialogTitle>
          <DialogContent>
            <Body1 id="pnx-beta-condition" as="p" block>
              Primnox pays for your replies during the beta, up to $1 a month. {BETA_CONDITION}
            </Body1>
          </DialogContent>
          <DialogActions>
            {onPrivacy && (
              <Button
                appearance="secondary"
                onClick={() => {
                  seen();
                  onPrivacy();
                }}
              >
                Privacy settings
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
