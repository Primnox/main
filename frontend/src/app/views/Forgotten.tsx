import { useCallback, useEffect, useState } from 'react';
import { Button, Caption1, Card, MessageBar, MessageBarBody, Text, makeStyles, tokens } from '@fluentui/react-components';
import { PnxUndo } from '@primnox/ui';
import { api, errorText, type ForgottenFact } from '../../lib/crs';

/* What was forgotten in the last month, and can still be put back (memory/erasing.py). The words aren't shown
 * until they are asked for: whoever forgot somebody doesn't want to read about them on the way to something else. */
const useStyles = makeStyles({
  card: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, padding: tokens.spacingHorizontalM, marginTop: tokens.spacingVerticalL },
  head: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: tokens.spacingHorizontalS },
  words: { flex: '1 1 180px', minWidth: 0, display: 'flex', flexDirection: 'column' },
  muted: { color: tokens.colorNeutralForeground3 },
});

const day = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });

export function Forgotten({ count, onChanged }: { count: number; onChanged: () => void }) {
  const styles = useStyles();
  const [facts, setFacts] = useState<ForgottenFact[]>([]);
  const [days, setDays] = useState(30);
  const [open, setOpen] = useState(false);
  const [sure, setSure] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback(() => {
    api.forgotten().then((r) => { setFacts(r.forgotten ?? []); setDays(r.days ?? 30); }, () => undefined);
  }, []);
  useEffect(load, [load, count]);

  const doing = async (work: () => Promise<unknown>) => {
    setProblem(null);
    setSure(false);
    try {
      await work();
    } catch (e) {
      setProblem(errorText(e, 'Could not change that. Try again.'));
    }
    load();
    onChanged();
  };

  if (facts.length === 0) return null;
  return (
    <Card className={styles.card} aria-labelledby="pnx-forgotten-title">
      <div className={styles.head}>
        <div className={styles.words}>
          <Text id="pnx-forgotten-title" weight="semibold">Forgotten</Text>
          <Caption1 className={styles.muted}>
            {`${facts.length} ${facts.length === 1 ? 'thing' : 'things'}, not used any more and erased for good ${days} days after you forgot ${facts.length === 1 ? 'it' : 'them'}.`}
          </Caption1>
        </div>
        {sure ? (
          <>
            <Text>Erase for good?</Text>
            <Button size="small" appearance="primary" onClick={() => void doing(() => api.eraseForgotten())}>Erase</Button>
            <Button size="small" onClick={() => setSure(false)}>Keep</Button>
          </>
        ) : (
          <>
            <Button size="small" appearance="subtle" aria-expanded={open} onClick={() => setOpen((v) => !v)}>{open ? 'Hide' : 'Show'}</Button>
            <Button size="small" appearance="subtle" onClick={() => setSure(true)}>Erase all now</Button>
          </>
        )}
      </div>
      {open && facts.map((f) => (
        <div key={f.id} className={styles.head}>
          <div className={styles.words}>
            <Text>{f.text}</Text>
            <Caption1 className={styles.muted}>{`Erased on ${day.format(new Date(f.until))}`}</Caption1>
          </div>
          <Button size="small" appearance="subtle" icon={<PnxUndo />} onClick={() => void doing(() => api.restoreMemory(f.id))}>Put back</Button>
          <Button size="small" appearance="subtle" aria-label={`Erase now: ${f.text}`} onClick={() => void doing(() => api.eraseForgotten(f.id))}>Erase now</Button>
        </div>
      ))}
      {problem && <MessageBar intent="error" layout="multiline"><MessageBarBody>{problem}</MessageBarBody></MessageBar>}
    </Card>
  );
}
