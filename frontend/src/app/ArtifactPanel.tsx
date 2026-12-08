import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  Body1Strong,
  Button,
  Caption1,
  Input,
  Menu,
  MenuItem,
  MenuItemRadio,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  MessageBarTitle,
  Tab,
  TabList,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  ArrowDownloadRegular,
  ArrowUndoRegular,
  AppsListRegular,
  ArrowCounterclockwiseRegular,
  CheckmarkRegular,
  ChevronDownRegular,
  CopyRegular,
  DismissRegular,
  EditRegular,
  GlobeRegular,
  SendRegular,
  SparkleRegular,
  WrenchRegular,
} from '@fluentui/react-icons';
import { ArtifactFrame, CardLinesSkeleton, svgDataUrl } from '@primnox/ui';
import { api, errorText, type ArtifactFull } from '../lib/crs';
import { CodeBlock } from './CodeBlock';
import { DiagramBlock } from './DiagramBlock';
import { MarkdownMessage } from './MarkdownMessage';
import { ACCENT, downloadName, kindIcon, kindLabel, saveArtifact, saveDocAsPage } from './artifactMeta';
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
  /* One row: how you're looking at it, what it is and which version, and what
     you can do with it. */
  header: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minHeight: '52px',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS} ${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  /* Preview | Code as a two-part switch, not tabs: it changes how the one
     thing below is shown, it doesn't go somewhere else. */
  toggle: {
    flex: 'none',
    padding: '2px',
    borderRadius: '10px',
    backgroundColor: 'color-mix(in srgb, currentColor 7%, transparent)',
    '& .fui-Tab': { minWidth: 0, padding: '3px 10px', borderRadius: '8px' },
    '& .fui-Tab[aria-selected="true"]': { backgroundColor: tokens.colorNeutralBackground1 },
    '& .fui-Tab::after, & .fui-Tab::before': { display: 'none' },
  },
  headerIcon: { color: ACCENT, fontSize: '18px', display: 'grid', flex: 'none' },
  titleWrap: { flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', gap: '2px' },
  title: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  version: { minWidth: 0, flex: 'none', fontVariantNumeric: 'tabular-nums', color: tokens.colorNeutralForeground3 },
  menuKind: { display: 'inline-flex', fontSize: '16px', color: tokens.colorNeutralForeground3 },
  actions: { display: 'flex', alignItems: 'center', gap: '2px', flex: 'none' },
  split: { display: 'flex', alignItems: 'center' },
  splitMain: { borderTopRightRadius: 0, borderBottomRightRadius: 0, minWidth: 0 },
  splitMore: { borderTopLeftRadius: 0, borderBottomLeftRadius: 0, minWidth: '24px', paddingLeft: 0, paddingRight: 0 },
  older: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 9%, transparent)',
    color: tokens.colorNeutralForeground2,
  },
  grow: { flex: 1 },
  body: { flex: 1, minHeight: 0, overflow: 'auto', display: 'flex', flexDirection: 'column', position: 'relative' },
  inner: { flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' },
  /* A document reads as a page: a measured column with room around it. */
  doc: { padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalXXL}`, maxWidth: '720px', width: '100%', boxSizing: 'border-box', margin: '0 auto' },
  image: { maxWidth: '100%', height: 'auto', display: 'block', margin: '0 auto' },
  imageWrap: { padding: tokens.spacingHorizontalL, backgroundColor: '#fff', flex: 1 },
  source: {
    margin: 0,
    padding: tokens.spacingHorizontalL,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
    flex: 1,
    ':focus-visible': { outline: `2px solid ${ACCENT}`, outlineOffset: '-2px' },
  },
  wrapPad: { padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}` },
  status: { padding: tokens.spacingHorizontalM },
  hint: { color: tokens.colorNeutralForeground3 },
  /* The bar over a selection: Edit or Explain that passage. */
  selBar: {
    position: 'absolute',
    zIndex: 5,
    display: 'flex',
    alignItems: 'center',
    gap: '2px',
    padding: '3px',
    borderRadius: '12px',
    backgroundColor: tokens.colorNeutralBackground1,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    boxShadow: 'var(--pnx-lit), 0 12px 32px -8px rgba(0,0,0,.55)',
    transform: 'translate(-50%, calc(-100% - 8px))',
    animationName: { from: { opacity: 0, transform: 'translate(-50%, calc(-100% - 4px))' } },
    animationDuration: '140ms',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  selInput: {
    width: '260px',
    // One quiet field inside the pill: no underline, no focus bar.
    // Fluent's underline field draws its line at higher specificity.
    borderBottomColor: 'transparent !important',
    '::after': { display: 'none' },
  },
});

