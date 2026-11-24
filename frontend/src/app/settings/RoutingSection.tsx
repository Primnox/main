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
import { ArrowClockwiseRegular, ArrowCounterclockwiseRegular, ShieldErrorRegular } from '@fluentui/react-icons';
import { api, type Circuit, type ModelHealth, type RouteStep } from '../../lib/crs';
import { GuideInline } from './GuideInline';
import { Section, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, margin: 0, padding: 0, listStyle: 'none' },
  step: { flexDirection: 'row', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}` },
  skipped: { opacity: 0.6 },
  index: { width: '16px', color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  grow: { flex: 1, minWidth: 0 },
});

function countdown(seconds: number): string {
  if (seconds <= 0) return 'any moment';
  if (seconds < 60) return `${Math.ceil(seconds)}s`;
  return `${Math.floor(seconds / 60)}m ${Math.ceil(seconds % 60)}s`;
}

/* The one factor that ruled a candidate out. A zero always has a cause, and
   naming it is the point of showing factors at all. */
function blocker(step: RouteStep): string | null {
  if (step.eligible) return null;
  const zero = Object.entries(step.factors ?? {}).find(([, v]) => v === 0);
  return zero ? zero[0] : 'unavailable';
}

/* Where a turn will actually go, and what happened to the ones that failed.
 *
 * Answers "why did my reply come from Ollama when I picked Groq" — a rate
 * limit an hour ago, a breaker still counting down, a key being rejected.
 * Nothing is editable except reset, which is what "I just fixed the key,
 * stop waiting out the cooldown" means to a breaker. Polls only while a
 * breaker is open, because a countdown that doesn't move is worse than none.
 */
export function RoutingSection({ refreshKey }: { refreshKey: number }) {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [data, setData] = useState<ModelHealth | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.modelHealth());
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const anyOpen = (data?.circuits ?? []).some((c) => c.open);
  useEffect(() => {
    if (!anyOpen) return;
    const t = window.setInterval(load, 2000);
    return () => window.clearInterval(t);
  }, [anyOpen, load]);

  const reset = async (key?: string) => {
    setBusy(true);
    try {
      await api.resetModelHealth(key);
      await load();
    } finally {
      setBusy(false);
    }
  };

  const chain = (data?.chain ?? []).filter((step) => !step.error);
  const chainError = data?.chain.find((step) => step.error)?.error;
  const troubled = (data?.circuits ?? []).filter((c) => c.open || c.terminal || c.failures > 0);

  return (
    <Section
      title="Routing"
      lead={
        data
          ? `The order the next turn will try, up to ${data.attempts_allowed} provider${data.attempts_allowed === 1 ? '' : 's'}. Your active provider is always first; the rest are ranked by what has been observed of them. A local provider never falls back to a cloud one.`
          : undefined
      }
      actions={
        <Tooltip content="Refresh" relationship="label">
          <Button appearance="subtle" size="small" icon={<ArrowClockwiseRegular />} onClick={load} />
        </Tooltip>
      }
    >
      {failed && <Caption1 className={s.sub}>The backend didn't answer. Routing state lives in memory, so it's empty until something is sent.</Caption1>}
      {!data && !failed && <GooSpinner size="tiny" />}
      {chainError && <Caption1 className={s.bad}>{chainError}</Caption1>}
      {data && chain.length === 0 && !chainError && <Caption1 className={s.sub}>Nothing configured to route to yet.</Caption1>}

      <ol className={styles.list}>
        {chain.map((step, i) => {
          const why = blocker(step);
          return (
            <li key={step.key + i}>
              <Card size="small" className={mergeClasses(styles.step, !!why && styles.skipped)}>
                <span className={styles.index}>{i + 1}</span>
                <span className={styles.grow}>
                  <Text size={200}>{step.provider === 'active' ? 'Active provider' : step.provider}</Text>{' '}
                  <Caption1 className={s.sub}>· {step.model}</Caption1>
                </span>
                {step.local && (
                  <Badge appearance="tint" size="small" color="success">
                    local
                  </Badge>
                )}
                {/* No score on the active provider: it's first because it was
                    chosen, and 1.00 beside a fallback's 0.28 reads as a ranking. */}
                {why ? (
                  <Caption1 className={s.warn}>skipped · {why}</Caption1>
                ) : step.origin === 'active' ? (
                  <Caption1 className={s.sub}>your choice</Caption1>
                ) : (
                  <Tooltip content={step.reasons.join(' · ')} relationship="description">
                    <Caption1 className={s.sub}>{step.score.toFixed(2)}</Caption1>
                  </Tooltip>
                )}
              </Card>
            </li>
          );
        })}
      </ol>

      {troubled.length > 0 && (
        <>
          <div className={s.sectionHead}>
            <Caption1 className={s.sub}>Observed problems</Caption1>
            <div className={s.sectionActions}>
              <Button size="small" appearance="subtle" disabled={busy} onClick={() => reset()}>
                Clear all
              </Button>
            </div>
          </div>
          {troubled.map((c) => (
            <CircuitRow key={c.key} circuit={c} busy={busy} onReset={reset} />
          ))}
        </>
      )}

      <GuideInline slug="routing-and-failover" label="Why did it pick that one?" />
      <GuideInline slug="what-leaves-your-device" label="What leaves this device" />
    </Section>
  );
}

function CircuitRow({ circuit, busy, onReset }: { circuit: Circuit; busy: boolean; onReset: (key: string) => void }) {
  const styles = useStyles();
  const s = useSettingsStyles();
  /* Health is recorded against endpoint + model so renaming a profile keeps its
     history; the URL is trimmed to its host for the row. */
  const [url, model] = circuit.key.split('|');
  let host = url;
  try {
    host = new URL(url).host;
  } catch {
    /* local://echo and similar */
  }

  return (
    <Card size="small" className={styles.step}>
      {circuit.open ? (
        <Caption1 className={s.warn}>
          <ShieldErrorRegular /> benched · {countdown(circuit.opens_in_s)}
        </Caption1>
      ) : (
        <Caption1 className={s.sub}>{circuit.state === 'half_open' ? 'probing' : 'ok'}</Caption1>
      )}
      <Caption1 className={mergeClasses(styles.grow, s.sub)}>
        {host} · {model}
        {circuit.latency_ms !== null && ` · ${Math.round(circuit.latency_ms)} ms`}
        {circuit.calls > 0 && ` · ${circuit.failures}/${circuit.calls} failed`}
      </Caption1>
      {/* The cause, with the full error on hover — "benched" alone sends
          someone to a log file for what this screen already knows. */}
      <Tooltip content={circuit.last_error || circuit.reason || 'no error recorded'} relationship="description">
        <Caption1 className={s.sub}>{circuit.reason || '—'}</Caption1>
      </Tooltip>
      <Tooltip content="Forget this and try it on the next turn" relationship="label">
        <Button size="small" appearance="subtle" icon={<ArrowCounterclockwiseRegular />} disabled={busy} onClick={() => onReset(circuit.key)} />
      </Tooltip>
    </Card>
  );
}
