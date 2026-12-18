import { useEffect, useRef, useState } from 'react';
import { Button, makeStyles, mergeClasses, shorthands, tokens, Tooltip } from '@fluentui/react-components';
import { PnxChevronRight12, PnxDismiss12, PnxGlobe16, PnxRecordStop16 } from '@primnox/ui';
import { codeError } from './errors';
import { api, type BackgroundJob } from '../../lib/crs';
import { fmtElapsed } from './nowDoing';

/* Commands Code left running (code_run with background: a dev server, a
 * watcher), above the composer: what it is, its address, how long it has run,
 * and Stop. Claude Code and Codex keep these in a list you can check on; here
 * it stays in view so nothing runs unseen. A row opens to its last lines.
 *
 * Polls while something runs; `poke` changes when a step lands, so a command
 * started or stopped by the model shows at once. */

const useStyles = makeStyles({
  bar: { display: 'flex', flexDirection: 'column', gap: '4px', maxWidth: '840px', margin: '0 auto 8px' },
  row: {
    display: 'flex',
    flexDirection: 'column',
    ...shorthands.border('1px', 'solid', tokens.colorNeutralStroke2),
    borderRadius: '12px',
    backgroundColor: tokens.colorNeutralBackground2,
    animationName: { from: { opacity: 0, transform: 'translateY(4px)' }, to: { opacity: 1, transform: 'none' } },
    animationDuration: '220ms',
    animationTimingFunction: 'var(--pnx-ease-out, ease-out)',
    overflow: 'hidden',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  head: { display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 4px 4px 10px', minHeight: '32px' },
  toggle: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    flex: 1,
    minWidth: 0,
    background: 'none',
    ...shorthands.border('0'),
    padding: 0,
    color: tokens.colorNeutralForeground1,
    font: 'inherit',
    fontSize: tokens.fontSizeBase200,
    cursor: 'pointer',
    textAlign: 'left',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px', borderRadius: '4px' },
  },
  dot: {
    width: '8px',
    height: '8px',
    borderRadius: '50%',
    flex: 'none',
    backgroundColor: tokens.colorNeutralForeground4,
  },
  dotLive: {
    backgroundColor: 'var(--pnx-main, #8e95e1)',
    boxShadow: '0 0 0 0 var(--pnx-main, #8e95e1)',
    animationName: {
      '0%': { boxShadow: '0 0 0 0 color-mix(in srgb, var(--pnx-main, #8e95e1) 60%, transparent)' },
      '70%': { boxShadow: '0 0 0 6px transparent' },
      '100%': { boxShadow: '0 0 0 0 transparent' },
    },
    animationDuration: '1.8s',
    animationIterationCount: 'infinite',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  dotFailed: { backgroundColor: tokens.colorPaletteRedForeground1 },
  label: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 },
  cmd: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase100 },
  meta: { color: tokens.colorNeutralForeground3, flex: 'none', fontVariantNumeric: 'tabular-nums' },
  chevron: {
    flex: 'none',
    color: tokens.colorNeutralForeground3,
    display: 'inline-flex',
    transitionProperty: 'transform',
    transitionDuration: '200ms',
    transitionTimingFunction: 'var(--pnx-ease-out, ease-out)',
  },
  chevronOpen: { transform: 'rotate(90deg)' },
  url: { flex: 'none', fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase100 },
  fold: {
    display: 'grid',
    gridTemplateRows: '0fr',
    transitionProperty: 'grid-template-rows',
    transitionDuration: '220ms',
    transitionTimingFunction: 'var(--pnx-ease-out, ease-out)',
    '@media (prefers-reduced-motion: reduce)': { transitionDuration: '0ms' },
  },
  foldOpen: { gridTemplateRows: '1fr' },
  tail: {
    overflow: 'hidden',
    minHeight: 0,
    margin: 0,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase100,
    lineHeight: '16px',
    color: tokens.colorNeutralForeground2,
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
  },
  tailInner: { padding: '2px 12px 8px 26px' },
});

