import { useEffect, useState } from 'react';
import { Badge, Body1, Button, Caption1, Card, Text, makeStyles, tokens } from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { api, type Fact } from '../../lib/crs';

const useStyles = makeStyles({
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, margin: 0, padding: 0, listStyle: 'none' },
  card: { gap: tokens.spacingVerticalXS },
  meta: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
  ref: { fontFamily: tokens.fontFamilyMonospace, maxWidth: '280px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  inferred: { color: tokens.colorPaletteMarigoldForeground1 },
  empty: { color: tokens.colorNeutralForeground3, padding: tokens.spacingVerticalXL, textAlign: 'center' },
});

const ORIGIN_COPY: Record<Fact['origin'], string> = {
  stated: 'you said this',
  observed: 'seen directly',
  inferred: 'worked out',
};

/* What Primnox recorded on its own, and where each piece came from.
 *
 * A memory is something you asked it to keep; a fact came from a file, a tool,
 * a repository or its own inference — and the difference between the last
 * two is the reason this list exists. `origin` gets the most prominent
 * treatment, as a word rather than a colour, and only an inference carries a
 * confidence figure: a percentage beside something you stated outright
 * invites doubting your own sentence.
 */
export function FactList({ limit = 60 }: { limit?: number }) {
  const styles = useStyles();
  const [facts, setFacts] = useState<Fact[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    api
      .facts({ limit })
      .then((d) => live && setFacts(d.facts ?? []))
      .catch(() => {
        if (!live) return;
        setFacts([]);
        setFailed(true);
      });
    return () => {
      live = false;
    };
  }, [limit]);

  if (facts === null) return <GooSpinner size="small" />;
  if (failed) return <Body1 className={styles.empty}>Couldn't read what Primnox has observed.</Body1>;
  if (facts.length === 0) {
    return (
      <Body1 className={styles.empty}>
        Nothing observed yet. Facts appear as Primnox reads files and runs tools — you don't add them by hand.
      </Body1>
    );
  }

  return (
    <ul className={styles.list}>
      {facts.map((fact) => (
        <li key={fact.id}>
          <FactRow fact={fact} />
        </li>
      ))}
    </ul>
  );
}

function FactRow({ fact }: { fact: Fact }) {
  const styles = useStyles();
  const [open, setOpen] = useState(false);
  return (
    <Card size="small" className={styles.card}>
      <Text>{fact.text}</Text>
      <div className={styles.meta}>
        <Caption1 className={fact.origin === 'inferred' ? styles.inferred : undefined}>{ORIGIN_COPY[fact.origin]}</Caption1>
        <Caption1>via {fact.source}</Caption1>
        {fact.source_ref && (
          <Caption1 className={styles.ref} title={fact.source_ref}>
            {fact.source_ref}
          </Caption1>
        )}
        {fact.origin === 'inferred' && <Caption1>{Math.round(fact.confidence * 100)}% sure</Caption1>}
        {fact.disputed === 1 && (
          <Badge appearance="tint" color="warning" size="small">
            disputed
          </Badge>
        )}
        {fact.stale === 1 && (
          <Badge appearance="tint" color="informative" size="small">
            stale
          </Badge>
        )}
        {fact.supersedes && (
          <Button size="small" appearance="transparent" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            replaced something
          </Button>
        )}
      </div>
      {open && fact.supersedes && <Caption1 className={styles.ref}>supersedes {fact.supersedes}</Caption1>}
    </Card>
  );
}
