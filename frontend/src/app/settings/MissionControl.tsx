import { useCallback, useEffect, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Card,
  Text,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { ArrowClockwiseRegular, PlugConnectedRegular } from '@fluentui/react-icons';
import { api, type ConnectionTest, type ModelHealth, type Telemetry } from '../../lib/crs';
import { Section, StatusDot, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  stats: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))',
    gap: tokens.spacingHorizontalS,
  },
  stat: { padding: tokens.spacingHorizontalM, gap: tokens.spacingVerticalXXS },
  statValue: { fontSize: tokens.fontSizeBase500, fontWeight: tokens.fontWeightSemibold, fontVariantNumeric: 'tabular-nums' },
  grid: { display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(220px, 300px)', gap: tokens.spacingHorizontalS },
  panel: { padding: tokens.spacingHorizontalM, gap: tokens.spacingVerticalS },
  step: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  stepFirst: { border: `${tokens.strokeWidthThin} solid ${tokens.colorBrandStroke2}`, backgroundColor: tokens.colorBrandBackground2 },
  stepSkipped: { opacity: 0.6 },
  stepIndex: { width: '16px', color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  stepText: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  dl: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS, margin: 0 },
  dlRow: { display: 'flex', justifyContent: 'space-between', gap: tokens.spacingHorizontalM },
  log: { margin: 0, paddingLeft: tokens.spacingHorizontalL, display: 'flex', flexDirection: 'column', gap: '2px' },
  resident: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS, alignItems: 'center' },
});

/* Mission Control — "is this working", answered in one place.
 *
 * Every number is measured. There is no tokens-per-second (nothing times the
 * gap between tokens, and totals over wall-clock count reading time as slow
 * inference) and no quality rating (Primnox has never run a benchmark). What
 * is here instead: providers, what's loaded locally, turns today and how many
 * finished, whether this turn leaves the device, and the route the next turn
 * will actually take.
 *
 * Polls only while a turn is live or a breaker is counting down — re-fetching
 * a healthy dashboard every few seconds is a request for nothing.
 */
/* Reachable is not usable: a route can answer every request and still drop
   all but the last message — measured on OmniRoute's deepseek-web bridge, where
   the chat forgot every earlier turn. Said plainly, with what Primnox does
   about it, because the fix is automatic but the cause is worth knowing. */
function memoryLine(r: ConnectionTest & { profile: string }): string | null {
  const m = r.memory;
  if (!m) return null;
  if (m.error) return `  memory check could not run: ${m.error.slice(0, 100)}`;
  const lost = [!m.keeps_history && 'earlier messages', !m.keeps_system && 'its instructions'].filter(Boolean);
  const via = m.served_by ? ` (served by ${m.served_by})` : '';
  return lost.length
    ? `  ⚠ forgets ${lost.join(' and ')}${via} — Primnox now sends it the whole conversation in one message.`
    : `  keeps the conversation${via}.`;
}

