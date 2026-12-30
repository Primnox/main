import { Suspense, lazy, useEffect, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Menu,
  MenuButton,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  MessageBar,
  MessageBarBody,
  Subtitle2,
  Tab,
  TabList,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { ArtifactFrame, GooSpinner, PnxChevronLeft, PnxChevronRight, PnxDismiss, PnxDownload, PnxEdit, PnxHistory } from '@primnox/ui';
import { api, type AssetVersions } from '../lib/crs';
import { assetLinkProps, forgetPictures, useAssetUrl } from '../lib/assetUrl';
import { MarkdownMessage } from './MarkdownMessage';
import { ResizeHandle, usePaneWidth } from './ResizeHandle';
import { useWindowWidth } from './useWidth';
import { CodeBlock } from './CodeBlock';
import { DocViewer } from './viewer/DocViewer';
import type { Keeper } from './viewer/EditFile';
import { PdfViewer } from './viewer/PdfViewer';
import { SheetViewer, type Sheet } from './viewer/SheetViewer';
import { SlideViewer, type ViewerKeys } from './viewer/SlideViewer';

/* The editor and its formulas are only fetched when a file is edited. */
const EditFile = lazy(() => import('./viewer/EditFile').then((m) => ({ default: m.EditFile })));
const EDITABLE = /\.(docx|docm|dotx|xlsx|xlsm|xltx|pptx|pptm|potx|ppsx|csv|tsv)$/i;

export interface PreviewTarget {
  id: string;
  name: string;
}

const useStyles = makeStyles({
  // Slides, sheets and pages are read here, not glanced at.
  surface: { width: 'min(1180px, 94vw)', maxWidth: 'none', outlineStyle: 'none' },
  /* A phone's whole screen, and Download and Close as two buttons by the name: stacked
     under the file they took a fifth of it. */
  phone: { width: '100vw', height: '100dvh', maxHeight: '100dvh', margin: 0, padding: '10px 12px max(10px, env(safe-area-inset-bottom))', borderRadius: 0, border: 'none', boxSizing: 'border-box' },
  phoneBody: { height: '100%', maxHeight: 'none' },
  phoneTitle: { display: 'flex', alignItems: 'center', gap: '2px', gridColumnEnd: 'span 3', '& > h2, & > span:first-child': { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: tokens.fontSizeBase400 } },
  /* Docked: the same viewer as a panel beside the chat, floating like the
     artifact panel, so a file a reply makes can open without covering it. */
  dock: {
    flex: 'none',
    display: 'flex',
    flexDirection: 'column',
    minWidth: 0,
    maxWidth: '100%',
    position: 'relative',
    backgroundColor: tokens.colorNeutralBackground2,
  },
  dockFloating: {
    margin: '8px 8px 8px 0',
    borderRadius: '16px',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.055))',
    overflow: 'hidden',
    boxShadow: 'var(--pnx-lit)',
  },
  dockHead: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  dockTitle: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  dockBody: { flex: 1, minHeight: 0, overflow: 'auto', padding: tokens.spacingHorizontalM },
  /* Previous / next sit quietly by the title, out of the picture's way. */
  nav: { display: 'flex', alignItems: 'center', gap: '2px', opacity: 0.75, ':hover': { opacity: 1 }, ':focus-within': { opacity: 1 } },
  navCount: { minWidth: '44px', textAlign: 'center', color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  body: { height: '80vh', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  content: { flex: 1, minHeight: 0, overflow: 'auto' },
  frame: { width: '100%', height: '100%', border: 0, backgroundColor: '#fff', borderRadius: tokens.borderRadiusMedium },
  image: { display: 'block', maxWidth: '100%', maxHeight: '100%', margin: '0 auto', objectFit: 'contain' },
  media: { display: 'block', width: '100%', maxHeight: '100%', margin: '0 auto', backgroundColor: '#000', borderRadius: '8px' },
  /* A picture larger than the window opens fitted; a click shows it at its
     own size, scrolled inside the dialog, and another fits it again. */
  zoomBox: { display: 'block', width: '100%', height: '100%', padding: 0, border: 'none', background: 'none', cursor: 'zoom-in' },
  zoomBoxActual: { width: 'auto', height: 'auto', margin: '0 auto', cursor: 'zoom-out' },
  imageActual: { maxWidth: 'none', maxHeight: 'none' },
  pre: {
    margin: 0,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
  },
  note: { color: tokens.colorNeutralForeground3 },
  article: { maxWidth: '680px', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  web: { display: 'flex', flexDirection: 'column', height: '100%', gap: tokens.spacingVerticalS },
  center: { display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', gap: tokens.spacingHorizontalS },
});

/** A version's note in its history, in words. */
const said = (note: string) => note.replace(/^reverted to v(\d+)$/, 'Version $1 put back').replace(/^created$/, 'First version').replace(/^regenerated$/, 'Regenerated');

/** What a page opened from a file starts as: shown, with its code one press away. */
type PageView = 'page' | 'code';

/* Opening a file without leaving the app.
 *
 * The backend's preview layer already parses every format Primnox produces —
 * Word, Excel and PowerPoint by the same libraries that wrote them — and says
 * which kind of preview it built. This renders each kind with Fluent
 * components. PDFs and images go straight to the webview, which already knows
 * them, through the `inline` download URL: the plain one is served as an
 * attachment, which a frame saves to disk instead of showing.
 *
 * Read-only by construction: nothing here writes, and there is no endpoint
 * behind it that could.
 */
/* ←/→ move through the other files (tracker 1.17) unless the key belongs to
   something else: typing, a picture shown at full size (the arrows pan it),
   or a table wide enough to scroll sideways. */
export function arrowNavigates(e: { key: string; altKey: boolean; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean; target: EventTarget | null }, zoomed: boolean): -1 | 1 | 0 {
  if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return 0;
  if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || zoomed) return 0;
  let el = e.target instanceof HTMLElement ? e.target : null;
  if (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) return 0;
  for (; el; el = el.parentElement) {
    if (el.scrollWidth > el.clientWidth + 1 && /(auto|scroll)/.test(getComputedStyle(el).overflowX)) return 0;
  }
  return e.key === 'ArrowLeft' ? -1 : 1;
}

export function FilePreviewDialog({
  target,
  onClose: shutIt,
  siblings,
  onNavigate,
  docked = false,
  resizable = false,
}: {
  target: PreviewTarget | null;
  onClose: () => void;
  /** The files ←/→ move through, in order; the target should be among them. */
  siblings?: PreviewTarget[];
  onNavigate?: (t: PreviewTarget) => void;
  /** Show beside the chat instead of as a dialog over it. */
  docked?: boolean;
  /** Docked beside the chat (not as a narrow-window overlay): it floats and can be resized. */
  resizable?: boolean;
}) {
  const styles = useStyles();
  const pane = usePaneWidth('chat.file', 520, 320, 960);
  const phone = useWindowWidth() < 640;
  const ring = siblings && onNavigate ? siblings.filter((f, i) => siblings.findIndex((g) => g.id === f.id) === i) : [];
  const at = target ? ring.findIndex((f) => f.id === target.id) : -1;
  const canMove = at >= 0 && ring.length > 1;
  /* A file's card in an old message stands for the file, so its newest version opens.
     `turn` goes up when it is saved here: on the web a file keeps its id. */
  const [shown, setShown] = useState<{ of: string; id: string; turn: number } | null>(null);
  const id = target ? (shown?.of === target.id ? shown.id : target.id) : '';
  const [editing, setEditing] = useState(false);
  const keeper = useRef<Keeper>(null);
  /** Leaving keeps what was typed: each save is a version, so nothing is lost by it. */
  const leave = (go: () => void) => {
    if (!editing || !keeper.current) return go();
    void keeper.current.keep().then((ok) => {
      if (!ok) return;
      setEditing(false);
      go();
    });
  };
  const onClose = () => leave(shutIt);
  const move = (step: -1 | 1) => {
    const next = ring[at + step];
    if (canMove && next) leave(() => onNavigate!(next));
  };
  const [preview, setPreview] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [pageView, setPageView] = useState<PageView>('page');
  /* In a deck the arrows turn its slides; the buttons by the name still change file. */
  const deckKeys = useRef<ViewerKeys>(null);
  const turnsSlide = (e: React.KeyboardEvent) => {
    if (editing || preview?.kind !== 'slides' || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return false;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test((e.target as HTMLElement).tagName) || (e.target as HTMLElement).closest('[role="menu"]')) return false;
    return !!deckKeys.current?.key(e.key);
  };
  const [actualSize, setActualSize] = useState(false);
  const [zoomable, setZoomable] = useState(false);
  const [versions, setVersions] = useState<AssetVersions | null>(null);
  const [versionNote, setVersionNote] = useState<string | null>(null);

  useEffect(() => {
    if (!target) return;
    let live = true;
    setPreview(null);
    setError(null);
    setPageView('page');
    setActualSize(false);
    setZoomable(false);
    setVersions(null);
    setVersionNote(null);
    setEditing(false);
    void (async () => {
      // Empty for anything never changed, which is most files.
      const v = await api.assetVersions(target.id).catch(() => null);
      if (!live) return;
      setVersions(v);
      const now = v?.head || target.id;
      setShown({ of: target.id, id: now, turn: 0 });
      const p = await api.preview(now);
      if (live) setPreview(p);
    })().catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [target?.id]);

  /* Opened straight after another closed, the closing one hands focus back to the page
     behind, and neither Esc nor the arrows reached this one. */
  const surface = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (docked || !preview) return undefined;
    const claim = () => {
      const el = surface.current;
      const on = document.activeElement;
      if (!el || (on?.closest('[role="dialog"],[role="menu"]') && !el.contains(on))) return;
      // Onto the file itself: the arrows and Page Down should move through it, and Enter not download it.
      if (!el.contains(on) || on === el || on?.matches('a,button')) (el.querySelector<HTMLElement>('[role="region"],[aria-label^="Slides in"]') ?? el).focus({ preventScroll: true });
    };
    claim();
    const t = setTimeout(() => !surface.current?.contains(document.activeElement) && claim(), 250);
    return () => clearTimeout(t);
  }, [preview, docked]);

  /* What had focus can leave the page (a link on a PDF page scrolled away), and the keys went
     with it: Esc did nothing until something was clicked. */
  const shut = useRef(onClose);
  shut.current = onClose;
  useEffect(() => {
    if (docked || !target) return undefined;
    const lost = (e: KeyboardEvent) => {
      if (document.activeElement !== document.body || !surface.current) return;
      if (e.key === 'Escape') shut.current();
      else surface.current.focus({ preventScroll: true });
    };
    document.addEventListener('keydown', lost);
    return () => document.removeEventListener('keydown', lost);
  }, [docked, !target]); // eslint-disable-line react-hooks/exhaustive-deps

  /** Read the file again: it was saved here, or an older version was put back. */
  const reload = async (now: string, note: string) => {
    forgetPictures();
    setPreview(null);
    setError(null);
    setShown((was) => ({ of: target!.id, id: now, turn: (was?.turn ?? 0) + 1 }));
    setVersionNote(note);
    try {
      setVersions(await api.assetVersions(now).catch(() => null));
      setPreview(await api.preview(now));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'This file couldn’t be read again.');
    }
  };

  // Before the early return: a hook runs on every render.
  const shownSrc = useAssetUrl(target ? id : undefined, true);
  if (!target) return null;
  const inlineSrc = shownSrc ?? '';

  const key = `${id}-${shown?.turn ?? 0}`;
  const canEdit = EDITABLE.test(target.name) && ['sheets', 'document', 'slides'].includes(preview?.kind);
  let content: React.ReactNode;
  if (editing) {
    content = (
      <Suspense fallback={<div className={styles.center}><GooSpinner size="tiny" /></div>}>
        <EditFile
          key={key}
          id={id}
          name={target.name}
          keeper={keeper}
          onDone={(saved) => {
            setEditing(false);
            if (saved) void reload(saved, 'Saved. The version before is in Versions.');
          }}
        />
      </Suspense>
    );
  } else if (error) {
    content = (
      <MessageBar intent="error" layout="multiline">
        <MessageBarBody>{error}</MessageBarBody>
      </MessageBar>
    );
  } else if (!preview || (!shownSrc && ['pdf', 'image', 'video', 'audio'].includes(preview.kind))) {
    content = (
      <div className={styles.center}>
        <GooSpinner size="tiny" />
        <Caption1>Reading…</Caption1>
      </div>
    );
  } else if (preview.kind === 'pdf') {
    content = <PdfViewer key={target.id} url={inlineSrc} name={target.name} fallback={
      // Primnox Web's files are blob: addresses, which no frame may open (index.html's frame-src).
      inlineSrc.startsWith('blob:')
        ? <div className={styles.center}><Caption1>This PDF couldn’t be shown here. Download it to read it.</Caption1></div>
        : <iframe src={inlineSrc} title={target.name} className={styles.frame} />
    } />;
  } else if (preview.kind === 'image') {
    const img = (
      <img
        key={actualSize ? 'actual' : 'fit'}
        src={inlineSrc}
        alt={target.name}
        className={mergeClasses(styles.image, actualSize && styles.imageActual, zoomable && 'pnx-zoom')}
        onLoad={(e) => {
          const el = e.currentTarget;
          if (!actualSize) setZoomable(el.naturalWidth > el.clientWidth + 1 || el.naturalHeight > el.clientHeight + 1);
        }}
      />
    );
    content = zoomable ? (
      <button
        type="button"
        className={mergeClasses(styles.zoomBox, actualSize && styles.zoomBoxActual)}
        aria-pressed={actualSize}
        aria-label={actualSize ? 'Fit the picture to the window' : 'Show the picture at full size'}
        onClick={(e) => {
          // Zoom toward the point clicked: that spot of the picture stays
          // under the pointer at full size, rather than the top-left corner.
          const img = e.currentTarget.querySelector('img');
          const box = e.currentTarget.parentElement;
          if (!actualSize && img && box) {
            const r = img.getBoundingClientRect();
            const b = box.getBoundingClientRect();
            const fx = (e.clientX - r.left) / r.width;
            const fy = (e.clientY - r.top) / r.height;
            requestAnimationFrame(() => {
              box.scrollLeft = fx * img.naturalWidth - (e.clientX - b.left);
              box.scrollTop = fy * img.naturalHeight - (e.clientY - b.top);
            });
          }
          setActualSize((a) => !a);
        }}
      >
        {img}
      </button>
    ) : (
      img
    );
  } else if (preview.kind === 'video') {
    content = (
      <video src={inlineSrc} controls autoPlay playsInline preload="metadata" aria-label={target.name} className={styles.media} />
    );
  } else if (preview.kind === 'audio') {
    content = (
      <div className={styles.center}>
        <audio src={inlineSrc} controls preload="metadata" aria-label={target.name} style={{ width: 'min(520px, 100%)' }} />
      </div>
    );
  } else if (preview.kind === 'web' && !preview.truncated) {
    content = (
      <div className={styles.web}>
        <TabList size="small" selectedValue={pageView} onTabSelect={(_, d) => setPageView(d.value as PageView)} aria-label="View as">
          <Tab value="page">Page</Tab>
          <Tab value="code">Code</Tab>
        </TabList>
        {pageView === 'page' ? (
          // Sealed as an artifact is: the file may have come from anywhere.
          <ArtifactFrame html={preview.text} title={target.name} className={styles.frame} />
        ) : (
          <pre className={styles.pre}>{preview.text}</pre>
        )}
      </div>
    );
  } else if (preview.kind === 'text' && preview.language === 'markdown' && !preview.truncated) {
    content = (
      <article className={styles.article}>
        <MarkdownMessage text={preview.text} />
      </article>
    );
  } else if (preview.kind === 'text' && preview.language && !['text', 'txt', 'log'].includes(preview.language) && !preview.truncated && preview.text.length < 60_000) {
    content = <CodeBlock whole language={preview.language} code={preview.text} />;
  } else if (preview.kind === 'text' || preview.kind === 'web') {
    content = (
      <pre className={styles.pre}>
        {preview.text}
        {preview.truncated ? '\n\n… truncated' : ''}
      </pre>
    );
  } else if (preview.kind === 'sheets' && preview.sheets?.length) {
    content = <SheetViewer key={key} sheets={preview.sheets as Sheet[]} />;
  } else if (preview.kind === 'document') {
    content = <DocViewer key={key} blocks={preview.blocks} assetId={id} cut={preview.cut} />;
  } else if (preview.kind === 'slides') {
    content =
      preview.slides.length === 0 ? (
        <Body1 className={styles.note}>This deck has no slides.</Body1>
      ) : (
        <SlideViewer key={key} deck={preview} assetId={id} name={target.name} keys={deckKeys} />
      );
  } else {
    content = (
      <div className={styles.center}>
        <Body1>
          {preview.kind === 'missing'
            ? 'The stored file is gone.'
            : preview.kind === 'unreadable'
              ? `This file won’t open here. ${preview.reason ?? 'It may be damaged. Download it to open it elsewhere.'}`
              : 'No built-in viewer for this format. Download it to open it elsewhere.'}
        </Body1>
      </div>
    );
  }

  /* Esc closes it from anywhere inside: a menu button in here (Outline) kept the key for
     itself even with its menu shut. An open menu or a search with words in it goes first. */
  const closes = (e: React.KeyboardEvent) => {
    if (e.key !== 'Escape' || e.isPropagationStopped()) return false;
    const el = e.target as HTMLElement;
    return !el.closest('[role="menu"],[aria-expanded="true"]') && !(el instanceof HTMLInputElement && el.value);
  };

  if (docked) {
    return (
      <aside
        className={mergeClasses(styles.dock, resizable && styles.dockFloating)}
        aria-label={`File: ${target.name}`}
        style={resizable ? { width: pane.width, maxWidth: '60%' } : { width: '100%' }}
        onKeyDown={(e) => {
          if (e.key === 'Escape' && !e.defaultPrevented && !(e.target as HTMLElement).closest('[role="dialog"],[role="menu"]')) {
            onClose();
            return;
          }
          if (turnsSlide(e)) {
            e.preventDefault();
            return;
          }
          const step = canMove ? arrowNavigates(e, actualSize) : 0;
          if (!step) return;
          e.preventDefault();
          move(step);
        }}
      >
        {resizable && <ResizeHandle pane={pane} edge="left" label="Resize file panel" />}
        <div className={styles.dockHead}>
          <Subtitle2 key={target.id} className={mergeClasses('pnx-pop', styles.dockTitle)} title={target.name}>
            {target.name}
          </Subtitle2>
          {canEdit && !editing && <Button appearance="subtle" size="small" icon={<PnxEdit />} onClick={() => setEditing(true)}>Edit</Button>}
          {!editing && <Button
            appearance="subtle"
            size="small"
            icon={<PnxDownload />}
            as="a"
            {...assetLinkProps(id, target.name)}
            aria-label={`Download ${target.name}`}
          />}
          <Button appearance="subtle" size="small" icon={<PnxDismiss />} aria-label="Close" onClick={onClose} />
        </div>
        <div className={styles.dockBody}>{content}</div>
      </aside>
    );
  }

  const steps = canMove ? (
      <div className={styles.nav}>
        <Button
          appearance="subtle"
          size="small"
          icon={<PnxChevronLeft />}
          aria-label="Previous file"
          aria-keyshortcuts="ArrowLeft"
          disabledFocusable={at === 0}
          onClick={() => move(-1)}
        />
        <Caption1 aria-live="polite" className={styles.navCount}>
          {at + 1} of {ring.length}
        </Caption1>
        <Button
          appearance="subtle"
          size="small"
          icon={<PnxChevronRight />}
          aria-label="Next file"
          aria-keyshortcuts="ArrowRight"
          disabledFocusable={at === ring.length - 1}
          onClick={() => move(1)}
        />
      </div>
  ) : null;

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface
        ref={surface}
        tabIndex={-1}
        className={mergeClasses(styles.surface, phone && styles.phone, phone && 'pnx-file-full')}
        onKeyDown={(e) => {
          if (closes(e)) {
            onClose();
            return;
          }
          if (turnsSlide(e)) {
            e.preventDefault();
            return;
          }
          const step = canMove ? arrowNavigates(e, actualSize) : 0;
          if (!step) return;
          e.preventDefault();
          move(step);
        }}
      >
        <DialogBody className={mergeClasses(styles.body, phone && styles.phoneBody)}>
          {/* An `action` of its own keeps Fluent from adding a second way to close. */}
          <DialogTitle action={phone ? null : steps}>
            {phone ? (
              <div className={styles.phoneTitle}>
                <span key={target.id} className="pnx-pop">{target.name}</span>
                {steps}
                {canEdit && !editing && <Button appearance="subtle" icon={<PnxEdit />} aria-label={`Edit ${target.name}`} onClick={() => setEditing(true)} />}
                {!editing && <Button appearance="subtle" icon={<PnxDownload />} as="a" {...assetLinkProps(id, target.name)} aria-label={`Download ${target.name}`} />}
                <Button appearance="subtle" icon={<PnxDismiss />} aria-label="Close" onClick={onClose} />
              </div>
            ) : (
              <span key={target.id} className="pnx-pop">{target.name}</span>
            )}
          </DialogTitle>
          <DialogContent className={styles.content}>{content}</DialogContent>
          {!editing && (!phone || versionNote || (versions && versions.versions.length > 1)) && <DialogActions>
            {versionNote && <Caption1>{versionNote}</Caption1>}
            {versions && versions.versions.length > 1 && (
              <Menu>
                <MenuTrigger disableButtonEnhancement>
                  <MenuButton icon={<PnxHistory />}>Versions ({versions.versions.length})</MenuButton>
                </MenuTrigger>
                <MenuPopover>
                  <MenuList>
                    {versions.versions.map((v) => (
                      <MenuItem
                        key={v.version}
                        /* Restore is only offered when the old bytes are kept;
                           under "history" retention the record survives but
                           the file may not. */
                        disabled={versions.retention !== 'keep' || v === versions.versions[versions.versions.length - 1]}
                        onClick={async () => {
                          try {
                            const back = await api.revertAsset(id, v.version);
                            await reload(back?.asset_id ?? id, `Version ${v.version} is back, as a new version.`);
                          } catch (e) {
                            setVersionNote(e instanceof Error ? e.message : 'Could not restore that version.');
                          }
                        }}
                      >
                        Version {v.version}
                        {v.summary ? ` · ${said(v.summary)}` : ''}
                        {v === versions.versions[versions.versions.length - 1] ? ' (now)' : ''}
                      </MenuItem>
                    ))}
                  </MenuList>
                </MenuPopover>
              </Menu>
            )}
            {!phone && canEdit && <Button icon={<PnxEdit />} onClick={() => { setVersionNote(null); setEditing(true); }}>Edit</Button>}
            {!phone && (
              <Button appearance="primary" icon={<PnxDownload />} as="a" {...assetLinkProps(id, target.name)}>
                Download
              </Button>
            )}
            {!phone && <Button appearance="secondary" onClick={onClose}>Close</Button>}
          </DialogActions>}
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
