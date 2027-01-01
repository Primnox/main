import { useEffect, useId, useImperativeHandle, useRef, useState, type RefObject } from 'react';
import {
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  ToggleButton,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { useSaveAsArtifact } from './saveAsArtifact';
import { GooSpinner, PnxBookmark20, PnxBranch20, PnxCheck20, PnxCode20, PnxCopy20, PnxDownload20, PnxExpand20, PnxImage20, PnxOrganization20, useThemeMode } from '@primnox/ui';
import { api } from '../lib/crs';
import { saveArtifact, saveBlob } from './artifactMeta';
import { asFile, behind, drawDiagram } from '../lib/diagram';
import { svgToPng } from '../lib/svgImage';
import { failed as sayFailed } from '../lib/notice';

const useStyles = makeStyles({
  card: {
    margin: `${tokens.spacingVerticalM} 0`,
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
    overflow: 'hidden',
  },
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS} ${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
  },
  title: { fontWeight: tokens.fontWeightSemibold },
  push: { marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS },
  canvas: {
    margin: `0 ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}`,
    padding: tokens.spacingHorizontalL,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    display: 'flex',
    justifyContent: 'center',
    overflowX: 'auto',
    minHeight: '96px',
    alignItems: 'center',
    '& svg': { maxWidth: '100%', height: 'auto' },
  },
  // Scrolled, not shrunk: a tall one made to fit was too small to read.
  canvasLarge: { minHeight: '60vh', maxHeight: '74vh', overflow: 'auto', alignItems: 'flex-start', '& svg': { maxWidth: '100%', height: 'auto' } },
  pre: {
    margin: `0 ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}`,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground3,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    overflowX: 'auto',
  },
  note: { color: tokens.colorNeutralForeground3, padding: `0 ${tokens.spacingHorizontalM} ${tokens.spacingVerticalS}`, display: 'block' },
  surface: { width: 'min(1200px, 94vw)', maxWidth: 'none' },
  bare: { width: '100%', height: '100%', minHeight: 0, display: 'grid', placeItems: 'center' },
  // To the panel's width or height, whichever is reached first. Mermaid's own max-width, its natural size, keeps a small one small.
  bareDrawing: { width: '100%', height: '100%', minHeight: 0, display: 'grid', placeItems: 'center', '& svg': { width: '100%', height: '100%', minHeight: 0 } },
  frame: { width: '100%', height: '70vh', border: 0, borderRadius: tokens.borderRadiusMedium },
});

type RenderState = { status: 'drawing' } | { status: 'drawn'; svg: string } | { status: 'failed'; message: string };

/* A mermaid fence in a reply, drawn where it appears — as the reference's
 * Diagram card does — rather than left as source behind a button.
 *
 * Drawn by Mermaid itself, so every diagram type it knows (flowchart,
 * sequence, class, state, gantt, pie, mindmap…) renders, not only the
 * flowcharts the knowledge-graph viewer can parse. securityLevel "strict"
 * because the source is model output: labels are escaped, no scripts or
 * click handlers survive into the SVG.
 *
 * While the reply is still streaming, the fence is usually unfinished, so a
 * parse failure then is expected and shows "Drawing…" instead of an error.
 * Source is one toggle away, and a diagram that won't parse falls back to it
 * with the reason.
 */
export type DiagramHandle = { explore: () => void };

/* `bare`: the drawing alone, as large as what it is in, for an artifact's panel: that has a name, zoom, code and Share of its own, and in
 * a card inside it a diagram was a third of its size. */
