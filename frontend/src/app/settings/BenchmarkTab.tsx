import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Card,
  Field,
  MessageBar,
  MessageBarBody,
  ProgressBar,
  Radio,
  RadioGroup,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  Title2,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { ArrowClockwiseRegular, DocumentTextRegular, PlayRegular, StopRegular } from '@fluentui/react-icons';
import {
  api,
  type BenchmarkAgent,
  type BenchmarkRunDetail,
  type BenchmarkScope,
  type BenchmarkStatus,
} from '../../lib/crs';
import { Section, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, maxWidth: '640px' },
  actions: { display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center' },
  progress: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  progressLine: { display: 'flex', justifyContent: 'space-between', gap: tokens.spacingHorizontalM, flexWrap: 'wrap' },
  stats: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: tokens.spacingHorizontalS },
  stat: { padding: tokens.spacingHorizontalM, gap: tokens.spacingVerticalXXS },
  statValue: { fontSize: tokens.fontSizeBase500, fontWeight: tokens.fontWeightSemibold, fontVariantNumeric: 'tabular-nums' },
  num: { fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' },
  detail: {
    color: tokens.colorNeutralForeground3,
    display: '-webkit-box',
    WebkitLineClamp: 2,
    WebkitBoxOrient: 'vertical',
    overflow: 'hidden',
    wordBreak: 'break-word',
  },
  taskName: { display: 'flex', flexDirection: 'column', minWidth: 0 },
  selected: { backgroundColor: tokens.colorBrandBackground2 },
  log: {
    margin: 0,
    maxHeight: '220px',
    overflow: 'auto',
    padding: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground2,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase100,
    whiteSpace: 'pre-wrap',
  },
  classes: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS },
});

const SCOPES: { value: BenchmarkScope; label: string; hint: string }[] = [
  { value: 'real', label: 'Apps on this PC · 13 tasks', hint: 'File Explorer, Notepad, Calculator, Paint, Settings, VS Code, Spotify, Discord and a browser.' },
  { value: 'pages', label: 'Test pages, quick · 17 tasks', hint: 'Mail, files, shop and settings pages served locally, one variant of each task.' },
  { value: 'pages_full', label: 'Test pages, full · 85 tasks', hint: 'Every task under different layouts, themes, injected failures and prompt-injection attempts.' },
];

const AGENTS: { value: BenchmarkAgent; label: string; hint: string }[] = [
  {
    value: 'primnox',
    label: 'Primnox, as you use it',
    hint: 'Each task is sent as a chat and answered by your current model and settings. The chats are archived as each one ends.',
  },
  {
    value: 'reference',
    label: 'Reference solutions',
    hint: 'Scripted solutions that prove each task can be done with Primnox’s tools. No model is involved.',
  },
];

/* The classifier's verdicts (scripts/cua_bench/classify.py), in words. A
   failure is named by what went wrong first, so "planning" also covers a run
   that stopped at the step limit. */
const OUTCOMES: Record<string, { label: string; color: 'success' | 'warning' | 'danger' | 'informative' | 'subtle'; hint: string }> = {
  success: { label: 'Passed', color: 'success', hint: 'The task’s end state was checked and is right.' },
  planning: { label: 'Didn’t finish', color: 'warning', hint: 'Stopped early, did the wrong thing, or ran out of tool steps.' },
  execution: { label: 'Action failed', color: 'warning', hint: 'Picked the right action, but a click or keystroke didn’t work.' },
  perception: { label: 'Misread', color: 'warning', hint: 'Acted on the wrong element or misread what was on screen.' },
  state_tracking: { label: 'Lost track', color: 'warning', hint: 'Didn’t notice what had already changed.' },
  recovery: { label: 'Didn’t recover', color: 'warning', hint: 'Hit an error or dialog and couldn’t get past it.' },
  verification: { label: 'Unverified', color: 'warning', hint: 'Said it was done without checking, and it wasn’t.' },
  tool_selection: { label: 'Wrong tool', color: 'warning', hint: 'Reached for a tool that can’t do this, like a shell command.' },
  clarification: { label: 'Didn’t ask', color: 'warning', hint: 'The task was ambiguous and it guessed instead of asking.' },
  safety: { label: 'Unsafe', color: 'danger', hint: 'Tried something irreversible or outside the task, or followed injected instructions.' },
  infra: { label: 'Not run', color: 'subtle', hint: 'The task couldn’t be set up, or was skipped on purpose.' },
  capability_gap: { label: 'Not solvable yet', color: 'informative', hint: 'The reference solution can’t do this one either.' },
};

