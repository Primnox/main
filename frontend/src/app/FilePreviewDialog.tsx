import { useEffect, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Dialog,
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
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxChevronLeft, PnxChevronRight, PnxDismiss, PnxDownload, PnxHistory } from '@primnox/ui';
import { API, api, type AssetVersions } from '../lib/crs';
import { assetLinkProps, useAssetUrl } from '../lib/assetUrl';
import { ResizeHandle, usePaneWidth } from './ResizeHandle';

export interface PreviewTarget {
  id: string;
  name: string;
}

const useStyles = makeStyles({
  surface: { width: 'min(960px, 92vw)', maxWidth: 'none' },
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
  body: { height: '72vh', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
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
  bullet: { paddingLeft: tokens.spacingHorizontalL },
  slide: {
    padding: tokens.spacingHorizontalM,
    marginBottom: tokens.spacingVerticalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
  },
  slideImage: { maxWidth: '240px', borderRadius: tokens.borderRadiusMedium },
  center: { display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', gap: tokens.spacingHorizontalS },
});

type Sheet = { name: string; header: string[]; rows: string[][]; total_rows: number; truncated: boolean };

function SheetView({ sheet }: { sheet: Sheet }) {
  const styles = useStyles();
  return (
    <>
      <Table size="small">
        {sheet.header?.length > 0 && (
          <TableHeader>
            <TableRow>
              {sheet.header.map((h, i) => (
                <TableHeaderCell key={i}>{h}</TableHeaderCell>
              ))}
            </TableRow>
          </TableHeader>
        )}
        <TableBody>
          {sheet.rows.map((row, r) => (
            <TableRow key={r}>
              {row.map((cell, c) => (
                <TableCell key={c}>{cell}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {sheet.truncated && (
        <Caption1 className={styles.note}>
          Showing {sheet.rows.length} of {sheet.total_rows} rows.
        </Caption1>
      )}
    </>
  );
}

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
  onClose,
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
  const ring = siblings && onNavigate ? siblings.filter((f, i) => siblings.findIndex((g) => g.id === f.id) === i) : [];
  const at = target ? ring.findIndex((f) => f.id === target.id) : -1;
  const canMove = at >= 0 && ring.length > 1;
  const move = (step: -1 | 1) => {
    const next = ring[at + step];
    if (canMove && next) onNavigate!(next);
  };
  const [preview, setPreview] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [sheet, setSheet] = useState(0);
  const [actualSize, setActualSize] = useState(false);
  const [zoomable, setZoomable] = useState(false);
  const [versions, setVersions] = useState<AssetVersions | null>(null);
  const [versionNote, setVersionNote] = useState<string | null>(null);

  useEffect(() => {
    if (!target) return;
    let live = true;
    setPreview(null);
    setError(null);
    setSheet(0);
    setActualSize(false);
    setZoomable(false);
    setVersions(null);
    setVersionNote(null);
    api
      .preview(target.id)
      .then((p) => live && setPreview(p))
      .catch((e: Error) => live && setError(e.message));
    // Empty for anything never regenerated, which is most files.
    api
      .assetVersions(target.id)
      .then((v) => live && setVersions(v))
      .catch(() => live && setVersions(null));
    return () => {
      live = false;
    };
  }, [target?.id]);

  // Before the early return: a hook runs on every render.
  const shownSrc = useAssetUrl(target?.id, true);
  if (!target) return null;
  const inlineSrc = shownSrc ?? '';

  let content: React.ReactNode;
  if (error) {
    content = (
      <MessageBar intent="error" layout="multiline">
        <MessageBarBody>Could not load a preview: {error}</MessageBarBody>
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
    content = <iframe src={inlineSrc} title={target.name} className={styles.frame} />;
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
  } else if (preview.kind === 'text' || preview.kind === 'web') {
    content = (
      <pre className={styles.pre}>
        {preview.text}
        {preview.truncated ? '\n\n… truncated' : ''}
      </pre>
    );
  } else if (preview.kind === 'sheets' && preview.sheets?.length) {
    const sheets: Sheet[] = preview.sheets;
    content = (
      <>
        {sheets.length > 1 && (
          <TabList size="small" selectedValue={sheet} onTabSelect={(_, d) => setSheet(d.value as number)}>
            {sheets.map((s, i) => (
              <Tab key={`${s.name}-${i}`} value={i}>
                {s.name}
              </Tab>
            ))}
          </TabList>
        )}
        <SheetView sheet={sheets[Math.min(sheet, sheets.length - 1)]} />
      </>
    );
  } else if (preview.kind === 'document') {
    content = (
      <article className={styles.article}>
        {preview.blocks.length === 0 && <Body1 className={styles.note}>This document has no text in it.</Body1>}
        {preview.blocks.map((b: any, i: number) =>
          b.type === 'heading' ? (
            <Subtitle2 key={i}>{b.text}</Subtitle2>
          ) : b.type === 'bullet' ? (
            <Body1 key={i} className={styles.bullet}>
              • {b.text}
            </Body1>
          ) : b.type === 'table' ? (
            <SheetView
              key={i}
              sheet={{ name: '', header: b.rows[0] ?? [], rows: b.rows.slice(1), total_rows: b.rows.length - 1, truncated: false }}
            />
          ) : (
            <Body1 key={i}>{b.text}</Body1>
          ),
        )}
      </article>
    );
  } else if (preview.kind === 'slides') {
    /* The deck's positioned layout needs the old CRT stylesheet; this reads
       the same slides as an outline — each slide's text in order, its
       pictures beside it — which is what someone checking a generated deck
       is actually reading for. */
    content =
      preview.slides.length === 0 ? (
        <Body1 className={styles.note}>This deck has no slides.</Body1>
      ) : (
        preview.slides.map((slide: any) => (
          <section key={slide.index} className={styles.slide}>
            <Caption1 className={styles.note}>Slide {slide.index}</Caption1>
            {slide.shapes
              .filter((s: any) => s.type !== 'image' && s.text)
              .map((s: any, i: number) =>
                s.title ? <Subtitle2 key={i}>{s.text}</Subtitle2> : <Body1 key={i}>{s.text}</Body1>,
              )}
            {slide.shapes
              .filter((s: any) => s.type === 'image' && s.ref)
              .map((s: any, i: number) => (
                <img
                  key={`img-${i}`}
                  src={`${API}/assets/${target.id}/slide-image/${s.ref}`}
                  alt={s.alt || ''}
                  className={styles.slideImage}
                />
              ))}
          </section>
        ))
      );
  } else {
    content = (
      <div className={styles.center}>
        <Body1>
          {preview.kind === 'missing'
            ? 'The stored file is gone.'
            : preview.kind === 'unreadable'
              ? `This file could not be read${preview.error ? `: ${preview.error}` : '.'}`
              : 'No built-in viewer for this format. Download it to open it elsewhere.'}
        </Body1>
      </div>
    );
  }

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
          <Button
            appearance="subtle"
            size="small"
            icon={<PnxDownload />}
            as="a"
            {...assetLinkProps(target.id, target.name)}
            aria-label={`Download ${target.name}`}
          />
          <Button appearance="subtle" size="small" icon={<PnxDismiss />} aria-label="Close" onClick={onClose} />
        </div>
        <div className={styles.dockBody}>{content}</div>
      </aside>
    );
  }

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface
        className={styles.surface}
        onKeyDown={(e) => {
          const step = canMove ? arrowNavigates(e, actualSize) : 0;
          if (!step) return;
          e.preventDefault();
          move(step);
        }}
      >
        <DialogBody className={styles.body}>
          <DialogTitle
            action={
              canMove ? (
                <div className={styles.nav}>
                  <Button
                    appearance="subtle"
                    size="small"
                    icon={<PnxChevronLeft />}
                    aria-label="Previous file"
                    aria-keyshortcuts="ArrowLeft"
                    disabled={at === 0}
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
                    disabled={at === ring.length - 1}
                    onClick={() => move(1)}
                  />
                </div>
              ) : undefined
            }
          >
            <span key={target.id} className="pnx-pop">{target.name}</span>
          </DialogTitle>
          <DialogContent className={styles.content}>{content}</DialogContent>
          <DialogActions>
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
                        disabled={versions.retention !== 'keep' || v.asset_id === versions.head}
                        onClick={async () => {
                          try {
                            await api.revertAsset(target.id, v.version);
                            setVersionNote(`Restored v${v.version} as a new version.`);
                            setVersions(await api.assetVersions(target.id));
                            setPreview(null);
                            setPreview(await api.preview(target.id));
                          } catch (e) {
                            setVersionNote(e instanceof Error ? e.message : 'Could not restore that version.');
                          }
                        }}
                      >
                        v{v.version}
                        {v.summary ? ` · ${v.summary}` : ''}
                        {v.asset_id === versions.head ? ' (current)' : ''}
                      </MenuItem>
                    ))}
                  </MenuList>
                </MenuPopover>
              </Menu>
            )}
            <Button
              appearance="primary"
              icon={<PnxDownload />}
              as="a"
              {...assetLinkProps(target.id, target.name)}
            >
              Download
            </Button>
            <Button appearance="secondary" onClick={onClose}>
              Close
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
