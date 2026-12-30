/* Settings › Account › Delete account, and the dialog it shares with the screen that asks for a passphrase (Gate.tsx). */
import { useState, type FormEvent } from 'react';
import { Button, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Field, Input, Link, MessageBar, MessageBarBody, tokens } from '@fluentui/react-components';
import { PnxOpen } from '@primnox/ui';
import { API, errorText } from '../lib/crs';
import { IS_WEB } from '../lib/platform';
import { Dialog } from '../app/Dialog';
import { Section } from '../app/settings/shared';

export function DeleteAccountDialog({ open, onClose, email, erase }: { open: boolean; onClose: () => void; email: string; erase: (typed: string) => Promise<void> }) {
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const right = !!email && typed.trim().toLowerCase() === email.toLowerCase();

  const close = () => {
    if (busy) return;
    setTyped('');
    setError(null);
    onClose();
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!right || busy) return;
    setBusy(true);
    setError(null);
    try {
      await erase(typed.trim());
      // The page starts again, at the sign-in. Until then this stays as it is.
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && close()}>
      <DialogSurface>
        <form onSubmit={(e) => void submit(e)}>
          <DialogBody>
            <DialogTitle>Delete your Primnox account?</DialogTitle>
            <DialogContent>
              Your chats, files, saved keys and AI credits on Primnox’s server are deleted, and every device is signed out. This can’t be undone, by you
              or by Primnox. What the desktop app keeps on your PC stays there, and so does a copy an older version put in your own GitHub.
              <Field label={`Type ${email} to delete it`} style={{ marginTop: tokens.spacingVerticalL }}>
                <Input value={typed} onChange={(_, d) => setTyped(d.value)} type="email" autoComplete="off" spellCheck={false} disabled={busy} />
              </Field>
              {error && (
                <MessageBar intent="error" layout="multiline" style={{ marginTop: tokens.spacingVerticalM }}>
                  <MessageBarBody>{error}</MessageBarBody>
                </MessageBar>
              )}
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" disabled={busy} onClick={close}>
                Cancel
              </Button>
              <Button type="submit" appearance="primary" disabled={!right || busy}>
                {busy ? 'Deleting…' : 'Delete my account'}
              </Button>
            </DialogActions>
          </DialogBody>
        </form>
      </DialogSurface>
    </Dialog>
  );
}

async function eraseHere(email: string): Promise<void> {
  const r = await fetch(`${API}/web/account/delete`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ email }) });
  if (r.ok) return;
  const j = (await r.json().catch(() => ({}))) as { detail?: unknown };
  throw new Error(typeof j.detail === 'string' ? j.detail : 'That didn’t work. Try again.');
}

const WEB_APP = 'https://tester.primnox.tech';

export function DeleteAccountSection({ email }: { email: string }) {
  const [asking, setAsking] = useState(false);
  // The desktop app has no way to it of its own: it is one account, and the web has the files to delete with it.
  if (!IS_WEB)
    return (
      <Section
        title="Delete account"
        lead={
          <>
            Sign in at{' '}
            <Link inline href={WEB_APP} target="_blank" rel="noopener noreferrer">
              tester.primnox.tech <PnxOpen fontSize={12} />
            </Link>{' '}
            and choose Settings, then Account. What this computer keeps isn’t deleted with it.
          </>
        }
      />
    );
  return (
    <>
      <Section
        title="Delete account"
        lead="Your account and everything Primnox’s server keeps of it: chats, files, saved keys and sign-ins. It can’t be undone."
        control={<Button onClick={() => setAsking(true)}>Delete account</Button>}
      />
      <DeleteAccountDialog open={asking} onClose={() => setAsking(false)} email={email} erase={eraseHere} />
    </>
  );
}