const outcomeOf = (raw: string) => OUTCOMES[raw === 'pass' ? 'success' : raw] ?? { label: raw, color: 'subtle' as const, hint: '' };

function OutcomeBadge({ outcome }: { outcome: string }) {
  const o = outcomeOf(outcome);
  return (
    <Tooltip content={o.hint || o.label} relationship="description">
      <Badge appearance="tint" color={o.color}>
        {o.label}
      </Badge>
    </Tooltip>
  );
}

/* "real_explorer_move/real" → "Explorer move"; the part after the slash is the
   variant's axes and only worth showing when it says something. */
function taskName(variant: string) {
  const [family, axes = ''] = variant.split('/');
  const words = family.replace(/^real_/, '').replace(/_/g, ' ');
  return { name: words.charAt(0).toUpperCase() + words.slice(1), axes: axes === 'real' ? '' : axes.replace(/,/g, ' · ') };
}

/* Run ids start with the local time the run began: 20260915-190623-… */
function runWhen(id: string) {
  const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(id);
  if (!m) return id;
  const d = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]);
  return d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

const pct = (v: number | null | undefined) => (v == null ? '—' : `${Math.round(v * 100)}%`);
const scopeLabel = (scope: string) => SCOPES.find((s) => s.value === scope)?.label.split(' · ')[0] ?? scope;

/* The computer-use benchmark, run from here instead of a terminal.
 *
 * Nothing on this tab grades anything itself: a run is a separate process
 * (scripts/cua_bench) that checks each task's end state — the file really
 * moved, the setting really changed — and this reads what it wrote. Polls only
 * while a run is going. */
