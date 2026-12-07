import { useCallback, useEffect, useState } from 'react';
import {
  Body1Strong,
  Button,
  Caption1,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  Tab,
  TabList,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  ArrowDownloadRegular,
  ArrowCounterclockwiseRegular,
  CheckmarkRegular,
  ChevronLeftRegular,
  ChevronRightRegular,
  CopyRegular,
  DismissRegular,
} from '@fluentui/react-icons';
import { ArtifactFrame, CardLinesSkeleton, svgDataUrl } from '@primnox/ui';
import { api, errorText, type ArtifactFull } from '../lib/crs';
import { CodeBlock } from './CodeBlock';
import { DiagramBlock } from './DiagramBlock';
import { MarkdownMessage } from './MarkdownMessage';
import { ACCENT, kindIcon, kindLabel, saveArtifact } from './artifactMeta';
import { ResizeHandle, usePaneWidth } from './ResizeHandle';

const useStyles = makeStyles({
  root: {
    flex: 'none',
    display: 'flex',
    flexDirection: 'column',
    minWidth: 0,
    maxWidth: '100%',
    backgroundColor: tokens.colorNeutralBackground2,
    position: 'relative',
  },
  /* Beside the chat it floats like the rail: its own card, inset from the
     window, rather than a strip ruled off the page. */
  floating: {
    margin: '8px 8px 8px 0',
    borderRadius: '18px',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.055))',
    overflow: 'hidden',
    boxShadow: 'var(--pnx-lit)',
  },
  header: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalXS}`,
  },
  headerIcon: { color: ACCENT, fontSize: '18px', display: 'grid', flex: 'none' },
  title: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    padding: `0 ${tokens.spacingHorizontalS}`,
    flexWrap: 'wrap',
  },
  grow: { flex: 1 },
  versions: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXXS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  versionLabel: { minWidth: '92px', textAlign: 'center', fontVariantNumeric: 'tabular-nums' },
  body: { flex: 1, minHeight: 0, overflow: 'auto', display: 'flex', flexDirection: 'column' },
  inner: { flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' },
  text: { padding: tokens.spacingHorizontalM },
  image: { maxWidth: '100%', height: 'auto', display: 'block', margin: '0 auto' },
  imageWrap: { padding: tokens.spacingHorizontalL, backgroundColor: '#fff', flex: 1 },
  source: {
    margin: 0,
    padding: tokens.spacingHorizontalM,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
    flex: 1,
    ':focus-visible': { outline: `2px solid ${ACCENT}`, outlineOffset: '-2px' },
  },
  wrapPad: { padding: `0 ${tokens.spacingHorizontalM}` },
  status: { padding: tokens.spacingHorizontalM },
  hint: { color: tokens.colorNeutralForeground3 },
});

type View = 'preview' | 'source';

/* The artifact, opened beside the chat.
 *
 * What it shows depends on what it is, and every route is a closed room:
 *   html      a sandboxed frame with a CSP that blocks all network, so it
 *             works offline and cannot reach out (ArtifactFrame)
 *   svg       an <img>, which runs no script and fetches nothing it references
 *   markdown  MarkdownMessage, the same renderer a reply uses
 *   mermaid   DiagramBlock (Mermaid's strict security level)
 *   code      CodeBlock
 * Source is the raw text for all of them.
 *
 * `liveVersion` is the newest version the chat has announced. When it moves
 * past what is loaded, the panel re-reads, and follows it if the person was on
 * the latest — but never yanks someone who stepped back to an older version.
 * Restoring copies that version forward as a new one (nothing is lost), so it
 * ends on the new latest.
 */
export function ArtifactPanel({
  id,
  liveVersion,
  onClose,
  onChanged,
  resizable = false,
}: {
  id: string;
  liveVersion?: number;
  onClose: () => void;
  /** After a restore, so the caller can refresh anything that lists artifacts. */
  onChanged?: () => void;
  /** Beside the chat (not floated over it): its left edge can be dragged. */
  resizable?: boolean;
}) {
  const styles = useStyles();
  const pane = usePaneWidth('chat.artifact', 460, 320, 900);
  const [art, setArt] = useState<ArtifactFull | null>(null);
  const [viewing, setViewing] = useState<number | null>(null); // null = follow the latest
  const [view, setView] = useState<View>('preview');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [reload, setReload] = useState(0);

  // A different artifact starts clean.
  useEffect(() => {
    setArt(null);
    setViewing(null);
    setView('preview');
    setError(null);
  }, [id]);

  useEffect(() => {
    let live = true;
    api
      .artifact(id, viewing ?? undefined)
      .then((a) => {
        if (!live) return;
        setArt(a);
        setError(null);
      })
      .catch((e) => {
        if (live) setError(errorText(e, 'Could not open this artifact.'));
      });
    return () => {
      live = false;
    };
  }, [id, viewing, liveVersion, reload]);

  const loaded = art && art.id === id ? art : null;
  const latest = loaded?.current_version ?? 1;
  const shown = loaded?.version ?? 1;
  const atLatest = shown === latest;

  const go = useCallback(
    (v: number) => {
      if (v < 1 || v > latest) return;
      setViewing(v === latest ? null : v);
    },
    [latest],
  );

  const restore = async () => {
    if (!loaded) return;
    setBusy(true);
    setError(null);
    try {
      await api.restoreArtifact(id, shown);
      setViewing(null);
      setReload((n) => n + 1);
      onChanged?.();
    } catch (e) {
      setError(errorText(e, 'Could not restore that version.'));
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    if (!loaded) return;
    try {
      await navigator.clipboard.writeText(loaded.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setError('Could not copy. Your browser refused clipboard access.');
    }
  };

  const content = loaded?.content ?? '';

  return (
    <aside
      className={mergeClasses(styles.root, resizable && styles.floating)}
      aria-label={loaded ? `Artifact: ${loaded.title}` : 'Artifact'}
      style={resizable ? { width: pane.width, maxWidth: '60%' } : { width: '100%' }}
      onKeyDown={(e) => {
        if (e.key === 'Escape' && !e.defaultPrevented && !(e.target as HTMLElement).closest('[role="dialog"]')) onClose();
      }}
    >
      {resizable && <ResizeHandle pane={pane} edge="left" label="Resize artifact panel" />}
      <div className={styles.header}>
        <span className={styles.headerIcon} aria-hidden="true">
          {kindIcon(loaded?.kind ?? '')}
        </span>
        <Body1Strong className={styles.title} title={loaded?.title}>
          {loaded ? loaded.title : 'Artifact'}
        </Body1Strong>
        {loaded && <Caption1 className={styles.hint}>{kindLabel(loaded.kind, loaded.language)}</Caption1>}
        <Button appearance="subtle" size="small" icon={<DismissRegular />} onClick={onClose} aria-label="Close artifact" />
      </div>

      {error && (
        <MessageBar intent="error" layout="multiline" role="alert">
          <MessageBarBody>{error}</MessageBarBody>
          {!loaded && (
            <MessageBarActions>
              <Button size="small" onClick={() => setReload((n) => n + 1)}>
                Try again
              </Button>
            </MessageBarActions>
          )}
        </MessageBar>
      )}

      {!loaded ? (
        !error && (
          <div className={styles.status}>
            <CardLinesSkeleton label="Opening the artifact…" lines={4} />
          </div>
        )
      ) : (
        <>
          <div className={styles.bar}>
            <TabList
              size="small"
              selectedValue={view}
              onTabSelect={(_, d) => setView(d.value as View)}
              aria-label="View as"
            >
              <Tab value="preview">Preview</Tab>
              <Tab value="source">Source</Tab>
            </TabList>
            <span className={styles.grow} />
            <Tooltip content={copied ? 'Copied' : 'Copy the source'} relationship="label">
              <Button
                appearance="subtle"
                size="small"
                icon={copied ? <CheckmarkRegular className="pnx-pop" /> : <CopyRegular />}
                onClick={copy}
                aria-label={copied ? 'Copied' : 'Copy'}
              />
            </Tooltip>
            <Tooltip content="Download" relationship="label">
              <Button
                appearance="subtle"
                size="small"
                icon={<ArrowDownloadRegular />}
                onClick={() => saveArtifact(loaded.title, loaded.kind, loaded.language, loaded.content)}
                aria-label="Download"
              />
            </Tooltip>
          </div>

          {latest > 1 && (
          <div className={styles.versions} role="group" aria-label="Versions">
            <Tooltip content="Previous version" relationship="label">
              <Button
                appearance="subtle"
                size="small"
                icon={<ChevronLeftRegular />}
                disabled={shown <= 1 || busy}
                onClick={() => go(shown - 1)}
                aria-label="Previous version"
              />
            </Tooltip>
            <Caption1 className={styles.versionLabel} role="status" aria-live="polite">
              Version {shown} of {latest}
            </Caption1>
            <Tooltip content="Next version" relationship="label">
              <Button
                appearance="subtle"
                size="small"
                icon={<ChevronRightRegular />}
                disabled={atLatest || busy}
                onClick={() => go(shown + 1)}
                aria-label="Next version"
              />
            </Tooltip>
            <span className={styles.grow} />
            {loaded.summary && loaded.summary !== 'created' && <Caption1 className={styles.hint}>{loaded.summary}</Caption1>}
            {!atLatest && (
              <Button
                size="small"
                appearance="primary"
                icon={<ArrowCounterclockwiseRegular />}
                disabled={busy}
                onClick={restore}
              >
                Restore this version
              </Button>
            )}
          </div>
          )}

          <div className={styles.body} key={`${loaded.id}-${shown}-${view}`}>
            <div className={`pnx-reply-in ${styles.inner}`}>
              {view === 'source' ? (
                <pre className={styles.source} tabIndex={0} aria-label={`Source of ${loaded.title}`}>
                  {content}
                </pre>
              ) : loaded.kind === 'html' ? (
                <ArtifactFrame html={content} title={loaded.title} />
              ) : loaded.kind === 'svg' ? (
                <div className={styles.imageWrap}>
                  <img src={svgDataUrl(content)} alt={loaded.title} className={styles.image} />
                </div>
              ) : loaded.kind === 'markdown' ? (
                <div className={styles.text}>
                  <MarkdownMessage text={content} />
                </div>
              ) : loaded.kind === 'mermaid' ? (
                <div className={styles.wrapPad}>
                  <DiagramBlock source={content} />
                </div>
              ) : (
                <div className={styles.wrapPad}>
                  <CodeBlock language={loaded.language ?? ''} code={content} />
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </aside>
  );
}