export function DiagramBlock({ source, streaming = false, bare = false, handle }: { source: string; streaming?: boolean; bare?: boolean; handle?: RefObject<DiagramHandle | null> }) {
  const styles = useStyles();
  const reactId = useId().replace(/[^a-zA-Z0-9]/g, '');
  const cardRef = useRef<HTMLDivElement>(null);
  const counter = useRef(0);
  const { effectiveMode } = useThemeMode();
  const [state, setState] = useState<RenderState>({ status: 'drawing' });
  const saveAs = useSaveAsArtifact();
  const [savingAs, setSavingAs] = useState(false);
  const [savedNote, setSavedNote] = useState<string | null>(null);
  const [showCode, setShowCode] = useState(false);
  const [copied, setCopied] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [graphHtml, setGraphHtml] = useState<string | null>(null);
  const [graphOpen, setGraphOpen] = useState(false);
  const [graphUnavailable, setGraphUnavailable] = useState(false);

  useEffect(() => {
    let live = true;
    // Debounced so a streaming fence isn't re-parsed on every token.
    const handle = window.setTimeout(async () => {
      const el = cardRef.current;
      if (!el) return;
      try {
        counter.current += 1;
        const svg = await drawDiagram(source, el, effectiveMode === 'dark', `diagram-${reactId}-${counter.current}`);
        if (svg === null) {
          if (live) setState(streaming ? { status: 'drawing' } : { status: 'failed', message: "This diagram's syntax isn't something Mermaid can draw." });
          return;
        }
        if (live) setState({ status: 'drawn', svg });
      } catch (e) {
        if (live) setState(streaming ? { status: 'drawing' } : { status: 'failed', message: e instanceof Error ? e.message : String(e) });
      }
    }, streaming ? 400 : 0);
    return () => {
      live = false;
      window.clearTimeout(handle);
    };
  }, [source, streaming, effectiveMode, reactId]);

  const [imageNote, setImageNote] = useState<string | null>(null);
  /* Copy as image; where the window will not let a page write images to the
     clipboard, the same PNG is saved as a file instead. */
  const save = async (format: 'png' | 'svg') => {
    if (state.status !== 'drawn' || !cardRef.current) return;
    try {
      const file = await asFile(state.svg, behind(cardRef.current));
      if (format === 'svg') saveArtifact('Diagram', 'svg', null, file);
      else saveBlob(await svgToPng(file, 'transparent'), 'Diagram.png');
    } catch (e) {
      sayFailed('Could not save the diagram.')(e);
    }
  };
  const copyImage = async () => {
    if (state.status !== 'drawn' || !cardRef.current) return;
    try {
      const png = await svgToPng(await asFile(state.svg, behind(cardRef.current)), 'transparent');
      try {
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': png })]);
        setImageNote('Copied as image');
      } catch {
        saveBlob(png, 'Diagram.png');
        setImageNote('Saved as Diagram.png');
      }
    } catch (e) {
      // It was said in the button's tooltip alone, which is to say nowhere.
      sayFailed('Could not make an image of the diagram.')(e);
      return;
    }
    window.setTimeout(() => setImageNote(null), 2200);
  };

  const copy = async () => {
    // A refused copy was an unhandled rejection, and nothing said it failed.
    try {
      await navigator.clipboard.writeText(source);
    } catch (e) {
      sayFailed('Could not copy the diagram.')(e);
      return;
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };

  /* The knowledge graph's viewer: an explorable, physics-laid-out network of
     the same nodes and edges. Only flowchart-shaped diagrams have a graph to
     explore, so the backend refuses anything else and the action says so. */
  const exploreAsGraph = async () => {
    if (graphHtml) {
      setGraphOpen(true);
      return;
    }
    try {
      setGraphHtml(await api.flowchartHtml(source));
      setGraphOpen(true);
    } catch {
      setGraphUnavailable(true);
    }
  };

  const drawn = state.status === 'drawn' ? state.svg : null;
  const failed = state.status === 'failed';
  useImperativeHandle(handle, () => ({ explore: () => void exploreAsGraph() }));
  const graph = (
    <Dialog open={graphOpen} onOpenChange={(_, d) => setGraphOpen(d.open)}>
      <DialogSurface className={styles.surface}>
        <DialogBody>
          <DialogTitle>Interactive graph</DialogTitle>
          <DialogContent>
            {/* srcDoc, not a URL: the diagram is a POST body, and a sandboxed
                frame keeps the viewer's scripts away from the app. */}
            {graphHtml && <iframe title="Interactive graph" srcDoc={graphHtml} sandbox="allow-scripts" className={styles.frame} />}
          </DialogContent>
          <DialogActions>
            <Button appearance="primary" onClick={() => setGraphOpen(false)}>
              Close
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );

  if (bare && !failed) {
    return (
      <div className={styles.bare} ref={cardRef}>
        {drawn ? <div className={styles.bareDrawing} dangerouslySetInnerHTML={{ __html: drawn }} /> : <GooSpinner size="tiny" label="Drawing…" />}
        {graph}
      </div>
    );
  }

  return (
    <div className={styles.card} ref={cardRef}>
      <div className={styles.bar}>
        <PnxBranch20 />
        <span className={styles.title}>Diagram</span>
        <div className={styles.push}>
          {!failed && (
            <Tooltip content={showCode ? 'Show the diagram' : 'Show the Mermaid source'} relationship="label">
              <ToggleButton size="small" appearance="subtle" icon={<PnxCode20 />} checked={showCode} onClick={() => setShowCode((s) => !s)}>
                Code
              </ToggleButton>
            </Tooltip>
          )}
          <Tooltip content={copied ? 'Copied' : 'Copy the Mermaid source'} relationship="label">
            <Button size="small" appearance="subtle" icon={copied ? <PnxCheck20 className="pnx-pop" /> : <PnxCopy20 />} onClick={copy} />
          </Tooltip>
          {drawn && (
            <Tooltip content={imageNote ?? 'Copy as image'} relationship="label">
              <Button
                size="small"
                appearance="subtle"
                icon={imageNote === 'Copied as image' ? <PnxCheck20 className="pnx-pop" /> : <PnxImage20 />}
                aria-label="Copy diagram as image"
                onClick={copyImage}
              />
            </Tooltip>
          )}
          {drawn && saveAs && (
            <Tooltip content={savedNote ?? 'Save as artifact: keep it, edit it, download it'} relationship="label">
              <Button
                size="small"
                appearance="subtle"
                icon={<PnxBookmark20 />}
                aria-label="Save diagram as artifact"
                disabled={savingAs}
                onClick={async () => {
                  setSavingAs(true);
                  try {
                    const first = source.split('\n').map((l) => l.trim()).find((l) => /^(title|%%)/i.test(l));
                    const title = first?.replace(/^(title|%%)\s*:?\s*/i, '').slice(0, 80) || 'Diagram';
                    await saveAs(title, 'mermaid', source);
                    setSavedNote('Saved as an artifact');
                  } catch (e) {
                    setSavedNote(e instanceof Error ? e.message : 'Could not save it');
                  } finally {
                    setSavingAs(false);
                  }
                }}
              />
            </Tooltip>
          )}
          {drawn && (
            <Menu positioning="below-end">
              <MenuTrigger disableButtonEnhancement>
                <Tooltip content="Download" relationship="label">
                  <Button size="small" appearance="subtle" icon={<PnxDownload20 />} aria-label="Download diagram" />
                </Tooltip>
              </MenuTrigger>
              <MenuPopover>
                <MenuList>
                  <MenuItem icon={<PnxImage20 />} secondaryContent=".png" onClick={() => void save('png')}>
                    Image
                  </MenuItem>
                  <MenuItem icon={<PnxDownload20 />} secondaryContent=".svg" onClick={() => void save('svg')}>
                    Image that stays sharp at any size
                  </MenuItem>
                </MenuList>
              </MenuPopover>
            </Menu>
          )}
          {drawn && (
            <Tooltip content="View larger" relationship="label">
              <Button size="small" appearance="subtle" icon={<PnxExpand20 />} onClick={() => setExpanded(true)} />
            </Tooltip>
          )}
          {!graphUnavailable && drawn && (
            <Tooltip content="Explore as an interactive graph" relationship="label">
              <Button size="small" appearance="subtle" icon={<PnxOrganization20 />} onClick={exploreAsGraph} />
            </Tooltip>
          )}
        </div>
      </div>

      {showCode || failed ? (
        <>
          {failed && <Caption1 className={styles.note}>Couldn't draw this diagram: {state.message}</Caption1>}
          <pre className={styles.pre}>
            <code>{source}</code>
          </pre>
        </>
      ) : drawn ? (
        // Mermaid's own sanitised output under securityLevel "strict".
        <div className={styles.canvas} dangerouslySetInnerHTML={{ __html: drawn }} />
      ) : (
        <div className={styles.canvas}>
          <GooSpinner size="tiny" label="Drawing…" />
        </div>
      )}

      <Dialog open={expanded} onOpenChange={(_, d) => setExpanded(d.open)}>
        <DialogSurface className={styles.surface}>
          <DialogBody>
            <DialogTitle>Diagram</DialogTitle>
            <DialogContent>
              {drawn && <div className={mergeClasses(styles.canvas, styles.canvasLarge)} dangerouslySetInnerHTML={{ __html: drawn }} />}
            </DialogContent>
            <DialogActions>
              <Button appearance="primary" onClick={() => setExpanded(false)}>
                Close
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>

      {graph}
    </div>
  );
}