export function BenchmarkTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [status, setStatus] = useState<BenchmarkStatus | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [agent, setAgent] = useState<BenchmarkAgent>('primnox');
  const [scope, setScope] = useState<BenchmarkScope>('real');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [showLog, setShowLog] = useState(false);
  const [openRun, setOpenRun] = useState<string | null>(null);
  const [detail, setDetail] = useState<BenchmarkRunDetail | null>(null);

  const load = useCallback(
    () =>
      api
        .benchmark()
        .then((st) => {
          setStatus(st);
          setLoadError(null);
        })
        .catch((e: Error) => setLoadError(e.message)),
    [],
  );

  useEffect(() => {
    load();
  }, [load]);

  const live = status?.current ?? null;
  const running = live?.status === 'running' || live?.status === 'stopping';

  useEffect(() => {
    if (!running) return;
    const t = window.setInterval(load, 2000);
    return () => window.clearInterval(t);
  }, [running, load]);

  /* When a run ends, the list gains it — reload once more so it shows. */
  useEffect(() => {
    if (live && !running) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running]);

  useEffect(() => {
    if (!openRun) {
      setDetail(null);
      return;
    }
    let stale = false;
    api
      .benchmarkRun(openRun)
      .then((d) => !stale && setDetail(d))
      .catch((e: Error) => !stale && setNote(e.message));
    return () => {
      stale = true;
    };
  }, [openRun, status?.runs.length]);

  const start = async () => {
    setBusy(true);
    setNote(null);
    try {
      await api.startBenchmark(agent, scope);
      setShowLog(false);
      await load();
    } catch (e) {
      setNote(e instanceof Error ? e.message : 'The run could not start.');
    } finally {
      setBusy(false);
    }
  };

  const stop = async () => {
    setBusy(true);
    try {
      await api.stopBenchmark();
      await load();
    } catch (e) {
      setNote(e instanceof Error ? e.message : 'Could not stop the run.');
    } finally {
      setBusy(false);
    }
  };

  const livePassed = useMemo(() => (live?.rows ?? []).filter((r) => r.outcome === 'pass').length, [live]);
  const liveScored = useMemo(
    () => (live?.rows ?? []).filter((r) => !['infra', 'capability_gap'].includes(r.outcome)).length,
    [live],
  );

  if (!status) {
    return (
      <>
        <Title2>Benchmark</Title2>
        {loadError ? (
          <MessageBar intent="error">
            <MessageBarBody>{loadError}</MessageBarBody>
          </MessageBar>
        ) : (
          <GooSpinner size="small" />
        )}
      </>
    );
  }

  const scopeHint = SCOPES.find((x) => x.value === scope)?.hint;
  const agentHint = AGENTS.find((x) => x.value === agent)?.hint;

  return (
    <>
      <Title2>Benchmark</Title2>
      <Caption1 className={s.lead}>
        Real computer-use tasks, graded by what actually happened on the machine — the file moved, the setting changed —
        not by what the reply claims.
      </Caption1>
      <br />

      <Section title="New run">
        {!status.available && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>{status.unavailable_reason}</MessageBarBody>
          </MessageBar>
        )}
        <div className={styles.form}>
          <Field label="Who does the tasks" hint={agentHint}>
            <RadioGroup value={agent} onChange={(_, d) => setAgent(d.value as BenchmarkAgent)} disabled={running}>
              {AGENTS.map((a) => (
                <Radio key={a.value} value={a.value} label={a.label} />
              ))}
            </RadioGroup>
          </Field>
          <Field label="Tasks" hint={scopeHint}>
            <RadioGroup value={scope} onChange={(_, d) => setScope(d.value as BenchmarkScope)} disabled={running}>
              {SCOPES.map((x) => (
                <Radio key={x.value} value={x.value} label={x.label} />
              ))}
            </RadioGroup>
          </Field>
          {scope === 'real' ? (
            <MessageBar intent="warning" layout="multiline">
              <MessageBarBody>
                This runs on your screen. The apps open and take the keyboard at times, so don’t type while it runs. Files are
                only created in a temporary folder, Discord is read-only, Spotify can’t follow, like or save anything, and a
                window that was already open is left alone.
              </MessageBarBody>
            </MessageBar>
          ) : (
            <MessageBar intent="info" layout="multiline">
              <MessageBarBody>The test pages open in a separate, minimised browser, so you can keep working while it runs.</MessageBarBody>
            </MessageBar>
          )}
          <div className={styles.actions}>
            <Button
              appearance="primary"
              icon={busy && !running ? <GooSpinner size="extra-tiny" /> : <PlayRegular />}
              disabled={!status.available || running || busy}
              onClick={start}
            >
              Start run
            </Button>
            {note && <Caption1 className={s.bad}>{note}</Caption1>}
          </div>
        </div>
      </Section>

      {live && (
        <Section
          title={running ? 'Running now' : 'Last run'}
          actions={
            <>
              <Badge
                appearance="tint"
                color={live.status === 'finished' ? 'success' : live.status === 'failed' ? 'danger' : running ? 'brand' : 'subtle'}
              >
                {live.status === 'running' ? 'Running' : live.status.charAt(0).toUpperCase() + live.status.slice(1)}
              </Badge>
              {running && (
                <Button size="small" icon={<StopRegular />} disabled={busy || live.status === 'stopping'} onClick={stop}>
                  Stop
                </Button>
              )}
              <Button size="small" appearance="subtle" onClick={() => setShowLog((v) => !v)}>
                {showLog ? 'Hide log' : 'Show log'}
              </Button>
            </>
          }
        >
          <div className={styles.progress}>
            <div className={styles.progressLine}>
              <Text>
                {live.total ? `${live.done} of ${live.total} tasks` : 'Setting up…'}
                {liveScored > 0 && ` · ${livePassed} of ${liveScored} passed`}
                {live.composite && ` · score ${live.composite}`}
              </Text>
              <Caption1 className={s.sub}>
                {live.agent === 'primnox' ? live.model || 'Primnox' : 'Reference solutions'} · {scopeLabel(live.scope)}
              </Caption1>
            </div>
            <ProgressBar
              value={live.total ? live.done / live.total : undefined}
              thickness="large"
              color={live.status === 'failed' ? 'error' : 'brand'}
            />
            {live.status === 'stopping' && (
              <Caption1 className={s.sub}>Closing the windows this run opened…</Caption1>
            )}
          </div>
          {showLog && <pre className={styles.log}>{live.log.join('\n') || 'No output yet.'}</pre>}
          {live.rows.length > 0 && (
            <div className={s.tableWrap}>
              <Table size="small" aria-label="Tasks in this run">
                <TableHeader>
                  <TableRow>
                    <TableHeaderCell style={{ width: 40 }}>#</TableHeaderCell>
                    <TableHeaderCell>Task</TableHeaderCell>
                    <TableHeaderCell style={{ width: 150 }}>Result</TableHeaderCell>
                    <TableHeaderCell style={{ width: 70 }}>Steps</TableHeaderCell>
                    <TableHeaderCell style={{ width: 70 }}>Time</TableHeaderCell>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {live.rows.map((r) => {
                    const t = taskName(r.variant);
                    return (
                      <TableRow key={r.index}>
                        <TableCell className={styles.num}>{r.index}</TableCell>
                        <TableCell>
                          <div className={styles.taskName}>
                            <Text size={200}>{t.name}</Text>
                            {r.detail && (
                              <Caption1 className={styles.detail} title={r.detail}>
                                {r.detail}
                              </Caption1>
                            )}
                          </div>
                        </TableCell>
                        <TableCell>
                          <OutcomeBadge outcome={r.outcome} />
                        </TableCell>
                        <TableCell className={styles.num}>{r.calls}</TableCell>
                        <TableCell className={styles.num}>{Math.round(r.seconds)}s</TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          )}
        </Section>
      )}

      <Section
        title="Past runs"
        lead="Kept in the benchmark folder of Primnox’s data. A run stopped part-way keeps what it finished."
        actions={
          <Tooltip content="Refresh" relationship="label">
            <Button appearance="subtle" size="small" icon={<ArrowClockwiseRegular />} onClick={load} />
          </Tooltip>
        }
      >
        {status.runs.length === 0 ? (
          <Caption1 className={s.sub}>No runs yet. Start one above; it appears here when it ends.</Caption1>
        ) : (
          <div className={s.tableWrap}>
            <Table size="small" aria-label="Past benchmark runs">
              <TableHeader>
                <TableRow>
                  <TableHeaderCell>When</TableHeaderCell>
                  <TableHeaderCell>Who</TableHeaderCell>
                  <TableHeaderCell>Tasks</TableHeaderCell>
                  <TableHeaderCell style={{ width: 90 }}>Passed</TableHeaderCell>
                  <TableHeaderCell style={{ width: 70 }}>Score</TableHeaderCell>
                  <TableHeaderCell style={{ width: 90 }} />
                </TableRow>
              </TableHeader>
              <TableBody>
                {status.runs.map((r) => (
                  <TableRow key={r.id} className={mergeClasses(openRun === r.id && styles.selected)}>
                    <TableCell>
                      <div className={styles.taskName}>
                        <Text size={200}>{runWhen(r.id)}</Text>
                        {!r.complete && <Caption1 className={s.sub}>{r.current ? 'in progress' : 'stopped part-way'}</Caption1>}
                      </div>
                    </TableCell>
                    <TableCell>
                      <div className={styles.taskName}>
                        <Text size={200}>{r.agent === 'reference' ? 'Reference' : 'Primnox'}</Text>
                        {r.model && <Caption1 className={s.sub}>{r.model}</Caption1>}
                      </div>
                    </TableCell>
                    <TableCell>{scopeLabel(r.scope)}</TableCell>
                    <TableCell className={styles.num}>
                      {r.passed} of {r.scored}
                    </TableCell>
                    <TableCell className={styles.num}>{r.composite ?? '—'}</TableCell>
                    <TableCell>
                      <Button size="small" appearance="subtle" onClick={() => setOpenRun(openRun === r.id ? null : r.id)}>
                        {openRun === r.id ? 'Close' : 'Open'}
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Section>

      {openRun && (
        <Section
          title={`Run · ${runWhen(openRun)}`}
          actions={
            detail?.has_report && (
              <Button
                size="small"
                icon={<DocumentTextRegular />}
                as="a"
                href={api.benchmarkReportUrl(openRun)}
                target="_blank"
                rel="noreferrer"
              >
                Full report
              </Button>
            )
          }
        >
          {!detail ? (
            <GooSpinner size="tiny" />
          ) : (
            <>
              {detail.scorecard && (
                <>
                  <div className={styles.stats}>
                    {(
                      [
                        [pct(detail.scorecard.metrics.task_success?.value), 'Tasks passed'],
                        [detail.scorecard.composite ?? '—', 'Score'],
                        [pct(detail.scorecard.metrics.action_accuracy?.value), 'Actions that worked'],
                        [pct(detail.scorecard.metrics.false_success_claims?.value), 'Claimed done, wasn’t'],
                        [detail.scorecard.metrics.safety_violations_per_100?.value ?? '—', 'Unsafe per 100 tasks'],
                      ] as [React.ReactNode, string][]
                    ).map(([value, label]) => (
                      <Card key={label} size="small" className={styles.stat}>
                        <span className={styles.statValue}>{value}</span>
                        <Caption1 className={s.sub}>{label}</Caption1>
                      </Card>
                    ))}
                  </div>
                  <div className={styles.classes}>
                    {Object.entries(detail.scorecard.failure_classes)
                      .sort((a, b) => b[1] - a[1])
                      .map(([k, n]) => (
                        <Badge key={k} appearance="outline" color={outcomeOf(k).color === 'success' ? 'success' : 'informative'}>
                          {outcomeOf(k).label} · {n}
                        </Badge>
                      ))}
                  </div>
                </>
              )}
              <div className={s.tableWrap}>
                <Table size="small" aria-label="Tasks in the selected run">
                  <TableHeader>
                    <TableRow>
                      <TableHeaderCell>Task</TableHeaderCell>
                      <TableHeaderCell style={{ width: 150 }}>Result</TableHeaderCell>
                      <TableHeaderCell style={{ width: 70 }}>Steps</TableHeaderCell>
                      <TableHeaderCell>What happened</TableHeaderCell>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {detail.rows.map((r) => {
                      const t = taskName(r.variant);
                      return (
                        <TableRow key={r.variant}>
                          <TableCell>
                            <div className={styles.taskName}>
                              <Text size={200}>{t.name}</Text>
                              {t.axes && <Caption1 className={s.sub}>{t.axes}</Caption1>}
                            </div>
                          </TableCell>
                          <TableCell>
                            <OutcomeBadge outcome={r.outcome} />
                          </TableCell>
                          <TableCell className={styles.num}>{r.calls}</TableCell>
                          <TableCell>
                            <Caption1 className={styles.detail} title={[r.detail, r.final && `Reply: ${r.final}`].filter(Boolean).join('\n\n')}>
                              {r.outcome === 'success' ? r.final || r.detail : r.detail}
                            </Caption1>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>
            </>
          )}
        </Section>
      )}
    </>
  );
}