export function MissionControl({ refreshKey, onMeasured }: { refreshKey: number; onMeasured: () => void }) {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [tele, setTele] = useState<Telemetry | null>(null);
  const settled = tele?.turns ? tele.turns.completed + tele.turns.failed + tele.turns.cancelled : 0;
  const finishedRate = tele?.turns && settled > 0 ? tele.turns.completed / settled : null;
  const [health, setHealth] = useState<ModelHealth | null>(null);
  const [testing, setTesting] = useState(false);
  const [log, setLog] = useState<string[]>([]);

  const load = useCallback(() => {
    api.telemetry().then(setTele).catch(() => setTele(null));
    api.modelHealth().then(setHealth).catch(() => setHealth(null));
  }, []);

  useEffect(load, [load, refreshKey]);

  const busy = (tele?.turns.live ?? 0) > 0 || (tele?.open_circuits ?? 0) > 0;
  useEffect(() => {
    if (!busy) return;
    const t = window.setInterval(load, 4000);
    return () => window.clearInterval(t);
  }, [busy, load]);

  /* Each line is a real result from the probe, not a canned sequence. */
  const runTest = async () => {
    setTesting(true);
    setLog(['Testing every configured provider…']);
    try {
      const { results } = await api.testAllProfiles();
      const lines = results.flatMap((r) =>
        r.ok
          ? [`${r.profile}: reachable in ${Math.round(r.latency_ms)} ms, ${r.models.length} models offered.`, memoryLine(r)]
          : [`${r.profile}: ${r.reason.replace(/_/g, ' ')} — ${r.error.slice(0, 120)}`],
      ).filter((l): l is string => !!l);
      setLog([...lines, `${results.filter((r) => r.ok).length} of ${results.length} answered.`]);
      load();
      onMeasured();
    } catch (e) {
      setLog([`The test could not run: ${e instanceof Error ? e.message : String(e)}`]);
    } finally {
      setTesting(false);
    }
  };

  const chain = (health?.chain ?? []).filter((step) => !step.error);
  const healthy = tele?.healthy ?? true;
  // "All clear" has to agree with the tiles under it. It read only the circuit
  // breakers, so it showed green beside 0% completed and three failed turns —
  // an exhausted gateway fails every turn without ever tripping a breaker.
  const failing = finishedRate != null && finishedRate < 0.9 && (tele?.turns.failed ?? 0) > 0;

  const stat = (value: React.ReactNode, label: string, tone?: 'ok' | 'warn') => (
    <Card className={styles.stat} size="small">
      <span className={mergeClasses(styles.statValue, tone === 'ok' && s.ok, tone === 'warn' && s.warn)}>{value ?? '—'}</span>
      <Caption1 className={s.sub}>{label}</Caption1>
    </Card>
  );

  return (
    <Section
      title="Mission control"
      lead="Measured numbers only: what is configured, what ran today, and where the next message will go."
      actions={
        <>
          <Badge appearance="tint" color={healthy && !failing ? 'success' : 'warning'}>
            {!healthy
              ? `${tele?.open_circuits} benched`
              : failing
                ? `${tele?.turns.failed} failed today`
                : 'All clear'}
          </Badge>
          <Tooltip content="Refresh" relationship="label">
            <Button appearance="subtle" size="small" icon={<ArrowClockwiseRegular />} onClick={load} />
          </Tooltip>
        </>
      }
    >
      <div className={styles.stats}>
        {stat(tele?.providers, 'Providers')}
        {stat(tele?.local_loaded, 'Loaded locally', (tele?.local_loaded ?? 0) > 0 ? 'ok' : undefined)}
        {/* Turns, from the turns themselves. This showed provider requests as
            "Turns today" and the provider's success rate as "Finished" — 100%
            beside a session that had stopped and failed turns in it. */}
        {stat(tele?.turns?.today, 'Turns today')}
        {stat(
          finishedRate == null ? '—' : `${Math.round(finishedRate * 100)}%`,
          'Completed',
          finishedRate != null && finishedRate < 0.9 ? 'warn' : undefined,
        )}
        {stat(
          tele ? (tele.local_active ? 'On device' : tele.scrubbing ? 'Scrubbed' : 'Unscrubbed') : null,
          'Next turn',
          tele ? (tele.local_active || tele.scrubbing ? 'ok' : 'warn') : undefined,
        )}
      </div>

      <div className={styles.grid}>
        <Card className={styles.panel}>
          <Caption1 className={s.sub}>Route map — the order the next turn will try</Caption1>
          {!health && <GooSpinner size="tiny" />}
          {health && chain.length === 0 && <Caption1 className={s.sub}>Nothing configured to route to yet.</Caption1>}
          {chain.map((step, i) => {
            const skipped = !step.eligible;
            return (
              <div
                key={step.key + i}
                className={mergeClasses(styles.step, i === 0 && !skipped && styles.stepFirst, skipped && styles.stepSkipped)}
              >
                <span className={styles.stepIndex}>{i + 1}</span>
                <StatusDot tone={skipped ? 'warn' : i === 0 ? 'ok' : 'idle'} />
                <span className={styles.stepText}>
                  <Text size={200}>{step.provider === 'active' ? 'Active provider' : step.provider}</Text>
                  <Caption1 className={s.sub}>
                    {step.model}
                    {step.local ? ' · on this device' : ''}
                  </Caption1>
                </span>
                <Caption1 className={s.sub}>{i === 0 ? 'first' : skipped ? 'skipped' : 'fallback'}</Caption1>
              </div>
            );
          })}
        </Card>

        <Card className={styles.panel}>
          <Caption1 className={s.sub}>This session</Caption1>
          <dl className={styles.dl}>
            {[
              ['First token', tele?.latency_ms == null ? 'not measured yet' : `${Math.round(tele.latency_ms)} ms`],
              ['Turns today', String(tele?.turns.today ?? 0)],
              ['Failed', String(tele?.turns.failed ?? 0)],
              ['Stopped', String(tele?.turns.cancelled ?? 0)],
              ['Benched', String(tele?.open_circuits ?? 0)],
            ].map(([k, v]) => (
              <div key={k} className={styles.dlRow}>
                <Caption1 as="span" className={s.sub}>
                  {k}
                </Caption1>
                <Caption1 as="span">{v}</Caption1>
              </div>
            ))}
          </dl>
          <Button icon={testing ? <GooSpinner size="extra-tiny" /> : <PlugConnectedRegular />} disabled={testing} onClick={runTest}>
            Run connection test
          </Button>
          {log.length > 0 && (
            <ol className={styles.log}>
              {log.map((line, i) => (
                <li key={i}>
                  <Caption1 className={s.mono}>{line}</Caption1>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>

      {/* "Installed" and "loaded" are different states; only loaded costs VRAM. */}
      {(tele?.loaded_models.length ?? 0) > 0 && (
        <div className={styles.resident}>
          <Caption1 className={s.sub}>Resident in memory:</Caption1>
          {tele!.loaded_models.map((m) => (
            <Badge key={m.name} appearance="outline">
              {m.name} · {m.vram_gb} GB
            </Badge>
          ))}
        </div>
      )}
    </Section>
  );
}