export function BackgroundBar({
  sessionId,
  poke,
  onOpen,
}: {
  sessionId: string;
  poke: string;
  onOpen: (url: string) => void;
}) {
  const s = useStyles();
  const [jobs, setJobs] = useState<BackgroundJob[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [failedStop, setFailedStop] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now() / 1000);
  const alive = useRef(true);

  const load = () =>
    api
      .codeBackground(sessionId)
      .then((r) => alive.current && setJobs(r.jobs))
      .catch(() => undefined);

  useEffect(() => {
    alive.current = true;
    load();
    return () => {
      alive.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, poke]);

  const anyRunning = jobs.some((j) => j.running);
  useEffect(() => {
    if (!anyRunning) return;
    const tick = setInterval(() => setNow(Date.now() / 1000), 1000);
    const poll = setInterval(load, 3000);
    return () => {
      clearInterval(tick);
      clearInterval(poll);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [anyRunning, sessionId]);

  if (!jobs.length) return null;

  /* A stop that failed only reloaded the list, so a job still running looked
     like the button had not been pressed. It says so now. */
  const act = (j: BackgroundJob) =>
    api
      .codeStopBackground(sessionId, j.id, !j.running)
      .then((r) => {
        setJobs(r.jobs);
        setFailedStop(null);
      })
      .catch((e) => {
        setFailedStop(`Could not ${j.running ? 'stop' : 'remove'} “${j.description || j.command}”. ${codeError(e)}`);
        load();
      });

  return (
    <div className={s.bar} role="region" aria-label="Running in the background">
      {failedStop && (
        <span role="alert" className={s.meta} style={{ padding: '2px 8px' }}>
          {failedStop}
        </span>
      )}
      {jobs.map((j) => {
        const isOpen = open === j.id;
        const secs = Math.max(0, Math.round((j.ended ?? now) - j.started));
        const state = j.running
          ? fmtElapsed(secs)
          : j.stopped
            ? 'stopped'
            : // "exited 1" read as a number, not as a failure.
              (j.exit_code ?? 0) === 0
              ? 'finished'
              : `failed · exit ${j.exit_code}`;
        const failed = !j.running && !j.stopped && (j.exit_code ?? 0) !== 0;
        return (
          <div key={j.id} className={s.row}>
            <div className={s.head}>
              <button
                type="button"
                className={s.toggle}
                aria-expanded={isOpen}
                onClick={() => setOpen(isOpen ? null : j.id)}
                title={j.command}
              >
                <span className={mergeClasses(s.chevron, isOpen && s.chevronOpen)}>
                  <PnxChevronRight12 />
                </span>
                <span className={mergeClasses(s.dot, j.running && s.dotLive, failed && s.dotFailed)} aria-hidden="true" />
                <span className={mergeClasses(s.label, !j.description && s.cmd)}>{j.description || j.command}</span>
                <span className={s.meta}>{state}</span>
              </button>
              {j.url && j.running && (
                <Button size="small" appearance="subtle" icon={<PnxGlobe16 />} className={s.url} onClick={() => onOpen(j.url)}>
                  {j.url.replace(/^https?:\/\//, '').replace(/\/$/, '')}
                </Button>
              )}
              {j.running ? (
                <Button size="small" appearance="subtle" icon={<PnxRecordStop16 />} aria-label={`Stop ${j.description || j.command}`} onClick={() => act(j)}>
                  Stop
                </Button>
              ) : (
                <Tooltip content="Remove from the list" relationship="description">
                  <Button size="small" appearance="subtle" icon={<PnxDismiss12 />} aria-label={`Remove ${j.description || j.command} from the list`} onClick={() => act(j)} />
                </Tooltip>
              )}
            </div>
            <div className={mergeClasses(s.fold, isOpen && s.foldOpen)} aria-hidden={!isOpen}>
              <pre className={s.tail}>
                <div className={s.tailInner}>
                  {`$ ${j.command}\n`}
                  {j.last.length ? j.last.join('\n') : '(no output yet)'}
                </div>
              </pre>
            </div>
          </div>
        );
      })}
    </div>
  );
}
