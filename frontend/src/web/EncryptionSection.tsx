/* Settings › Privacy & Security on the web: your own passphrase, optional.
 * Answered by WebBackend's /web/encryption (engine/session.ts setPassphrase). */
import { useEffect, useState, type FormEvent } from 'react';
import { Body1, Button, Field, Input, MessageBar, MessageBarBody, makeStyles, tokens } from '@fluentui/react-components';
import { PnxLock20 } from '@primnox/ui';
import { API, friendlyError } from '../lib/crs';
import { RecoveryWords } from '../app/account/RecoveryWords';
import { Section } from '../app/settings/shared';

const useStyles = makeStyles({
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, maxWidth: '420px' },
});

async function call<T>(method: string, body?: unknown): Promise<T> {
  const r = await fetch(`${API}/web/encryption`, {
    method,
    ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
  });
  const j = await r.json();
  if (!r.ok) throw new Error(typeof j?.detail === 'string' ? j.detail : (j?.detail?.message ?? 'That didn’t work. Try again.'));
  return j as T;
}

export function EncryptionSection() {
  const styles = useStyles();
  const [mode, setMode] = useState<'standard' | 'passphrase' | null>(null);
  const [open, setOpen] = useState(false);
  const [pass, setPass] = useState('');
  const [again, setAgain] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [words, setWords] = useState<string | null>(null);

  useEffect(() => {
    call<{ mode: 'standard' | 'passphrase' }>('GET')
      .then((r) => setMode(r.mode))
      .catch(() => setMode(null));
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (pass.length < 8) return setError('Use at least 8 characters.');
    if (pass !== again) return setError('The two passphrases don’t match.');
    setBusy(true);
    setError(null);
    try {
      const r = await call<{ words: string }>('POST', { passphrase: pass });
      setWords(r.words);
      setMode('passphrase');
      setOpen(false);
      setPass('');
      setAgain('');
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  };

  if (mode === null) return null;
  return (
    <Section
      title="Your own passphrase"
      lead={
        mode === 'passphrase'
          ? 'On. Your chats and keys open only with your passphrase or your recovery words. Primnox can’t reset either.'
          : 'Off. Your chats are encrypted in this browser and stored encrypted, but Primnox could open them, as with most chat apps. Turn this on so only you can.'
      }
      control={
        mode === 'standard' && !open && !words ? (
          <Button appearance="primary" onClick={() => setOpen(true)}>
            Turn on
          </Button>
        ) : (
          <PnxLock20 aria-hidden="true" />
        )
      }
    >
      {words ? (
        <RecoveryWords words={words} requireConfirm onDone={() => setWords(null)} />
      ) : mode === 'standard' && !open ? null : mode === 'standard' ? (
        <form className={styles.form} onSubmit={submit}>
          <Body1>
            You&apos;ll type it each time you sign in on a new browser. If you forget it, your 24 recovery words are
            the only way back in.
          </Body1>
          <Field label="Passphrase" required>
            <Input type="password" value={pass} autoComplete="new-password" onChange={(_, d) => setPass(d.value)} disabled={busy} />
          </Field>
          <Field label="Type it again" required>
            <Input type="password" value={again} autoComplete="new-password" onChange={(_, d) => setAgain(d.value)} disabled={busy} />
          </Field>
          {error && (
            <MessageBar intent="error">
              <MessageBarBody>{error}</MessageBarBody>
            </MessageBar>
          )}
          <div>
            <Button appearance="primary" type="submit" disabled={busy || !pass || !again}>
              {busy ? 'Encrypting…' : 'Turn on'}
            </Button>{' '}
            <Button appearance="subtle" onClick={() => setOpen(false)} disabled={busy}>
              Cancel
            </Button>
          </div>
        </form>
      ) : null}
    </Section>
  );
}