type View = 'preview' | 'source';
type Selected = { text: string; x: number; y: number };

/* Kinds with something to show besides their text. Code is only ever code,
   so it opens on the code with no switch to flip. */
const RENDERED = new Set(['html', 'svg', 'markdown', 'mermaid']);

/* The artifact, opened beside the chat.
 *
 * What it shows depends on what it is, and every route is a closed room:
 *   html      a sandboxed frame with a CSP that blocks all network, so it
 *             works offline and cannot reach out (ArtifactFrame)
 *   svg       an <img>, which runs no script and fetches nothing it references
 *   markdown  MarkdownMessage, the same renderer a reply uses, set as a page
 *   mermaid   DiagramBlock (Mermaid's strict security level)
 *   code      CodeBlock
 * Code is the raw text for all of them.
 *
 * One header row holds everything: Preview | Code, the title, a version menu,
 * Copy with a menu for Download, and Close. A web page that throws while it
 * runs says so under the header, with "Try fixing", which asks in the chat.
 * Selecting text in a document or in the code offers Edit (type the change)
 * and Explain, both asked in the chat about exactly that passage.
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
  onAsk,
  resizable = false,
  focusToken,
  siblings,
  onSwitch,
}: {
  id: string;
  liveVersion?: number;
  onClose: () => void;
  /** After a restore, so the caller can refresh anything that lists artifacts. */
  onChanged?: () => void;
  /** Ask in the chat: Try fixing, and Edit or Explain on a selection. */
  onAsk?: (text: string) => void;
  /** Beside the chat (not floated over it): its left edge can be dragged. */
  resizable?: boolean;
  /** Changes each time the person opens the panel; focus then moves into it. */
  focusToken?: number;
  /** Every artifact in this chat, to switch between them from the header. */
  siblings?: { id: string; title: string; kind: string; language?: string | null }[];
  onSwitch?: (id: string) => void;
}) {
  const styles = useStyles();
  const pane = usePaneWidth('chat.artifact', 520, 320, 960);
  const [art, setArt] = useState<ArtifactFull | null>(null);
  const [viewing, setViewing] = useState<number | null>(null); // null = follow the latest
  const [view, setView] = useState<View>('preview');
  const [error, setError] = useState<string | null>(null);
  const [runtime, setRuntime] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [reload, setReload] = useState(0);
  const [sel, setSel] = useState<Selected | null>(null);
  const [editing, setEditing] = useState(false);
  const [request, setRequest] = useState('');
  const bodyRef = useRef<HTMLDivElement>(null);
  const headerRef = useRef<HTMLDivElement>(null);
  const docRef = useRef<HTMLDivElement>(null);
  const barRef = useRef<HTMLDivElement>(null);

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

  // Opened by the person: focus moves to the panel's header, as it does in
  // Claude. Once per opening, and only once the header has its controls.
  const focusedFor = useRef(0);
  useEffect(() => {
    if (!focusToken || focusedFor.current === focusToken || !loaded) return;
    focusedFor.current = focusToken;
    headerRef.current?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"], button')?.focus();
  }, [focusToken, loaded]);
  const latest = loaded?.current_version ?? 1;
  const shown = loaded?.version ?? 1;
  const atLatest = shown === latest;

  /* A change that arrives while the panel is open says so, with an Undo that
     puts the previous version back (as a new version, so nothing is lost). */
  const [updated, setUpdated] = useState<number | null>(null);
  const seen = useRef<{ id: string; v: number } | null>(null);
  const undoing = useRef(false);
  useEffect(() => {
    if (!loaded) return;
    const was = seen.current;
    seen.current = { id, v: latest };
    if (!was || was.id !== id) {
      setUpdated(null);
      return;
    }
    if (latest > was.v) {
      setUpdated(undoing.current ? null : latest);
      undoing.current = false;
    }
  }, [id, latest, loaded]);
  const showUpdated = updated !== null && updated === latest && atLatest && latest > 1;

  const undo = async () => {
    if (!loaded) return;
    setBusy(true);
    setError(null);
    undoing.current = true;
    try {
      await api.restoreArtifact(id, latest - 1);
      setUpdated(null);
      setViewing(null);
      setReload((n) => n + 1);
      onChanged?.();
    } catch (e) {
      undoing.current = false;
      setError(errorText(e, 'Could not undo that change.'));
    } finally {
      setBusy(false);
    }
  };
  const rendered = !!loaded && RENDERED.has(loaded.kind);
  const showing: View = rendered ? view : 'source';

  // A new page (another artifact, version or view) starts with no errors and
  // no selection.
  useEffect(() => {
    setRuntime([]);
    setSel(null);
    setEditing(false);
  }, [id, shown, showing]);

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

  const onRuntimeError = useCallback((m: string) => {
    setRuntime((list) => (list.includes(m) || list.length >= 5 ? list : [...list, m]));
  }, []);

  /* A selection inside the document or the code, as the passage and where to
     put the bar (relative to the scrolling body). */
  const readSelection = () => {
    if (!onAsk) return;
    const s = window.getSelection();
    const body = bodyRef.current;
    const text = s?.toString().trim() ?? '';
    if (!s || !body || !text || s.rangeCount === 0 || !body.contains(s.anchorNode)) {
      if (!editing) setSel(null);
      return;
    }
    const b = body.getBoundingClientRect();
    const range = s.getRangeAt(0);
    // Some engines give a range no box; centre the bar on the page then.
    const r = typeof range.getBoundingClientRect === 'function' ? range.getBoundingClientRect() : { left: b.left, width: b.width, top: b.top + 48 };
    setSel({ text: text.slice(0, 4000), x: r.left + r.width / 2 - b.left, y: r.top - b.top + body.scrollTop });
    setEditing(false);
    setRequest('');
  };

  // Keep the bar (and the wider edit box) inside the panel, however near an
  // edge the selection is.
  useLayoutEffect(() => {
    const bar = barRef.current;
    const body = bodyRef.current;
    if (!bar || !body || !sel) return;
    const half = bar.offsetWidth / 2;
    const room = body.clientWidth;
    bar.style.left = `${Math.max(half + 8, Math.min(sel.x, room - half - 8))}px`;
  });

  const quoted = (text: string) =>
    showing === 'source' || loaded?.kind !== 'markdown'
      ? '```\n' + text + '\n```'
      : text
          .split('\n')
          .map((l) => `> ${l}`)
          .join('\n');

  const ask = (text: string) => {
    onAsk?.(text);
    setSel(null);
    setEditing(false);
    window.getSelection()?.removeAllRanges();
  };

  const content = loaded?.content ?? '';
  const versionLabel = `v${shown}`;

  return (
    <aside
      className={mergeClasses(styles.root, resizable && styles.floating)}
      aria-label={loaded ? `Artifact panel: ${loaded.title}` : 'Artifact panel'}
      style={resizable ? { width: pane.width, maxWidth: '60%' } : { width: '100%' }}
      onKeyDown={(e) => {
        if (e.key !== 'Escape' || e.defaultPrevented || (e.target as HTMLElement).closest('[role="dialog"],[role="menu"]')) return;
        // Escape steps out one level: first the selection bar, then the panel.
        if (sel) {
          setSel(null);
          setEditing(false);
          return;
        }
        onClose();
      }}
    >
      {resizable && <ResizeHandle pane={pane} edge="left" label="Resize artifact panel" />}
      <div className={styles.header} ref={headerRef}>
        {rendered ? (
          <TabList
            size="small"
            selectedValue={view}
            onTabSelect={(_, d) => setView(d.value as View)}
            aria-label="View as"
            className={styles.toggle}
          >
            <Tab value="preview">Preview</Tab>
            <Tab value="source">Code</Tab>
          </TabList>
        ) : (
          <span className={styles.headerIcon} aria-hidden="true">
            {kindIcon(loaded?.kind ?? '')}
          </span>
        )}
        <span className={styles.titleWrap}>
          <Body1Strong className={styles.title} title={loaded ? `${loaded.title} · ${kindLabel(loaded.kind, loaded.language)}` : undefined}>
            {loaded ? loaded.title : 'Artifact'}
          </Body1Strong>
          {loaded && latest > 1 && (
            <Menu
              checkedValues={{ version: [String(shown)] }}
              onCheckedValueChange={(_, d) => go(Number(d.checkedItems[0]))}
            >
              <MenuTrigger disableButtonEnhancement>
                <Button
                  appearance="subtle"
                  size="small"
                  icon={<ChevronDownRegular />}
                  iconPosition="after"
                  className={styles.version}
                  aria-label={`Version ${shown} of ${latest}. Choose a version`}
                >
                  {versionLabel}
                </Button>
              </MenuTrigger>
              <MenuPopover>
                <MenuList>
                  {Array.from({ length: latest }, (_, i) => latest - i).map((v) => (
                    <MenuItemRadio key={v} name="version" value={String(v)} secondaryContent={v === latest ? 'Latest' : undefined}>
                      Version {v}
                    </MenuItemRadio>
                  ))}
                </MenuList>
              </MenuPopover>
            </Menu>
          )}
        </span>
        {loaded && (
          <span className={styles.actions}>
            {siblings && siblings.length > 1 && onSwitch && (
              <Menu positioning="below-end" checkedValues={{ artifact: [id] }} onCheckedValueChange={(_, d) => d.checkedItems[0] !== id && onSwitch(d.checkedItems[0])}>
                <MenuTrigger disableButtonEnhancement>
                  <Tooltip content="Artifacts in this chat" relationship="label">
                    <Button appearance="subtle" size="small" icon={<AppsListRegular />} aria-label={`Artifacts in this chat (${siblings.length})`} />
                  </Tooltip>
                </MenuTrigger>
                <MenuPopover>
                  <MenuList>
                    {siblings.map((a) => (
                      <MenuItemRadio
                        key={a.id}
                        name="artifact"
                        value={a.id}
                        icon={<span className={styles.menuKind}>{kindIcon(a.kind)}</span>}
                        secondaryContent={kindLabel(a.kind, a.language)}
                      >
                        {a.title}
                      </MenuItemRadio>
                    ))}
                  </MenuList>
                </MenuPopover>
              </Menu>
            )}
            <span className={styles.split}>
              <Tooltip content={copied ? 'Copied' : 'Copy'} relationship="label">
                <Button
                  appearance="subtle"
                  size="small"
                  className={styles.splitMain}
                  icon={copied ? <CheckmarkRegular className="pnx-pop" /> : <CopyRegular />}
                  onClick={copy}
                  aria-label={copied ? 'Copied' : 'Copy'}
                />
              </Tooltip>
              <Menu positioning="below-end">
                <MenuTrigger disableButtonEnhancement>
                  <Tooltip content="More ways to save" relationship="label">
                    <Button appearance="subtle" size="small" className={styles.splitMore} icon={<ChevronDownRegular />} aria-label="More ways to save" />
                  </Tooltip>
                </MenuTrigger>
                <MenuPopover>
                  <MenuList>
                    <MenuItem icon={<CopyRegular />} onClick={copy}>
                      Copy
                    </MenuItem>
                    <MenuItem
                      icon={<ArrowDownloadRegular />}
                      secondaryContent={downloadName(loaded.title, loaded.kind, loaded.language).replace(/^.*(\.[^.]+)$/, '$1')}
                      onClick={() => saveArtifact(loaded.title, loaded.kind, loaded.language, loaded.content)}
                    >
                      Download
                    </MenuItem>
                    {loaded.kind === 'markdown' && (
                      <MenuItem
                        icon={<GlobeRegular />}
                        secondaryContent=".html"
                        disabled={showing !== 'preview'}
                        onClick={() => docRef.current && saveDocAsPage(loaded.title, docRef.current.innerHTML)}
                      >
                        Download as web page
                      </MenuItem>
                    )}
                  </MenuList>
                </MenuPopover>
              </Menu>
            </span>
          </span>
        )}
        <Tooltip content="Close (Esc)" relationship="label">
          <Button appearance="subtle" size="small" icon={<DismissRegular />} onClick={onClose} aria-label="Close artifact" />
        </Tooltip>
      </div>

      {loaded && !atLatest && (
        <div className={styles.older} role="status">
          <Caption1 className={styles.grow}>
            Version {shown} of {latest}
            {loaded.summary && loaded.summary !== 'created' ? ` · ${loaded.summary}` : ''}
          </Caption1>
          <Button size="small" appearance="primary" icon={<ArrowCounterclockwiseRegular />} disabled={busy} onClick={restore}>
            Restore this version
          </Button>
        </div>
      )}

      {loaded && showUpdated && (
        <div className={styles.older} role="status">
          <Caption1 className={styles.grow}>
            Updated to version {latest}
            {loaded.summary && loaded.summary !== 'created' ? ` · ${loaded.summary}` : ''}
          </Caption1>
          <Button size="small" appearance="subtle" icon={<ArrowUndoRegular />} disabled={busy} onClick={undo}>
            Undo
          </Button>
          <Button size="small" appearance="transparent" icon={<DismissRegular />} aria-label="Dismiss" onClick={() => setUpdated(null)} />
        </div>
      )}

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

      {loaded && runtime.length > 0 && showing === 'preview' && (
        <MessageBar intent="error" layout="multiline" role="alert">
          <MessageBarBody>
            <MessageBarTitle>This page hit an error</MessageBarTitle>
            {runtime[0]}
            {runtime.length > 1 ? ` (and ${runtime.length - 1} more)` : ''}
          </MessageBarBody>
          {onAsk && (
            <MessageBarActions>
              <Button
                size="small"
                icon={<WrenchRegular />}
                onClick={() =>
                  ask(
                    `The artifact "${loaded.title}" (version ${shown}) shows ${runtime.length === 1 ? 'this error' : 'these errors'} when it runs:\n\n` +
                      runtime.map((m) => `- ${m}`).join('\n') +
                      '\n\nPlease fix it.',
                  )
                }
              >
                Try fixing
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
        <div
          className={styles.body}
          key={`${loaded.id}-${shown}-${showing}`}
          ref={bodyRef}
          onMouseUp={readSelection}
          onKeyUp={(e) => e.shiftKey && readSelection()}
          onScroll={() => !editing && sel && setSel(null)}
        >
          <div className={`pnx-reply-in ${styles.inner}`}>
            {showing === 'source' ? (
              loaded.kind === 'code' ? (
                <div className={styles.wrapPad}>
                  <CodeBlock language={loaded.language ?? ''} code={content} />
                </div>
              ) : (
                <pre className={styles.source} tabIndex={0} aria-label={`Code of ${loaded.title}`}>
                  {content}
                </pre>
              )
            ) : loaded.kind === 'html' ? (
              <ArtifactFrame html={content} title={loaded.title} onRuntimeError={onRuntimeError} />
            ) : loaded.kind === 'svg' ? (
              <div className={styles.imageWrap}>
                <img src={svgDataUrl(content)} alt={loaded.title} className={styles.image} />
              </div>
            ) : loaded.kind === 'markdown' ? (
              <div className={styles.doc} ref={docRef}>
                <MarkdownMessage text={content} />
              </div>
            ) : (
              <div className={styles.wrapPad}>
                <DiagramBlock source={content} />
              </div>
            )}
          </div>

          {sel && (
            <div ref={barRef} className={styles.selBar} style={{ left: sel.x, top: sel.y }} role="toolbar" aria-label="Selected text">
              {editing ? (
                <form
                  style={{ display: 'contents' }}
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!request.trim()) return;
                    ask(`In the artifact "${loaded.title}", change this passage:\n\n${quoted(sel.text)}\n\n${request.trim()}`);
                  }}
                >
                  <Input
                    autoFocus
                    size="small"
                    appearance="underline"
                    className={styles.selInput}
                    placeholder="Describe the change…"
                    value={request}
                    onChange={(_, d) => setRequest(d.value)}
                    aria-label="Describe the change to the selected text"
                  />
                  <Button size="small" appearance="primary" type="submit" icon={<SendRegular />} disabled={!request.trim()} aria-label="Send edit" />
                </form>
              ) : (
                <>
                  <Button size="small" appearance="subtle" icon={<EditRegular />} onMouseDown={(e) => e.preventDefault()} onClick={() => setEditing(true)}>
                    Edit
                  </Button>
                  <Button
                    size="small"
                    appearance="subtle"
                    icon={<SparkleRegular />}
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => ask(`Explain this part of the artifact "${loaded.title}":\n\n${quoted(sel.text)}`)}
                  >
                    Explain
                  </Button>
                </>
              )}
            </div>
          )}
        </div>
      )}
    </aside>
  );
}
