import { useEffect, useState } from 'react';
import { Button, Caption1, Text, makeStyles, tokens } from '@fluentui/react-components';
import { CheckmarkRegular, CopyRegular, EyeOffRegular, EyeRegular, LockClosedRegular } from '@fluentui/react-icons';
import { api } from '../lib/crs';

const HIDE_AFTER_MS = 30_000;

const useStyles = makeStyles({
  card: {
    display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, flexWrap: 'wrap',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`, margin: `${tokens.spacingVerticalS} 0`,
    borderRadius: tokens.borderRadiusLarge, backgroundColor: tokens.colorNeutralBackground2,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`, maxWidth: '560px',
  },
  main: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS, flex: 1, minWidth: 0 },
  value: { fontFamily: tokens.fontFamilyMonospace, letterSpacing: '0.04em', overflowWrap: 'anywhere' },
  hidden: { fontFamily: tokens.fontFamilyMonospace, color: tokens.colorNeutralForeground3 },
  sub: { color: tokens.colorNeutralForeground3 },
  error: { color: tokens.colorPaletteRedForeground1 },
});

/* A saved password, shown to the person and nobody else. The model asked for
 * the card; it never had the value, and the value is only fetched when Show is
 * pressed. It hides itself again after 30 seconds, so a screen left open does
 * not keep a password on it. */
export function SecretCard({ id, label }: { id: string; label: string }) {
  const styles = useStyles();
  const [value, setValue] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (value === null) return;
    const t = window.setTimeout(() => setValue(null), HIDE_AFTER_MS);
    return () => window.clearTimeout(t);
  }, [value]);

  const show = async () => {
    setError(null);
    try {
      setValue((await api.revealLocked(id))?.value ?? '');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not open it.');
    }
  };
  const copy = async () => {
    try {
      const v = value ?? (await api.revealLocked(id))?.value ?? '';
      await navigator.clipboard.writeText(v);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setError('Could not copy it. Press Show and copy it by hand.');
    }
  };

  return (
    <div className={styles.card} role="group" aria-label={`Saved: ${label}`}>
      <LockClosedRegular fontSize={20} aria-hidden="true" />
      <div className={styles.main}>
        <Caption1 className={styles.sub}>{label.replace('[saved securely]', '…').replace(/\.$/, '')}</Caption1>
        {value === null ? (
          <Text className={styles.hidden} aria-label="hidden">••••••••</Text>
        ) : (
          <Text className={styles.value}>{value}</Text>
        )}
        {error && <Caption1 className={styles.error}>{error}</Caption1>}
      </div>
      <Button size="small" appearance="subtle" icon={value === null ? <EyeRegular /> : <EyeOffRegular />}
        onClick={() => (value === null ? show() : setValue(null))}>
        {value === null ? 'Show' : 'Hide'}
      </Button>
      <Button size="small" appearance="subtle" icon={copied ? <CheckmarkRegular /> : <CopyRegular />} onClick={copy}
        aria-label="Copy" />
    </div>
  );
}
