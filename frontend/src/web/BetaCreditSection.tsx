/* Settings › Account on the web: what a tester's beta credit has left in each
 * window. Answered by WebBackend's /web/beta-credit (server: GET /model-key/usage).
 * Shows nothing for someone without beta credit. */
import { useEffect, useState } from 'react';
import { Caption1, ProgressBar, Text, makeStyles, tokens } from '@fluentui/react-components';
import { API } from '../lib/crs';
import { Section } from '../app/settings/shared';
import { BETA_CONDITION } from './BetaNotice';
import { usd, whenFree, type TesterUsage } from '../../../web/client/src/model/testerCredit';

const useStyles = makeStyles({
  rows: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, maxWidth: '480px' },
  row: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  head: { display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: tokens.spacingHorizontalM },
  dim: { color: tokens.colorNeutralForeground3 },
});

function Bar({ label, used, limit, note, paused }: { label: string; used: number; limit: number; note: string; paused: boolean }) {
  const styles = useStyles();
  const frac = limit > 0 ? Math.min(1, used / limit) : 0;
  return (
    <div className={styles.row}>
      <div className={styles.head}>
        <Text weight="semibold">{label}</Text>
        <Caption1 className={styles.dim}>
          {usd(Math.min(used, limit))} of {usd(limit)}
        </Caption1>
      </div>
      <ProgressBar
        value={frac}
        thickness="large"
        color={paused || frac >= 1 ? 'error' : frac >= 0.8 ? 'warning' : 'brand'}
        aria-label={`${label}: ${usd(used)} of ${usd(limit)} used`}
      />
      <Caption1 className={styles.dim}>{note}</Caption1>
    </div>
  );
}

export function BetaCreditSection() {
  const styles = useStyles();
  const [u, setU] = useState<TesterUsage | null>(null);

  useEffect(() => {
    let live = true;
    const load = () =>
      fetch(`${API}/web/beta-credit`)
        .then((r) => (r.ok ? (r.json() as Promise<TesterUsage>) : null))
        .then((v) => live && setU(v))
        .catch(() => undefined);
    void load();
    // A paused window frees up on its own; keep the figures current while open.
    const t = setInterval(load, 60_000);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, []);

  if (!u) return null;
  const now = Date.now();
  const paused = (w: 'five_hour' | 'week') => u.pausedUntil !== null && u.pausedWindow === w;
  const freeNote = (w: 'five_hour' | 'week', fallback: string) =>
    paused(w) ? `Paused. Frees up ${w === 'five_hour' ? 'at ' : ''}${whenFree(u.pausedUntil!, now)}.` : fallback;
  const monthOn = new Date(u.month.resetsAt).toLocaleDateString(undefined, { month: 'long', day: 'numeric', timeZone: 'UTC' });

  return (
    <Section
      title="Beta credit"
      lead={`Primnox pays for your replies on the beta credit model, up to these limits. Your own API key in Models has no limits from Primnox. ${BETA_CONDITION}`}
    >
      <div className={styles.rows}>
        <Bar
          label="Last 5 hours"
          used={u.fiveHour.usedUsd}
          limit={u.fiveHour.limitUsd}
          paused={paused('five_hour')}
          note={freeNote('five_hour', 'Spending older than 5 hours stops counting.')}
        />
        <Bar
          label="Last 7 days"
          used={u.week.usedUsd}
          limit={u.week.limitUsd}
          paused={paused('week')}
          note={freeNote('week', 'Spending older than 7 days stops counting.')}
        />
        {u.month.usedUsd !== null && (
          <Bar
            label="This month"
            used={u.month.usedUsd}
            limit={u.month.limitUsd}
            paused={u.month.usedUsd >= u.month.limitUsd}
            note={`Resets on ${monthOn}.`}
          />
        )}
      </div>
    </Section>
  );
}
