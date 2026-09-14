import { useState } from 'react';
import {
  Button,
  Caption1,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Spinner,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { FlowchartRegular } from '@fluentui/react-icons';
import { api } from '../lib/crs';

const useStyles = makeStyles({
  card: {
    margin: `${tokens.spacingVerticalM} 0`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground3,
    overflow: 'hidden',
  },
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  push: { marginLeft: 'auto' },
  pre: {
    margin: 0,
    padding: tokens.spacingHorizontalM,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    overflowX: 'auto',
  },
  surface: { width: 'min(1100px, 94vw)', maxWidth: 'none' },
  frame: { width: '100%', height: '70vh', border: 0, borderRadius: tokens.borderRadiusMedium },
  note: { color: tokens.colorNeutralForeground3 },
});

/* A mermaid fence in a reply, drawable by the knowledge graph's renderer.
 *
 * The source stays visible; drawing is opt-in, because the renderer only
 * understands flowcharts — a sequence or gantt diagram drawn as a graph would
 * be confidently wrong, so the backend refuses those (422) and this says so
 * instead of drawing something misleading.
 */
export function FlowchartBlock({ source }: { source: string }) {
  const styles = useStyles();
  const [open, setOpen] = useState(false);
  const [html, setHtml] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(false);

  const draw = async () => {
    if (html) {
      setOpen(true);
      return;
    }
    setLoading(true);
    try {
      setHtml(await api.flowchartHtml(source));
      setOpen(true);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={styles.card}>
      <div className={styles.bar}>
        <FlowchartRegular />
        <Caption1>mermaid</Caption1>
        <div className={styles.push}>
          {failed ? (
            <Caption1 className={styles.note}>Not a flowchart this can draw</Caption1>
          ) : (
            <Button size="small" appearance="subtle" onClick={draw} disabled={loading} icon={loading ? <Spinner size="extra-tiny" /> : undefined}>
              View as graph
            </Button>
          )}
        </div>
      </div>
      <pre className={styles.pre}>
        <code>{source}</code>
      </pre>
      <Dialog open={open} onOpenChange={(_, d) => setOpen(d.open)}>
        <DialogSurface className={styles.surface}>
          <DialogBody>
            <DialogTitle>Flowchart</DialogTitle>
            <DialogContent>
              {/* srcDoc, not a URL: the diagram is a POST body, and a sandboxed
                  frame keeps the renderer's scripts away from the app. */}
              {html && <iframe title="Flowchart" srcDoc={html} sandbox="allow-scripts" className={styles.frame} />}
            </DialogContent>
            <DialogActions>
              <Button appearance="primary" onClick={() => setOpen(false)}>
                Close
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}
