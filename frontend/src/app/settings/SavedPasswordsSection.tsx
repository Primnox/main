import { useCallback, useEffect, useState } from 'react';
import { Button, Caption1, Card, Field, Input, MessageBar, MessageBarBody, Text, makeStyles, tokens } from '@fluentui/react-components';
import { ArrowDownloadRegular, DeleteRegular } from '@fluentui/react-icons';
import { api, type LockedItem, type LockedProtection } from '../../lib/crs';
import { SecretCard } from '../SecretCard';
import { Section, StatusDot, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  row: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  grow: { flex: 1, minWidth: 0 },
  actions: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  recover: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, maxWidth: '560px' },
});

const PROTECTION: Record<LockedProtection, { tone: 'ok' | 'warn' | 'idle'; text: string }> = {
  phrase: { tone: 'ok', text: 'Protected by your 12-word recovery phrase: the same words open them on any PC.' },
  device: {
    tone: 'warn',
    text: 'Encrypted with a key kept on this PC only. If this PC is lost or reset, they are gone. Set up the recovery phrase above so the 12 words can bring them back.',
  },
  file: {
    tone: 'warn',
    text: "Encrypted with a key in a file only your user account can read, because this system's keychain could not be used. If the file is lost, so are they. Set up the recovery phrase above.",
  },
  none: { tone: 'idle', text: 'Nothing saved yet. Ask Primnox to remember a password and it is kept here, encrypted.' },
};

/* Saved passwords: what the user asked Primnox to remember that must stay
 * secret (memory/locked.py). The model never sees these values; this page and
 * the chat's reveal card are the only places they appear. */
export function SavedPasswordsSection() {
  const s = useSettingsStyles();
  const styles = useStyles();
  const [items, setItems] = useState<LockedItem[] | null>(null);
  const [protection, setProtection] = useState<LockedProtection>('none');
  const [error, setError] = useState<string | null>(null);
  const [lockedOut, setLockedOut] = useState(false);
  const [phrase, setPhrase] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const d = await api.lockedItems();
      setItems(d?.items ?? []);
      setProtection(d?.protection ?? 'none');
      setLockedOut(d?.can_open === false);
    } catch (e) {
      setItems([]);
      setError(e instanceof Error ? e.message : 'Could not load saved passwords.');
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const exportAll = async () => {
    setError(null);
    try {
      const d = await api.exportLocked();
      const rows = ['label,value', ...(d?.items ?? []).map((i) => [i.label, i.value].map((v) => `"${v.replace(/"/g, '""')}"`).join(','))];
      const url = URL.createObjectURL(new Blob([rows.join('\n')], { type: 'text/csv' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = 'primnox-saved-passwords.csv';
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      const message = e instanceof Error ? e.message : 'Could not export them.';
      if (/locked/i.test(message)) setLockedOut(true);
      setError(message);
    }
  };

  const recover = async () => {
    setBusy(true);
    setError(null);
    try {
      const d = await api.recoverLocked(phrase);
      setLockedOut(false);
      setPhrase('');
      setProtection(d?.protection ?? 'phrase');
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That phrase did not open them.');
    } finally {
      setBusy(false);
    }
  };

  const p = PROTECTION[protection];
  return (
    <Section
      title="Saved passwords"
      lead="Passwords, PINs and codes you asked Primnox to remember. They are encrypted, kept apart from memory, and never shown to any model: memory only knows that one is saved."
      actions={
        items && items.length > 0 ? (
          <Button icon={<ArrowDownloadRegular />} onClick={exportAll}>
            Export
          </Button>
        ) : undefined
      }
    >
      <div className={styles.row}>
        <StatusDot tone={p.tone} />
        <Caption1 className={s.sub}>{p.text}</Caption1>
      </div>
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {lockedOut && (
        <div className={styles.recover}>
          <Field label="Your 12-word recovery phrase" hint="The same words you wrote down when you set up encryption.">
            <Input value={phrase} onChange={(_, d) => setPhrase(d.value)} type="password" />
          </Field>
          <div>
            <Button appearance="primary" disabled={busy || phrase.trim().split(/\s+/).length !== 12} onClick={recover}>
              {busy ? 'Opening…' : 'Open saved passwords'}
            </Button>
          </div>
        </div>
      )}
      {items?.map((i) => (
        <Card key={i.id} orientation="horizontal" className={s.cardRow}>
          <div className={styles.grow}>
            <SecretCard id={i.id} label={i.label} />
          </div>
          <Button
            size="small"
            appearance="subtle"
            icon={<DeleteRegular />}
            aria-label={`Delete ${i.label}`}
            onClick={async () => {
              await api.deleteLocked(i.id).catch(() => undefined);
              await load();
            }}
          />
        </Card>
      ))}
      {items && items.length > 0 && (
        <Text size={200} className={s.sub}>
          Primnox can't recover these for you without the recovery phrase. Export them to a password manager if they
          matter.
        </Text>
      )}
    </Section>
  );
}
