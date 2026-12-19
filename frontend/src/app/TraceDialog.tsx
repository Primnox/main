import { useEffect, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Tab,
  TabList,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { GooSpinner } from '@primnox/ui';
import { PnxCopy } from '@primnox/ui';
import { api } from '../lib/crs';
import { failed } from '../lib/notice';

const useStyles = makeStyles({
  surface: { width: 'min(960px, 92vw)', maxWidth: 'none' },
  body: { maxHeight: '76vh', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  content: { overflow: 'auto', flex: 1 },
  pre: {
    margin: 0,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    whiteSpace: 'pre',
  },
  note: { color: tokens.colorNeutralForeground3 },
});

type Trace = { turn_id: string; live?: boolean; entries: unknown[]; timeline: string[] };

/* The replay recorder's record of one turn — what actually happened, in order.
 *
 * The timeline is the one-line-per-step view the backend builds for reading
 * first; the raw entries sit behind a tab for when a line isn't enough. A turn
 * without a trace says why: tracing is off by default, so the useful answer is
 * where to turn it on, not a bare 404.
 */
export function TraceDialog({ turnId, onClose }: { turnId: string | null; onClose: () => void }) {
  const styles = useStyles();
  const [trace, setTrace] = useState<Trace | null>(null);
  const [missing, setMissing] = useState<string | null>(null);
  const [view, setView] = useState<'timeline' | 'raw'>('timeline');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!turnId) return;
    let live = true;
    setTrace(null);
    setMissing(null);
    setView('timeline');
    api
      .trace(turnId)
      .then((t: Trace) => live && setTrace(t))
      .catch((e: Error) => live && setMissing(e.message));
    return () => {
      live = false;
    };
  }, [turnId]);

  // A trace opened mid-turn is a snapshot; keep it current until it stops recording.
  const recording = !!trace?.live;
  useEffect(() => {
    if (!turnId || !recording) return;
    const timer = window.setInterval(() => {
      api
        .trace(turnId)
        .then((t: Trace) => setTrace(t))
        .catch(() => undefined);
    }, 1500);
    return () => window.clearInterval(timer);
  }, [turnId, recording]);

  if (!turnId) return null;
  const text = trace ? (view === 'timeline' ? trace.timeline.join('\n') : JSON.stringify(trace.entries, null, 2)) : '';

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className={styles.surface}>
        <DialogBody className={styles.body}>
          <DialogTitle>
            Turn trace {trace?.live && <Badge appearance="tint" color="informative">still recording</Badge>}
          </DialogTitle>
          <DialogContent className={styles.content}>
            {missing ? (
              <Caption1 className={styles.note}>
                No trace was recorded for this turn. Turn on "Record a trace for every turn" in Settings → Advanced, or use
                "Record trace" on a reply while it is still running.
              </Caption1>
            ) : !trace ? (
              <GooSpinner size="tiny" />
            ) : (
              <>
                <TabList size="small" selectedValue={view} onTabSelect={(_, d) => setView(d.value as 'timeline' | 'raw')}>
                  <Tab value="timeline">Timeline ({trace.timeline.length})</Tab>
                  <Tab value="raw">Raw entries</Tab>
                </TabList>
                <pre className={styles.pre}>{text}</pre>
              </>
            )}
          </DialogContent>
          <DialogActions>
            {trace && (
              <Button
                icon={<PnxCopy />}
                onClick={() =>
                  // It said nothing either way, and a refused copy was an unhandled rejection.
                  navigator.clipboard.writeText(text).then(
                    () => {
                      setCopied(true);
                      window.setTimeout(() => setCopied(false), 1500);
                    },
                    failed('Could not copy the trace.'),
                  )
                }
              >
                {copied ? 'Copied' : 'Copy'}
              </Button>
            )}
            <Button appearance="primary" onClick={onClose}>
              Close
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
