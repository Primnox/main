import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ComponentProps } from 'react';
import { diffCounts, lineDiff } from './lineDiff';
import {
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Input,
  Menu,
  MenuDivider,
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
  Textarea,
  ToggleButton,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { PnxFlash, PnxLightbulb, PnxPaintbrush, PnxDocument, PnxSlides, PnxArrowSwap, PnxBug, PnxCheck, PnxChevronDown, PnxCode, PnxDesktop, PnxImage, PnxMinus, PnxAdd, PnxOptions, PnxCollapse, PnxComment, PnxNote, PnxCopy, PnxCursor, PnxDismiss, PnxDownload, PnxEdit, PnxEmoji, PnxExpand, PnxEye, PnxGlobe, PnxHistory, PnxList, PnxPhone,  PnxPrint, PnxRefresh, PnxRefreshBack, PnxSend, PnxTextLines, PnxUndo, PnxUpload, PnxWrench } from '@primnox/ui';
import { createPortal } from 'react-dom';
import { ArtifactFrame, CardLinesSkeleton, StartCheck, mayStart, svgDataUrl, PnxOrganization20, useThemeMode, type FrameHandle, type PickedElement } from '@primnox/ui';
import { api, errorText, type ArtifactFull } from '../lib/crs';
import { CodeBlock } from './CodeBlock';
import { DiagramBlock, type DiagramHandle } from './DiagramBlock';
import { MarkdownMessage } from './MarkdownMessage';
import { SafetyNet, Trouble } from './SafetyNet';
import { ACCENT, codeAsPage, docAsPage, downloadLabel, downloadName, printPage, saveArtifact, saveDocAsPage } from './artifactMeta';
import { ResizeHandle, usePaneWidth } from './ResizeHandle';
import { ArtifactCompare } from './artifact/ArtifactCompare';
import { ArtifactDock } from './artifact/ArtifactDock';
import { ArtifactPoint } from './artifact/ArtifactPoint';
import { ArtifactStage, type StageHandle } from './artifact/ArtifactStage';
import { ArtifactTimeline } from './artifact/ArtifactTimeline';
import { ArtifactTweaks } from './artifact/ArtifactTweaks';
import { Present } from './artifact/PresentDialog';
import { refreshPins, setPinned, usePins } from './data/pinnedArtifacts';
import { useElementWidth } from './useWidth';
import { DataStart, isBlankData } from './workspace/DataStart';
import { DocEditor } from './workspace/DocEditor';
import { SheetEditor } from './workspace/SheetEditor';
import { CanvasEditor } from './workspace/CanvasEditor';
import { DesignEditor, SlidesEditor } from './workspace/SlidesEditor';
import { svgOf } from '../lib/canvas';
import { canvasAsPptx } from '../lib/canvasPptx';
import { artboards, openCanvas } from '../lib/slideLayouts';
import { agreed, brief, carried, changesOf, findPlace, placeOf, refused, stillThere, withChange, type Change, type Picked, type Place, type Remark } from '../lib/remarks';
import { keyHint } from './shortcuts';
import { Remarks } from './workspace/Remarks';
import { useRemarks } from './workspace/useRemarks';
import { asText, readSheet, size } from '../lib/sheetDoc';
import { sheetAsXlsx } from '../lib/sheetXlsx';
import { freshName, fromComputer, type NewFile } from './workspace/newFiles';
import { TabStrip, type TabFile } from './workspace/TabStrip';
import { useTabs } from './workspace/tabs';
import { Dialog } from './Dialog';
import { applyTweaks, extraCss, needsReload, numberStyles, savedTweaks, styleTexts, withoutTweaks, type Tweaks } from '../lib/artifactTweaks';
import { FIX_AFTER, fixMessage } from '../lib/autoFix';
import { readingTime, slidesOf, wordCount } from '../lib/docSlides';
import { canDo, editElement, numberElements, unnumbered, type ElementChange } from '../lib/elementEdit';
import { asFile, behind, drawDiagram } from '../lib/diagram';
import { IS_WEB } from '../lib/platform';
import { svgToPng } from '../lib/svgImage';
import { prefersReducedMotion } from '../lib/motionPrefs';
import { stamp as bringStampDown } from './stamp';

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
  fill: { flex: 1, width: 'auto !important', minHeight: 0 },
  fullScreen: { position: 'fixed', top: 0, right: 0, bottom: 0, left: 0, zIndex: 1000 },
  /* Beside the chat it floats like the rail: its own card, inset from the
     window, rather than a strip ruled off the page. */
  floating: {
    margin: '8px 8px 8px 0',
    borderRadius: '16px',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.055))',
    overflow: 'hidden',
    boxShadow: 'var(--pnx-lit)',
  },
  /* One row: how you're looking at it, what it is and which version, and what
     you can do with it. */
  header: {
    display: 'flex',
    alignItems: 'center',
    gap: '2px',
    minHeight: '48px',
    padding: '0 8px',
    boxSizing: 'border-box',
    flex: 'none',
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  /* Under the tabs: which version, how it is being worked on, and where it can go. */
  second: { flex: 'none', display: 'flex', alignItems: 'center', gap: '4px', minHeight: '44px', padding: '0 8px', boxSizing: 'border-box' },
  caret: { marginInlineStart: '4px', fontSize: '12px' },
  /* On a phone the panel covers the chat and the buttons are finger-sized: all of
     them pushed Close off the edge, with no other way back. These go there (the panel
     already fills the screen, and a change can be asked for in words), and Close is
     held at the edge whatever is left. */
  roomy: { '@media (max-width: 600px)': { display: 'none' } },
  closeButton: {
    '@media (max-width: 600px)': { position: 'sticky', right: 0, flex: 'none', marginLeft: 'auto', zIndex: 1, backgroundColor: tokens.colorNeutralBackground2 },
  },
  /* Preview | Code as a two-part switch, not tabs: it changes how the one
     thing below is shown, it doesn't go somewhere else. */
  toggle: {
    flex: 'none',
    padding: '2px',
    borderRadius: '12px',
    backgroundColor: 'color-mix(in srgb, currentColor 7%, transparent)',
    '& .fui-Tab': { minWidth: 0, padding: '3px 10px', borderRadius: '8px' },
    '& .fui-Tab[aria-selected="true"]': { backgroundColor: tokens.colorNeutralBackground1 },
    '& .fui-Tab::after, & .fui-Tab::before': { display: 'none' },
  },
  version: { minWidth: 0, flex: 'none', fontVariantNumeric: 'tabular-nums', color: tokens.colorNeutralForeground3 },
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
  editor: {
    flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS,
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalXXL}`, maxWidth: '760px', width: '100%',
    boxSizing: 'border-box', margin: '0 auto',
  },
  editorBox: { flex: 1, minHeight: '320px', '& textarea': { fontFamily: tokens.fontFamilyMonospace, fontSize: '13.5px', lineHeight: '1.6', maxHeight: 'none' } },
  muted: { color: tokens.colorNeutralForeground3 },
  editorBar: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  doc: { padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalXXL}`, maxWidth: '720px', width: '100%', boxSizing: 'border-box', margin: '0 auto' },
  image: { maxWidth: '100%', height: 'auto', display: 'block', margin: '0 auto' },
  imageWrap: { padding: tokens.spacingHorizontalL, backgroundColor: '#fff', flex: 1 },
  changes: { display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 },
  changesHead: { display: 'flex', alignItems: 'center', padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS} 0 ${tokens.spacingHorizontalL}`, color: tokens.colorNeutralForeground3 },
  added: { color: tokens.colorPaletteGreenForeground1 },
  removed: { color: tokens.colorPaletteRedForeground1 },
  diffLine: { display: 'block', paddingLeft: '18px', textIndent: '-18px', borderRadius: '4px' },
  diffAdd: { backgroundColor: 'color-mix(in srgb, #3fb950 14%, transparent)' },
  diffDel: { backgroundColor: 'color-mix(in srgb, #f85149 12%, transparent)', color: tokens.colorNeutralForeground3 },
  diffMark: { display: 'inline-block', width: '18px', textIndent: 0, opacity: 0.7 },
  plain: { textDecorationLine: 'none' },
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
  /* A page at the size of a phone or a tablet: the screen it would be on, in the middle. */
  device: { flex: 1, minHeight: 0, display: 'flex', justifyContent: 'center', overflow: 'hidden' },
  deviceOn: { padding: '16px', backgroundColor: tokens.colorNeutralBackground3 },
  screen: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  screenOn: { flex: 'none', borderRadius: '24px', overflow: 'hidden', border: `6px solid ${tokens.colorNeutralStroke1}`, boxShadow: tokens.shadow16, boxSizing: 'content-box' },
  split2: { flex: 1, minHeight: 0, display: 'flex', flexWrap: 'wrap' },
  livePane: { flex: '1 1 380px', minHeight: '260px', minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'auto', borderLeft: `1px solid ${tokens.colorNeutralStroke2}` },
  codeEditor: { maxWidth: 'none', margin: 0, flex: '1 1 380px', width: 'auto', minWidth: 0, padding: tokens.spacingHorizontalM },
  quiet: { color: tokens.colorNeutralForeground3, paddingInline: '6px', fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' },
  deepHeading: { paddingLeft: '16px' },
  deeperHeading: { paddingLeft: '32px' },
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

type View = 'preview' | 'source' | 'changes';
type Mode = 'edit' | 'suggest' | 'view' | 'text';
const MODES: Record<Mode, string> = { edit: 'Editing', suggest: 'Suggesting', view: 'Viewing', text: 'As text' };
type Device = 'full' | 'tablet' | 'phone';
const DEVICES: Record<Device, { label: string; width: number | null }> = {
  full: { label: 'Fill the panel', width: null },
  tablet: { label: 'Tablet', width: 768 },
  phone: { label: 'Phone', width: 390 },
};

const READING_LEVELS = ['Kindergarten', 'Middle school', 'High school', 'College', 'Graduate school'];
const PORT_TARGETS = ['JavaScript', 'TypeScript', 'Python', 'Java', 'C++', 'C#', 'Go', 'Rust', 'PHP'];
type Selected = { text: string; x: number; y: number };

/* Kinds with something to show besides their text. Code is only ever code,
   so it opens on the code with no switch to flip. */
/** The app's own words colour, for a board saved as a picture: it has no background of its own. */
const appInk = () => getComputedStyle(document.querySelector('.fui-FluentProvider') ?? document.body).color || '#1b1b20';
/** A board, slides or a design to look at: each page as a picture. */
function CanvasLook({ kind, text, title }: { kind: string; text: string; title: string }) {
  const made = useMemo(() => {
    try {
      const f = openCanvas(kind, text);
      return f.pages.map((p, i) => ({ id: p.id, name: p.name, svg: svgOf(f, i, { ink: appInk() }) }));
    } catch {
      return null;
    }
  }, [kind, text]);
  if (!made) return <div style={{ padding: 24 }}>This version can’t be shown. Switch to As text to read it.</div>;
  return (
    <div style={{ padding: 24, display: 'grid', gap: 24 }} aria-label={title}>
      {made.map((p) => <img key={p.id} src={svgDataUrl(p.svg)} alt={p.name} style={{ width: '100%', height: 'auto' }} />)}
    </div>
  );
}

/** A sheet to look at: an older version, or one open only for reading. */
function SheetLook({ text, title }: { text: string; title: string }) {
  const made = useMemo(() => {
    try {
      const f = readSheet(text);
      return f.sheets.map((p, i) => {
        const [r2, c2] = size(p);
        return { name: p.name, rows: r2 ? asText(f, i, { r1: 1, c1: 1, r2: Math.min(r2, 500), c2 }, '\u0001').split('\n').map((l) => l.split('\u0001')) : [] };
      });
    } catch {
      return null;
    }
  }, [text]);
  if (!made) return <div style={{ padding: 24 }}>This version can’t be shown as a sheet. Switch to As text to read it.</div>;
  return (
    <div className="pnx-doc" style={{ padding: 24 }} aria-label={title}>
      {made.map((p) => (
        <section key={p.name}>
          {made.length > 1 && <h3>{p.name}</h3>}
          {p.rows.length ? <table><tbody>{p.rows.map((r, i) => <tr key={i}>{r.map((c, k) => <td key={k}>{c}</td>)}</tr>)}</tbody></table> : <p>Nothing in this sheet yet.</p>}
        </section>
      ))}
    </div>
  );
}

/** A document's page without what only the editor needs. */
function docHtml(el: HTMLElement): string {
  const c = el.cloneNode(true) as HTMLElement;
  for (const x of c.querySelectorAll('*')) for (const a of ['data-b', 'data-island', 'data-empty', 'data-math', 'contenteditable']) x.removeAttribute(a);
  for (const li of c.querySelectorAll<HTMLElement>('li[data-task]')) {
    li.prepend(li.dataset.task === 'true' ? '☑ ' : '☐ ');
    li.style.listStyle = 'none';
  }
  return c.innerHTML;
}

/** Worked on as they look, and saved as you go. */
const LIVE = new Set<string>(['markdown', 'sheet', 'board', 'slides', 'design']);
const RENDERED = new Set(['html', 'svg', 'markdown', 'mermaid', 'sheet', 'board', 'slides', 'design']);
/** Made of things placed on a page (lib/canvas.ts). */
const CANVAS = new Set(['board', 'design', 'slides']);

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
 * The open files are tabs along the top, with + for another. Under them: how it is
 * shown, which version, and Share (copy, download, print). Tools float at the foot. A web page that throws while it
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
/** The panel, and what stands in its place when a file can't be drawn: the chat beside it stays. */
export function ArtifactPanel(props: ComponentProps<typeof Panel>) {
  return (
    <SafetyNet of={props.id} instead={(retry, error) => <Trouble what="artifact" error={error} retry={retry} close={props.onClose} />}>
      <Panel {...props} />
    </SafetyNet>
  );
}

function Panel({
  id,
  liveVersion,
  onClose,
  onChanged,
  onNamed,
  onAsk,
  resizable = false,
  focusToken,
  siblings,
  onSwitch,
  working = false,
  fill = false,
  autoFix = false,
}: {
  id: string;
  liveVersion?: number;
  onClose: () => void;
  /** After a restore, so the caller can refresh anything that lists artifacts. */
  onChanged?: () => void;
  /** The file was given this name. */
  onNamed?: (title: string) => void;
  /** Ask in the chat: Try fixing, and Edit or Explain on a selection. */
  onAsk?: (text: string) => void;
  /** Beside the chat (not floated over it): its left edge can be dragged. */
  resizable?: boolean;
  /** Changes each time the person opens the panel; focus then moves into it. */
  focusToken?: number;
  /** Every artifact in this chat, to switch between them from the header. */
  siblings?: { id: string; title: string; kind: string; language?: string | null }[];
  onSwitch?: (id: string) => void;
  /** A reply is being written in the chat this belongs to. */
  working?: boolean;
  /** It is the whole screen, opened from the sidebar, not a panel beside something. */
  fill?: boolean;
  /** The newest answer has just made this version: if it breaks as it opens, ask once for a fix. */
  autoFix?: boolean;
}) {
  const styles = useStyles();
  const pane = usePaneWidth('chat.artifact', 520, 320, 960);
  const [art, setArt] = useState<ArtifactFull | null>(null);
  const [viewing, setViewing] = useState<number | null>(null); // null = follow the latest
  const [view, setView] = useState<View>('preview');
  const [writing, setWriting] = useState(true);
  const [suggesting, setSuggesting] = useState(false);
  // A file you work on opens ready to be worked on; the others are looked at first.
  const mode: Mode = view === 'source' ? 'text' : !writing ? 'view' : suggesting ? 'suggest' : 'edit';
  const setMode = (m: Mode) => {
    setWriting(m !== 'view');
    setSuggesting(m === 'suggest');
    setView(m === 'text' ? 'source' : 'preview');
  };
  const [error, setError] = useState<string | null>(null);
  const [runtime, setRuntime] = useState<string[]>([]);
  /** Seconds until a broken page is sent back to be fixed; null when nothing is on its way. */
  const [fixIn, setFixIn] = useState<number | null>(null);
  const brokeEarly = useRef(false);
  /** The version whose Start is to be tried: only one a reply has just made, and once. */
  const [tryStart, setTryStart] = useState('');
  const triedStart = useRef('');
  const fixOffered = useRef('');
  const [full, setFull] = useState(false);
  /* Restarts a page from its first line without fetching it again. */
  const [restarts, setRestarts] = useState(0);
  /* Point and change: choose a part of a web page, then change it by hand or say what
     should change. `work` is the page's source with the changes not saved yet, every tag
     numbered (lib/elementEdit.ts); `page` is the text the frame was last started from. */
  const [pointing, setPointing] = useState(false);
  const [target, setTarget] = useState<PickedElement | null>(null);
  const [work, setWork] = useState<{ html: string; page: string; undo: string[]; last: string } | null>(null);
  const frameHandle = useRef<FrameHandle>(null);
  const [busy, setBusy] = useState(false);
  /* Editing a document by hand: `draft` is the text being typed, null when not
     editing. Saving makes a new version, like a change Primnox makes. */
  const [draft, setDraft] = useState<string | null>(null);
  const [savingDraft, setSavingDraft] = useState(false);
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

  // Leaving the page view (or the page) ends pointing.
  useEffect(() => {
    if (view !== 'preview' || loaded?.kind !== 'html') { setPointing(false); setTarget(null); setWork(null); }
  }, [view, loaded?.kind]);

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
  // What you did yourself is not news.
  const mine = !!loaded && LIVE.has(loaded.kind) && loaded.summary === 'edited by you';
  const showUpdated = !mine && updated !== null && updated === latest && atLatest && latest > 1;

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
  const showing: View = view === 'changes' && shown > 1 ? 'changes' : rendered && view !== 'changes' ? view : 'source';

  /* "Changes": this version against the one before it. */
  const [before, setBefore] = useState<{ key: string; text: string } | null>(null);
  const beforeKey = `${id}@${shown - 1}`;
  useEffect(() => {
    if (showing !== 'changes' || !loaded || before?.key === beforeKey) return;
    let live = true;
    api
      .artifact(id, shown - 1)
      .then((a) => live && setBefore({ key: beforeKey, text: a.content }))
      .catch((e) => live && setError(errorText(e, 'Could not read the version before this one.')));
    return () => {
      live = false;
    };
  }, [showing, loaded, beforeKey, before?.key, id, shown]);
  const diff = useMemo(
    () => (showing === 'changes' && loaded && before?.key === beforeKey ? lineDiff(before.text, loaded.content) : null),
    [showing, loaded, before, beforeKey],
  );

  // A new page (another artifact, version or view) starts with no errors and
  // no selection. Before paint, so it can't wipe what the new page has already reported.
  useLayoutEffect(() => {
    setRuntime([]);
    setFixIn(null);
    brokeEarly.current = false;
    setSel(null);
    setEditing(false);
    setTarget(null);
    setWork(null);
  }, [id, shown, showing]);

  const go = useCallback(
    (v: number) => {
      if (v < 1 || v > latest) return;
      setViewing(v === latest ? null : v);
    },
    [latest],
  );

  const saveDraft = async () => {
    if (!loaded || draft === null) return;
    if (draft === loaded.content) { setDraft(null); return; }
    setSavingDraft(true);
    try {
      await api.saveArtifactContent(loaded.id, draft);
      setDraft(null);
      setReload((n) => n + 1);
      onChanged?.();
    } catch (e) {
      setError(errorText(e, 'Could not save your changes.'));
    } finally {
      setSavingDraft(false);
    }
  };
  // Another artifact or version means a different text; an edit in progress
  // belongs to the one it started on.
  useEffect(() => { setDraft(null); }, [id]);

  const nameIt = async (next: string) => {
    if (!loaded || !next || next === loaded.title) return;
    try {
      await api.renameArtifact(loaded.id, next);
      onNamed?.(next);
      void refreshPins();
      setReload((n) => n + 1);
      onChanged?.();
    } catch (e) {
      setError(errorText(e, 'Could not rename the artifact.'));
    }
  };

  const duplicate = async () => {
    setBusy(true);
    setError(null);
    try {
      const copy = await api.duplicateArtifact(id);
      onChanged?.();
      onSwitch?.(copy.id);
    } catch (e) {
      setError(errorText(e, 'Could not duplicate it.'));
    } finally {
      setBusy(false);
    }
  };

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

  /* A page recorded itself (Save video, Save audio): save the file, named
     after the artifact, and say where it went. */
  const [savedVideo, setSavedVideo] = useState<string | null>(null);
  const onSave = useCallback(
    (video: Blob) => {
      const ext = { 'video/mp4': 'mp4', 'audio/mp4': 'm4a', 'audio/ogg': 'ogg', 'audio/wav': 'wav', 'audio/mpeg': 'mp3' }[video.type] ?? 'webm';
      const name = `${(loaded?.title || 'animation').replace(/[\\/:*?"<>|]+/g, ' ').trim() || 'animation'}.${ext}`;
      const url = URL.createObjectURL(video);
      const a = document.createElement('a');
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
      setSavedVideo(`Saved ${name} (${(video.size / 1024 / 1024).toFixed(1)} MB) to your downloads.`);
      bringStampDown('Exported');
    },
    [loaded?.title],
  );

  /* The page's own Download button: the frame hands over the file, saved here
     like any download. */
  const onDownload = useCallback((file: Blob, name: string) => {
    const safe = name.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, ' ').trim() || 'download';
    const url = URL.createObjectURL(file);
    const a = document.createElement('a');
    a.href = url;
    a.download = safe;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
    const size = file.size < 1024 * 1024 ? `${Math.max(1, Math.round(file.size / 1024))} KB` : `${(file.size / 1024 / 1024).toFixed(1)} MB`;
    setSavedVideo(`Saved ${safe} (${size}) to your downloads.`);
    bringStampDown('Exported');
  }, []);

  /* Word and PowerPoint, made by the backend from the document's Markdown
     (artifacts/export.py), saved like any download. */
  const exportAs = async (format: 'docx' | 'pptx') => {
    if (!loaded) return;
    setBusy(true);
    try {
      const file = await api.exportArtifact(loaded.id, format);
      const stem = loaded.title.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, ' ').trim().slice(0, 80) || 'document';
      onDownload(file, `${stem}.${format}`);
    } catch (e) {
      setError(errorText(e, format === 'docx' ? 'Could not make the Word document.' : 'Could not make the slides.'));
    } finally {
      setBusy(false);
    }
  };

  /* What the page keeps in localStorage, kept between visits (backend
     artifacts/service.py). Loaded before the page is shown, so its first
     script already sees it; written back half a second after the page stops
     changing it. `stored` is null while loading. */
  const [stored, setStored] = useState<{ id: string } | null>(null);
  const storedData = useRef<Record<string, string>>({});
  const storeTimer = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (!id) return;
    let live = true;
    setStored(null);
    api.artifactData(id).then(
      (r) => { if (live) { storedData.current = r.data ?? {}; setStored({ id }); } },
      () => { if (live) { storedData.current = {}; setStored({ id }); } },
    );
    return () => { live = false; };
  }, [id]);
  const storage = useMemo(() => (stored ? {
    initial: () => storedData.current,
    onChange: (data: Record<string, string>) => {
      storedData.current = data;
      window.clearTimeout(storeTimer.current);
      const target = stored.id;
      storeTimer.current = window.setTimeout(() => {
        api.putArtifactData(target, data).catch((e) => setError(errorText(e, 'Could not save what the page stored.')));
      }, 500);
    },
  } : undefined), [stored]);

  const onRuntimeError = useCallback((m: string, early: boolean) => {
    if (early) brokeEarly.current = true;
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

  /* Broken as it opened, and just made: count down, then ask. Once for a version, and only
     when the answer that made it is finished. */
  const fixKey = `${id}@${shown}`;
  useEffect(() => {
    if (!autoFix || working || !onAsk || loaded?.kind !== 'html' || triedStart.current === fixKey || !mayStart(loaded.content)) return;
    triedStart.current = fixKey;
    setTryStart(fixKey);
  }, [autoFix, working, onAsk, loaded, fixKey]);
  useEffect(() => {
    if (!autoFix || working || !onAsk || !runtime.length || !brokeEarly.current || fixOffered.current === fixKey) return;
    fixOffered.current = fixKey;
    setFixIn(FIX_AFTER);
  }, [autoFix, working, onAsk, runtime, fixKey]);
  useEffect(() => {
    if (fixIn === null) return undefined;
    // Words being typed, or an answer begun: the person is ahead of this.
    if (!autoFix || working) { setFixIn(null); return undefined; }
    const t = window.setTimeout(() => {
      if (fixIn > 1) { setFixIn(fixIn - 1); return; }
      setFixIn(null);
      if (loaded) ask(fixMessage(loaded.title, shown, runtime));
    }, 1000);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one tick a second, from the count alone
  }, [fixIn, autoFix, working]);

  const quick = (what: string) => loaded && ask(`In the artifact "${loaded.title}": ${what}`);

  const content = loaded?.content ?? '';
  /** A Data file nothing has been built in yet: there is no page to look at or to change. */
  const blankData = loaded?.kind === 'html' && isBlankData(content);
  const isPage = loaded?.kind === 'html' && !blankData;

  /* ── Point and change ── */
  const numbered = useMemo(() => (isPage ? numberElements(content) : ''), [isPage, content]);
  const source = work?.html ?? numbered;
  const can = useMemo(() => (target && atLatest && typeof target.e === 'number' ? canDo(source, target.e) : null), [target, atLatest, source]);
  const changePart = (change: ElementChange) => {
    if (!target || typeof target.e !== 'number') return;
    const next = editElement(source, target.e, change);
    if (next === source) return;
    // One undo takes back a whole word typed or a colour dragged, not one letter of it.
    const last = 'text' in change ? `${target.e} text` : 'style' in change ? `${target.e} ${Object.keys(change.style).join()}` : '';
    const undo = work?.undo ?? [];
    const copied = 'copy' in change;
    setWork({ html: next, page: copied ? next : work?.page ?? numbered, undo: last && work?.last === last ? undo : [...undo, source], last });
    // A copy brings new numbers, so the page starts again with them; the rest is done as it runs.
    if (!copied) frameHandle.current?.edit({ e: target.e, ...('style' in change ? { style: change.style } : 'text' in change ? { text: change.text } : 'move' in change ? { move: change.move } : { remove: true }) });
    if ('remove' in change) setTarget(null);
  };
  const undoPart = () => {
    if (!work) return;
    const before = work.undo[work.undo.length - 1]!;
    const undo = work.undo.slice(0, -1);
    setWork(undo.length ? { html: before, page: before, undo, last: '' } : null);
    setRestarts((n) => n + 1);
  };
  const dropParts = () => {
    if (work) setRestarts((n) => n + 1);
    setWork(null);
  };
  const saveParts = async (): Promise<boolean> => {
    if (!loaded || !work) return true;
    setBusy(true);
    try {
      await api.saveArtifactContent(loaded.id, unnumbered(work.html));
      setReload((n) => n + 1);
      onChanged?.();
      return true;
    } catch (e) {
      setError(errorText(e, 'Could not save these changes.'));
      return false;
    } finally {
      setBusy(false);
    }
  };
  const askPart = async (what: string) => {
    const t = target;
    // What was changed by hand goes in first, or the answer would be written over it.
    if (!t || !loaded || (work && !(await saveParts()))) return;
    setTarget(null);
    setPointing(false);
    onAsk?.(
      `In the artifact "${loaded.title}", change only this ${t.tag} element` + (t.text ? ` (it reads "${t.text}")` : '') + `: ${what}\n\nWhere it is: ${t.path}\nIts HTML: \`${t.outer}\``,
    );
  };

  /* ── Editing by hand: the picture follows half a second behind the typing ── */
  const panelWidth = useElementWidth(headerRef); // there from the first paint, as the body is not
  const [shownDraft, setShownDraft] = useState('');
  useEffect(() => {
    if (draft === null) return undefined;
    const t = window.setTimeout(() => setShownDraft(draft), 450);
    return () => window.clearTimeout(t);
  }, [draft]);
  const startEdit = () => {
    setTweaks(null);
    setWork(null);
    setTarget(null);
    setPointing(false);
    setView('preview');
    setShownDraft(content);
    setDraft(content);
  };
  // A document is read as it is written; beside a narrow editor there is no room for both.
  const sideBySide = rendered && (loaded?.kind !== 'markdown' || panelWidth >= 760);

  /* ── Tweaks ── */
  const [tweaks, setTweaks] = useState<{ now: Tweaks; before: Tweaks } | null>(null);
  useEffect(() => setTweaks(null), [id, shown]);
  const bare = useMemo(() => (isPage ? withoutTweaks(content) : ''), [isPage, content]);
  const tweaked = useMemo(() => (tweaks ? applyTweaks(bare, tweaks.now) : null), [tweaks, bare]);
  // Most changes are sent to the running page; only ones outside its style sheets restart it.
  const [restarted, setRestarted] = useState<string | null>(null);
  useEffect(() => {
    if (!tweaks || tweaked === null) { setRestarted(null); return undefined; }
    if (!needsReload(withoutTweaks(restarted ?? bare), withoutTweaks(tweaked))) return undefined;
    const t = window.setTimeout(() => setRestarted(withoutTweaks(tweaked)), 250);
    return () => window.clearTimeout(t);
  }, [tweaks, tweaked, bare, restarted]);
  // Numbered like the page was before Tweaks opened: a different text would start it again, and
  // whatever had been done in it would be gone.
  const numberedTweaks = useMemo(() => (tweaks ? numberElements(restarted ?? bare) : ''), [!!tweaks, restarted, bare]); // eslint-disable-line react-hooks/exhaustive-deps
  const restyle = useMemo(
    () => (tweaks && tweaked !== null ? { texts: styleTexts(withoutTweaks(tweaked)), extra: extraCss(tweaks.now) } : null),
    [tweaks, tweaked],
  );
  const saveTweaks = async () => {
    if (!loaded || tweaked === null) return;
    setBusy(true);
    try {
      await api.saveArtifactContent(loaded.id, tweaked);
      setTweaks(null);
      setReload((n) => n + 1);
      onChanged?.();
    } catch (e) {
      setError(errorText(e, 'Could not save these tweaks.'));
    } finally {
      setBusy(false);
    }
  };

  /* ── The size a page is shown at ── */
  const [device, setDevice] = useState<Device>('full');
  const wide = DEVICES[device].width;
  const scale = wide && Number.isFinite(panelWidth) ? Math.min(1, (panelWidth - 44) / wide) : 1;

  /* ── Pictures ── */
  const { effectiveMode } = useThemeMode();
  const stage = useRef<StageHandle>(null);
  const diagram = useRef<DiagramHandle>(null);
  const [zoom, setZoom] = useState(1);
  const savePng = async () => {
    if (!loaded) return;
    try {
      onDownload(await svgToPng(content, 'transparent'), downloadName(loaded.title, 'svg').replace(/svg$/, 'png'));
    } catch {
      setError('Could not turn this into a PNG. Download it as SVG instead.');
    }
  };

  /* A diagram is kept as its source, and Share had only that: a picture of it couldn't be had from here. `el`: for the theme's colours. */
  const saveDiagram = async (format: 'png' | 'svg', el: Element) => {
    if (!loaded) return;
    try {
      const ground = behind(el);
      const svg = await drawDiagram(content, el, effectiveMode === 'dark');
      if (svg === null) throw new Error('not a diagram');
      const file = await asFile(svg, ground);
      onDownload(format === 'svg' ? new Blob([file], { type: 'image/svg+xml' }) : await svgToPng(file, 'transparent'), downloadName(loaded.title, 'svg').replace(/svg$/, format));
    } catch {
      setError('Could not make a picture of this diagram.');
    }
  };

  /* ── Documents ── */
  const isDoc = loaded?.kind === 'markdown';
  const words = useMemo(() => (isDoc ? wordCount(content) : 0), [isDoc, content]);
  const slideCount = useMemo(() => (isDoc ? slidesOf(content).length : 0), [isDoc, content]);
  const [presenting, setPresenting] = useState(false);
  useEffect(() => setPresenting(false), [id]);
  const [headings, setHeadings] = useState<{ text: string; level: number; el: HTMLElement }[]>([]);
  const readHeadings = () =>
    setHeadings([...(docRef.current?.querySelectorAll<HTMLElement>('h1, h2, h3') ?? [])].map((el) => ({ el, text: el.textContent?.trim() ?? '', level: Number(el.tagName[1]) })).filter((h) => h.text));
  const versionLabel = `v${shown}`;

  /* ── Files open beside this chat ── */
  const chat = loaded?.conversation_id ?? null;
  const { ids: openIds, close: dropTab } = useTabs(chat, id);
  // Titles come from the chat and from what Primnox holds for it: a file made by hand is in no reply.
  const [held, setHeld] = useState<TabFile[]>([]);
  useEffect(() => {
    if (!chat || !onSwitch) return undefined;
    let on = true;
    let timer = 0;
    // Just after a reload the web app is still opening what it holds: a tab with no file yet is asked for again.
    const ask = (left: number) => void api.artifacts({ conversationId: chat }).then((r) => {
      if (!on) return;
      setHeld(r.artifacts);
      if (left && openIds.some((x) => !r.artifacts.some((a) => a.id === x))) timer = window.setTimeout(() => ask(left - 1), 1200);
    }, () => undefined);
    ask(5);
    return () => { on = false; window.clearTimeout(timer); };
  }, [chat, id, siblings, onSwitch, loaded?.title, openIds.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const files = useMemo(() => {
    const all = new Map<string, TabFile>();
    for (const f of [...(siblings ?? []), ...held]) all.set(f.id, f);
    if (loaded) all.set(loaded.id, loaded);
    return all;
  }, [siblings, held, loaded]);
  // Looked at on its own (the Library, a Code session), there is only the one.
  const tabs = onSwitch ? openIds.map((x) => files.get(x)).filter((f): f is TabFile => !!f) : loaded ? [loaded] : [];
  const others = onSwitch ? [...files.values()].filter((f) => !openIds.includes(f.id)) : [];
  const closeTab = (x: string) => {
    const next = dropTab(x);
    if (x !== id) return;
    if (next && onSwitch) onSwitch(next);
    else onClose();
  };
  const makeFile = async (f: NewFile) => {
    if (!chat || !onSwitch) return;
    try {
      const made = await api.startArtifact(chat, f.title ?? freshName([...files.values()].map((x) => x.title)), f.kind, f.content);
      setHeld((h) => [made, ...h]);
      onChanged?.();
      onSwitch(made.id);
      if (f.left) setError(f.left);
    } catch (e) {
      setError(errorText(e, 'Could not make a new file.'));
    }
  };
  const [deleting, setDeleting] = useState(false);
  const remove = async () => {
    setDeleting(false);
    setBusy(true);
    try {
      await api.deleteArtifact(id);
      setHeld((h) => h.filter((x) => x.id !== id));
      void refreshPins();
      onChanged?.();
      closeTab(id);
    } catch (e) {
      setError(errorText(e, 'Could not delete it.'));
    } finally {
      setBusy(false);
    }
  };

  const pinned = usePins().some((p) => p.id === id);
  const togglePin = () => {
    if (!loaded) return;
    const { content: _c, versions, ...row } = loaded;
    void setPinned({ ...row, bytes: versions[versions.length - 1]?.bytes ?? 0 }, !pinned).catch((e) => setError(errorText(e, pinned ? 'Could not unpin it.' : 'Could not pin it.')));
  };

  const [timeline, setTimeline] = useState(false);
  useEffect(() => setTimeline(false), [id]);

  /* Two versions at once. Code has "Show changes", which says more than two walls of it. */
  const [comparing, setComparing] = useState(false);
  useEffect(() => setComparing(false), [id]);
  const compares = rendered && (loaded?.versions.length ?? 0) > 1;
  const compare = () => {
    setTweaks(null);
    setPointing(false);
    setTimeline(false);
    setWork(null);
    setTarget(null);
    setComparing((c) => !c);
  };
  const keep = async (version: number) => {
    if (!loaded) return;
    if (version !== latest) {
      setBusy(true);
      try {
        await api.restoreArtifact(id, version);
        setReload((n) => n + 1);
        onChanged?.();
      } catch (e) {
        setError(errorText(e, 'Could not keep that version.'));
        return;
      } finally {
        setBusy(false);
      }
    }
    setViewing(null);
    setComparing(false);
  };

  /* Ready-made asks, beside the words box. */
  const quickMenu = onAsk && loaded ? (
    <Menu positioning="above-start">
      <MenuTrigger disableButtonEnhancement>
        <Tooltip content="Quick edits" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxFlash />} aria-label="Quick edits" />
        </Tooltip>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {loaded.kind === 'markdown' ? (
            <>
              <MenuItem icon={<PnxTextLines />} onClick={() => quick('Make it shorter. Keep every point that matters.')}>
                Make it shorter
              </MenuItem>
              <MenuItem icon={<PnxTextLines />} onClick={() => quick('Make it longer, with more detail where it helps.')}>
                Make it longer
              </MenuItem>
              <Menu>
                <MenuTrigger disableButtonEnhancement>
                  <MenuItem icon={<PnxPhone />}>Reading level</MenuItem>
                </MenuTrigger>
                <MenuPopover>
                  <MenuList>
                    {READING_LEVELS.map((l) => (
                      <MenuItem key={l} onClick={() => quick(`Rewrite it for a ${l.toLowerCase()} reading level.`)}>
                        {l}
                      </MenuItem>
                    ))}
                  </MenuList>
                </MenuPopover>
              </Menu>
              <MenuItem icon={<PnxTextLines />} onClick={() => quick('Give it a final polish: grammar, clarity and flow. Keep its meaning and voice.')}>
                Final polish
              </MenuItem>
              <MenuItem icon={<PnxEmoji />} onClick={() => quick('Add fitting emojis, sparingly.')}>
                Add emojis
              </MenuItem>
            </>
          ) : (
            <>
              {isPage && (
                // The words "polish the design" also bring the design skill with them.
                <MenuItem icon={<PnxPaintbrush />} onClick={() => quick('Polish the design. Keep everything it does and says. Give it a clear look that fits its subject, stronger type and spacing, and fix anything hard to read or use.')}>
                  Polish the design
                </MenuItem>
              )}
              <MenuItem icon={<PnxList />} onClick={() => quick('Review the code: point out bugs, risks and improvements, then apply the ones that are clearly right.')}>
                Review code
              </MenuItem>
              <MenuItem icon={<PnxBug />} onClick={() => quick('Find and fix the bugs.')}>
                Fix bugs
              </MenuItem>
              <MenuItem icon={<PnxComment />} onClick={() => quick('Add short comments where the code is not obvious.')}>
                Add comments
              </MenuItem>
              <MenuItem icon={<PnxCode />} onClick={() => quick('Add logging that would help debug it.')}>
                Add logs
              </MenuItem>
              {loaded.kind === 'code' && (
                <Menu>
                  <MenuTrigger disableButtonEnhancement>
                    <MenuItem icon={<PnxArrowSwap />}>Port to</MenuItem>
                  </MenuTrigger>
                  <MenuPopover>
                    <MenuList>
                      {PORT_TARGETS.filter((l) => l.toLowerCase() !== (loaded.language ?? '').toLowerCase()).map((l) => (
                        <MenuItem key={l} onClick={() => quick(`Port it to ${l}, as a new artifact.`)}>
                          {l}
                        </MenuItem>
                      ))}
                    </MenuList>
                  </MenuPopover>
                </Menu>
              )}
            </>
          )}
        </MenuList>
      </MenuPopover>
    </Menu>
  ) : null;

  /* What it looks like, for whichever text: what is saved, or what is being typed. */
  const picture = (text: string) => {
    if (!loaded) return null;
    if (loaded.kind === 'html') {
      return (
        <div className={mergeClasses(styles.device, wide ? styles.deviceOn : undefined)}>
          <div
            className={mergeClasses(styles.screen, wide ? styles.screenOn : undefined)}
            style={wide ? { width: wide, height: `calc((100% - 12px) / ${scale})`, transform: `scale(${scale})`, transformOrigin: 'top center', marginInline: `${(wide * scale - wide) / 2}px` } : undefined}
          >
            {storage ? (
              <ArtifactFrame
                key={restarts}
                picking={pointing}
                onPick={setTarget}
                onPickCancel={() => { setPointing(false); setTarget(null); }}
                selected={target?.e ?? null}
                handle={frameHandle}
                html={numberStyles(tweaks ? numberedTweaks : draft !== null ? text : work?.page ?? numbered)}
                restyle={restyle}
                title={loaded.title}
                onRuntimeError={onRuntimeError}
                onSave={onSave}
                onDownload={onDownload}
                storage={storage}
                onEscape={() => headerRef.current?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"], button')?.focus()}
              />
            ) : null}
          </div>
        </div>
      );
    }
    if (loaded.kind === 'svg') {
      return (
        <ArtifactStage ref={stage} white label={loaded.title} onZoom={setZoom}>
          <img src={svgDataUrl(text)} alt={loaded.title} className={styles.image} draggable={false} />
        </ArtifactStage>
      );
    }
    if (CANVAS.has(loaded.kind)) return <CanvasLook kind={loaded.kind} text={text} title={loaded.title} />;
    if (loaded.kind === 'sheet') return <SheetLook text={text} title={loaded.title} />;
    if (loaded.kind === 'markdown') {
      return (
        <div className={styles.doc} ref={docRef}>
          <MarkdownMessage text={text} />
        </div>
      );
    }
    return (
      <ArtifactStage ref={stage} label={loaded.title} onZoom={setZoom}>
        <DiagramBlock source={text} bare handle={diagram} />
      </ArtifactStage>
    );
  };

  const editorPane = draft !== null && loaded ? (
    <div className={mergeClasses(styles.editor, (sideBySide || loaded.kind !== 'markdown') && styles.codeEditor)}>
      <Textarea
        className={styles.editorBox}
        aria-label={`Edit ${loaded.title}`}
        value={draft}
        autoFocus
        resize="none"
        spellCheck={loaded.kind === 'markdown'}
        // Adding to a document is the common edit; code is read from its top.
        onFocus={(e) => { const t = e.currentTarget; t.selectionStart = t.selectionEnd = loaded.kind === 'markdown' ? t.value.length : 0; }}
        onChange={(_, d) => setDraft(d.value)}
        onKeyDown={(e) => {
          if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); void saveDraft(); }
          if (e.key === 'Escape' && draft === loaded.content) { e.preventDefault(); e.stopPropagation(); setDraft(null); }
          // In code Tab indents. Escape, then Tab, still leaves the box.
          if (e.key === 'Tab' && !e.shiftKey && loaded.kind !== 'markdown' && !e.ctrlKey && !e.altKey) {
            e.preventDefault();
            const t = e.currentTarget;
            const at = t.selectionStart;
            setDraft(`${draft.slice(0, at)}  ${draft.slice(t.selectionEnd)}`);
            requestAnimationFrame(() => { t.selectionStart = t.selectionEnd = at + 2; });
          }
        }}
      />
      <div className={styles.editorBar}>
        <Button appearance="primary" size="small" disabled={savingDraft || draft === loaded.content} onClick={() => void saveDraft()}>
          {savingDraft ? 'Saving…' : 'Save as new version'}
        </Button>
        <Button appearance="subtle" size="small" disabled={savingDraft} onClick={() => setDraft(null)}>
          {draft === loaded.content ? 'Close' : 'Discard changes'}
        </Button>
        <Caption1 className={styles.muted}>{loaded.kind === 'markdown' ? 'Markdown. ' : ''}Ctrl+S saves.</Caption1>
      </div>
    </div>
  ) : null;

  const looking = showing === 'preview' && draft === null && !comparing;
  const live = !!loaded && LIVE.has(loaded.kind) && atLatest && looking && (mode === 'edit' || (mode === 'suggest' && loaded.kind === 'markdown'));
  const [toolsAt, setToolsAt] = useState<HTMLElement | null>(null);
  const [stateAt, setStateAt] = useState<HTMLElement | null>(null);
  const [problemsAt, setProblemsAt] = useState<HTMLElement | null>(null);
  const [pageShown, setPageShown] = useState(0);
  const canvas = !!loaded && CANVAS.has(loaded.kind);
  /** The page on screen, or the last there is in the version being looked at. */
  const pageAtMost = (() => { try { return canvas ? Math.min(pageShown, openCanvas(loaded!.kind, content).pages.length - 1) : 0; } catch { return 0; } })();
  const readable = useMemo(() => {
    if (!loaded || (loaded.kind !== 'sheet' && !CANVAS.has(loaded.kind))) return true;
    try {
      return !!(loaded.kind === 'sheet' ? readSheet(loaded.content) : openCanvas(loaded.kind, loaded.content));
    } catch {
      return false;
    }
  }, [loaded]);
  const onLiveSaved = useCallback((version: number, text: string) => {
    let grew = false;
    setArt((a) => {
      if (!a || a.id !== id) return a;
      grew = version > a.current_version;
      const bytes = new Blob([text]).size;
      return {
        ...a, content: text, version, current_version: version, summary: 'edited by you',
        versions: grew
          ? [...a.versions, { version, summary: 'edited by you', turn_id: null, created_at: Date.now(), bytes }]
          : a.versions.map((v) => (v.version === version ? { ...v, bytes } : v)),
      };
    });
    if (grew) onChanged?.();
  }, [id, onChanged]);
  const docNav = (
    <>
          <Menu positioning="below-start" onOpenChange={(_, d) => d.open && readHeadings()}>
            <MenuTrigger disableButtonEnhancement>
              <Tooltip content="Outline" relationship="label"><Button appearance="subtle" size="small" icon={<PnxTextLines />} aria-label="Outline" /></Tooltip>
            </MenuTrigger>
            <MenuPopover>
              <MenuList style={{ maxHeight: '50vh', overflowY: 'auto' }}>
                {headings.length === 0 && <MenuItem disabled>No headings in this document</MenuItem>}
                {headings.map((h, i) => (
                  <MenuItem key={i} onClick={() => h.el.scrollIntoView({ block: 'start', behavior: prefersReducedMotion() ? 'auto' : 'smooth' })}>
                    <span className={h.level === 2 ? styles.deepHeading : h.level === 3 ? styles.deeperHeading : undefined}>{h.text}</span>
                  </MenuItem>
                ))}
              </MenuList>
            </MenuPopover>
          </Menu>
          <Tooltip content={`Present as ${slideCount === 1 ? '1 slide' : `${slideCount} slides`}`} relationship="label">
            <Button appearance="subtle" size="small" icon={<PnxSlides />} aria-label="Present" disabled={!slideCount} onClick={() => setPresenting(true)} />
          </Tooltip>
    </>
  );
  /* ── Comments, and changes suggested to a document (lib/remarks.ts) ── */
  const works = !!loaded && LIVE.has(loaded.kind);
  const marks = useRemarks(works ? loaded.id : null, setError);
  const [remarking, setRemarking] = useState(false);
  const [onRemark, setOnRemark] = useState<string | null>(null);
  const [about, setAbout] = useState<Picked | null>(null);
  const [newRemark, setNewRemark] = useState(0);
  const [shownPlace, setShow] = useState<{ place: Place; n: number } | null>(null);
  const [lost, setLost] = useState<Set<string>>(new Set());
  useEffect(() => { setAbout(null); setOnRemark(null); setShow(null); setSuggesting(false); }, [id]);
  const page = () => docRef.current ?? bodyRef.current;
  /** Comment on what is chosen; in a document, on the words that are. */
  const remark = () => {
    const s = window.getSelection();
    if (isDoc && s?.rangeCount && !s.isCollapsed && page()?.contains(s.anchorNode)) {
      const place = placeOf(page()!, s.getRangeAt(0));
      if (place) setAbout({ label: brief(place.quote), what: `“${place.quote}”`, place });
    }
    setSel(null);
    setRemarking(true);
    setNewRemark((n) => n + 1);
  };
  const changes = useMemo(() => (marks.proposal ? changesOf(marks.proposal).map((change) => ({ change, fits: withChange(content, change) !== null })) : []), [marks.proposal, content]);
  /* The words are tinted where they stand, by the browser and not in the page: the document is
     never touched for it. Asked for again a moment after it changes, as the page draws itself. */
  const [drawn, setDrawn] = useState(0);
  const redraw = useCallback(() => setDrawn((n) => n + 1), []);
  useEffect(() => {
    const sheetOrBoard = works && !isDoc;
    const timer = window.setTimeout(() => {
      const root = page();
      const gone = new Set<string>();
      const tint = (CSS as unknown as { highlights?: Map<string, unknown> }).highlights;
      const Tint = (window as unknown as { Highlight?: new (...r: Range[]) => unknown }).Highlight;
      const found: { id: string; r: Range }[] = [];
      for (const r of marks.remarks) {
        if (!r.place || r.done) continue;
        if (r.place.k === 'words') {
          const at = root && isDoc ? findPlace(root, r.place) : null;
          if (at) found.push({ id: r.id, r: at }); else if (root && looking) gone.add(r.id);
        } else if (sheetOrBoard && !stillThere(loaded!.kind, content, r.place)) gone.add(r.id);
      }
      setLost((was) => (was.size === gone.size && [...gone].every((x) => was.has(x)) ? was : gone));
      places.current = found;
      if (!tint || !Tint) return;
      tint.set('pnx-remark', new Tint(...found.filter((f) => f.id !== onRemark).map((f) => f.r)));
      tint.set('pnx-remark-on', new Tint(...found.filter((f) => f.id === onRemark).map((f) => f.r)));
      const put: Range[] = [];
      if (root && mode === 'suggest' && live) for (const { change: c } of changes) for (let i = 0; i < c.now.length; i++) {
        const el = root.children[c.to + i];
        if (el) { const r = document.createRange(); r.selectNodeContents(el); put.push(r); }
      }
      tint.set('pnx-suggest', new Tint(...put));
    }, 120);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [marks.remarks, changes, content, onRemark, isDoc, works, live, looking, mode, drawn]);
  useEffect(() => () => {
    const tint = (CSS as unknown as { highlights?: Map<string, unknown> }).highlights;
    for (const k of ['pnx-remark', 'pnx-remark-on', 'pnx-suggest']) tint?.delete(k);
  }, []);
  const places = useRef<{ id: string; r: Range }[]>([]);
  const openRemark = (r: Remark) => {
    setOnRemark(r.id);
    if (!r.place) return;
    if (r.place.k !== 'words') { setShow((was) => ({ place: r.place!, n: (was?.n ?? 0) + 1 })); return; }
    const at = places.current.find((x) => x.id === r.id)?.r;
    const body = bodyRef.current;
    if (at && body) body.scrollTo({ top: body.scrollTop + at.getBoundingClientRect().top - body.getBoundingClientRect().top - 90, behavior: 'smooth' });
  };
  const stamp = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  const askRemarks = (list: Remark[]) => ask(`In the artifact "${loaded!.title}", do what ${list.length > 1 ? 'these comments ask' : 'this comment asks'}, and change nothing else:\n\n${list.map((r) => `- ${r.place ? `About ${r.place.k === 'words' ? `“${r.place.quote.slice(0, 400)}”` : r.place.k === 'cells' ? `${r.place.ref} of the sheet "${r.place.sheet}"` : `"${r.label}" (id ${r.place.id})`}: ` : ''}${[r.text, ...r.replies.map((x) => x.text)].join(' / ')}`).join('\n')}`);
  const flushDoc = useRef<(() => Promise<void>) | null>(null);
  /** Goes up when what is suggested was changed here and not by typing: the page starts again from it. */
  const [putRev, setPutRev] = useState(0);
  const putNow = useRef(0);
  putNow.current = putRev;
  const decide = async (list: Change[], yes: boolean) => {
    if (live) await flushDoc.current?.();
    let p = marks.latest();
    if (!p || !loaded) return;
    const doc = await api.artifact(loaded.id);
    let text = doc.content;
    // From the end, so a change made doesn't move the ones still to come.
    for (const c of [...list].reverse()) {
      const next = yes ? withChange(text, c) : text;
      if (next === null) { setError('The document has changed there since, so that suggestion could not be put in.'); return; }
      text = next;
      p = yes ? agreed(p, c) : refused(p, c);
    }
    if (yes) {
      const done = await api.saveArtifactLive(loaded.id, text, doc.current_version);
      if (!done) { setError('The document was being changed at the same moment. Try again.'); return; }
      onLiveSaved(done.version, text);
    }
    setPutRev((n) => n + 1);
    await marks.propose(p);
  };
  // The document changed under what is being suggested (the chat, another window): begin again on the
  // new one, or the old words would be put forward as if someone wanted them back.
  useEffect(() => { if (mode === 'suggest') setPutRev((n) => n + 1); }, [content]); // eslint-disable-line react-hooks/exhaustive-deps
  const suggested = marks.proposal ? carried(marks.proposal, content) : null;
  const keepSuggestion = (rev: number) => async (text: string) => {
    if (rev !== putNow.current) return;
    const was = marks.latest();
    await marks.propose({ base: was ? carried(was, contentNow.current).base : contentNow.current, text });
  };
  const contentNow = useRef(content);
  contentNow.current = content;

  const fileProps = {
    id: loaded?.id ?? '', title: loaded?.title ?? '', content, version: shown, newest: () => api.artifact(loaded!.id),
    bar: toolsAt, note: stateAt, problems: problemsAt, onSaved: onLiveSaved,
    noted: marks.remarks, onPicked: setAbout, onRemark: () => remark(), onNoted: (x: string) => { setOnRemark(x); setRemarking(true); }, show: shownPlace,
  };
  const tools = loaded && (live ? <span ref={setToolsAt} style={{ display: 'contents' }} /> : (
    <>
      {atLatest && draft === null && !blankData && (
        <Tooltip content={loaded.kind === 'markdown' ? 'Edit the text yourself' : 'Edit the code yourself'} relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxEdit />} aria-label={loaded.kind === 'markdown' ? 'Edit text' : 'Edit code'} onClick={startEdit} />
        </Tooltip>
      )}
      {loaded.versions.length > 1 && draft === null && (
        <Tooltip content={`Timeline: ${loaded.versions.length} versions`} relationship="label">
          <ToggleButton appearance="subtle" size="small" icon={<PnxHistory />} checked={timeline} aria-label="Timeline" onClick={() => { setTweaks(null); setComparing(false); setTimeline((t) => !t); }} />
        </Tooltip>
      )}
      {compares && draft === null && (
        <Tooltip content="Compare two versions" relationship="label">
          <ToggleButton appearance="subtle" size="small" icon={<PnxArrowSwap />} checked={comparing} onClick={compare} />
        </Tooltip>
      )}
      {isPage && looking && atLatest && (
        <Tooltip content="Tweaks: colours, corners, typeface and size" relationship="label">
          <ToggleButton
            appearance="subtle"
            size="small"
            icon={<PnxOptions />}
            checked={!!tweaks}
            aria-label="Tweaks"
            onClick={() => {
              setPointing(false);
              setTarget(null);
              if (work) dropParts();
              setTimeline(false);
              setTweaks((t) => { const was = savedTweaks(content); return t ? null : { now: was, before: was }; });
            }}
          />
        </Tooltip>
      )}
      {isPage && looking && (onAsk || atLatest) && (
        <Tooltip content="Choose part of the page and change it" relationship="label">
          <ToggleButton
            appearance="subtle"
            size="small"
            icon={<PnxCursor />}
            checked={pointing}
            aria-label="Point and change"
            onClick={() => {
              setTweaks(null);
              setTimeline(false);
              setTarget(null);
              setPointing((p) => !p);
            }}
          />
        </Tooltip>
      )}
      {isPage && looking && (
        <Menu positioning="above-start" checkedValues={{ device: [device] }} onCheckedValueChange={(_, d) => setDevice(d.checkedItems[0] as Device)}>
          <MenuTrigger disableButtonEnhancement>
            <Tooltip content="See it at another size" relationship="label">
              <Button appearance="subtle" size="small" icon={device === 'phone' ? <PnxPhone /> : <PnxDesktop />} aria-label={`Size: ${DEVICES[device].label}`} />
            </Tooltip>
          </MenuTrigger>
          <MenuPopover>
            <MenuList>
              {(Object.keys(DEVICES) as Device[]).map((k) => (
                <MenuItemRadio key={k} name="device" value={k} secondaryContent={DEVICES[k].width ? `${DEVICES[k].width} px` : undefined}>{DEVICES[k].label}</MenuItemRadio>
              ))}
            </MenuList>
          </MenuPopover>
        </Menu>
      )}
      {isPage && looking && (
        <Tooltip content="Refresh the page" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxRefresh />} onClick={() => setRestarts((n) => n + 1)} aria-label="Refresh the page" />
        </Tooltip>
      )}
      {(loaded.kind === 'svg' || loaded.kind === 'mermaid') && looking && (
        <>
          <Tooltip content="Zoom out" relationship="label"><Button appearance="subtle" size="small" icon={<PnxMinus />} onClick={() => stage.current?.zoomBy(0.8)} /></Tooltip>
          <Tooltip content="Fit to the panel" relationship="label"><Button appearance="subtle" size="small" aria-label={`Zoom ${Math.round(zoom * 100)}%. Fit to the panel`} onClick={() => stage.current?.fit()}>{Math.round(zoom * 100)}%</Button></Tooltip>
          <Tooltip content="Zoom in" relationship="label"><Button appearance="subtle" size="small" icon={<PnxAdd />} onClick={() => stage.current?.zoomBy(1.25)} /></Tooltip>
          {loaded.kind === 'mermaid' && !IS_WEB && /^\s*(graph|flowchart)\b/m.test(content) && (
            <Tooltip content="Explore as an interactive graph" relationship="label"><Button appearance="subtle" size="small" icon={<PnxOrganization20 />} onClick={() => diagram.current?.explore()} /></Tooltip>
          )}
        </>
      )}
      {isDoc && looking && (
        <>
          {docNav}
          <Caption1 className={styles.quiet} title={`${words.toLocaleString()} words`}>{readingTime(words)}</Caption1>
        </>
      )}
      {loaded.kind === 'code' && draft === null && <Caption1 className={styles.quiet}>{content.split('\n').length.toLocaleString()} lines</Caption1>}
    </>
  ));

  return (
    <aside
      data-pnx-morph="artifact"
      className={mergeClasses(!full && 'pnx-panel-in', styles.root, resizable && styles.floating, fill && styles.fill, full && styles.fullScreen)}
      aria-label={loaded ? `Artifact panel: ${loaded.title}` : 'Artifact panel'}
      style={full ? { width: '100%', maxWidth: '100%' } : resizable ? { width: pane.width, maxWidth: '60%' } : { width: '100%' }}
      onKeyDown={(e) => {
        if (works && looking && atLatest && (e.ctrlKey || e.metaKey) && e.altKey && e.code === 'KeyM') { e.preventDefault(); remark(); return; }
        if (e.key !== 'Escape' || e.defaultPrevented || (e.target as HTMLElement).closest('[role="dialog"],[role="menu"]')) return;
        // Escape steps out one level: choosing, comparing, the selection bar, full screen, the panel.
        if (comparing) {
          setComparing(false);
          return;
        }
        if (pointing && !work) {
          setPointing(false);
          setTarget(null);
          return;
        }
        if (sel) {
          setSel(null);
          setEditing(false);
          return;
        }
        if (full) {
          setFull(false);
          return;
        }
        onClose();
      }}
    >
      {resizable && !full && <ResizeHandle pane={pane} edge="left" label="Resize artifact panel" />}
      {tryStart === fixKey && loaded?.kind === 'html' &&
        createPortal(
          <StartCheck
            html={loaded.content}
            onDone={(stuck) => {
              setTryStart('');
              if (stuck) onRuntimeError(stuck, true);
            }}
          />,
          document.body,
        )}
      <div className={styles.header} ref={headerRef}>
        {loaded ? (
          <TabStrip
            tabs={tabs}
            active={id}
            others={others}
            pinned={pinned}
            busy={busy}
            onOpen={onSwitch}
            onClose={closeTab}
            onNew={onSwitch ? (f) => void makeFile(f) : undefined}
            onFile={onSwitch && chat ? (f) => void fromComputer(f).then(makeFile, (e) => setError(errorText(e, 'That file could not be opened.'))) : undefined}
            onRename={(t) => void nameIt(t)}
            onDuplicate={() => void duplicate()}
            onPin={togglePin}
            onDelete={() => setDeleting(true)}
          />
        ) : <span className={styles.grow} />}
        <Tooltip content={full ? 'Exit full screen (Esc)' : 'Full screen'} relationship="label">
          <Button
            appearance="subtle"
            className={styles.roomy}
            icon={full ? <PnxCollapse /> : <PnxExpand />}
            onClick={() => setFull((f) => !f)}
            aria-label={full ? 'Exit full screen' : 'Full screen'}
          />
        </Tooltip>
        <Tooltip content="Close (Esc)" relationship="label">
          <Button appearance="subtle" icon={<PnxDismiss />} onClick={onClose} aria-label="Close artifact" className={styles.closeButton} />
        </Tooltip>
      </div>
      {loaded && (
        <div className={styles.second}>
          {rendered && !LIVE.has(loaded.kind) && !blankData && (
          <TabList
            size="small"
            selectedValue={showing === 'changes' ? undefined : showing}
            onTabSelect={(_, d) => setView(d.value as View)}
            aria-label="View as"
            className={styles.toggle}
          >
            <Tab value="preview">Preview</Tab>
            <Tab value="source">Code</Tab>
          </TabList>
          )}
          {loaded && latest > 1 && (
            <Menu
              checkedValues={{ version: [String(shown)] }}
              onCheckedValueChange={(_, d) => go(Number(d.checkedItems[0]))}
            >
              <MenuTrigger disableButtonEnhancement>
                <Button
                  appearance="subtle"
                  size="small"
                  icon={<PnxChevronDown />}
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
                  {live && latest > 1 && (
                    <>
                      <MenuDivider />
                      <MenuItem icon={<PnxHistory />} onClick={() => { setComparing(false); setTimeline((t) => !t); }}>Timeline</MenuItem>
                      <MenuItem icon={<PnxArrowSwap />} onClick={compare}>Compare two versions</MenuItem>
                    </>
                  )}
                  {shown > 1 && (
                    <>
                      <MenuDivider />
                      <MenuItem icon={<PnxList />} onClick={() => setView(showing === 'changes' ? 'preview' : 'changes')}>
                        {showing === 'changes' ? 'Hide changes' : 'Show changes'}
                      </MenuItem>
                    </>
                  )}
                </MenuList>
              </MenuPopover>
            </Menu>
          )}
          {live && isDoc && docNav}
          {live && <span ref={setStateAt} />}
          <span className={styles.grow} />
          {works && draft === null && atLatest && looking && (
            <Tooltip content={`Comments (${keyHint(['Ctrl', 'Alt', 'M'])})`} relationship="label">
              <ToggleButton appearance="subtle" size="small" icon={<PnxComment />} checked={remarking} aria-label="Comments" onClick={() => { setRemarking((r) => !r); setOnRemark(null); }}>{marks.remarks.filter((r) => !r.done).length + changes.length || undefined}</ToggleButton>
            </Tooltip>
          )}
          {LIVE.has(loaded.kind) && atLatest && (
            <Menu positioning="below-end" checkedValues={{ mode: [mode] }} onCheckedValueChange={(_, d) => setMode(d.checkedItems[0] as Mode)}>
              <MenuTrigger disableButtonEnhancement>
                <Button appearance="subtle" size="small" icon={mode === 'edit' ? <PnxEdit /> : mode === 'suggest' ? <PnxNote /> : mode === 'view' ? <PnxEye /> : <PnxCode />} aria-label={`Mode: ${MODES[mode]}`}>
                  <span className={styles.roomy}>{MODES[mode]}</span><PnxChevronDown className={styles.caret} />
                </Button>
              </MenuTrigger>
              <MenuPopover><MenuList>
                {(Object.keys(MODES) as Mode[]).filter((m) => m !== 'suggest' || isDoc).map((m) => <MenuItemRadio key={m} name="mode" value={m}>{MODES[m]}</MenuItemRadio>)}
              </MenuList></MenuPopover>
            </Menu>
          )}
          <Menu positioning="below-end">
            <MenuTrigger disableButtonEnhancement>
              <Button appearance="subtle" size="small" icon={copied ? <PnxCheck className="pnx-pop" /> : <PnxUpload />}>{copied ? 'Copied' : 'Share'}</Button>
            </MenuTrigger>
            <MenuPopover>
                  <MenuList>
                    <MenuItem icon={<PnxCopy />} onClick={copy}>
                      Copy
                    </MenuItem>
                    <MenuItem
                      icon={<PnxDownload />}
                      secondaryContent={downloadName(loaded.title, loaded.kind, loaded.language).replace(/^.*(\.[^.]+)$/, '$1')}
                      onClick={() => saveArtifact(loaded.title, loaded.kind, loaded.language, loaded.content)}
                    >
                      {downloadLabel(loaded.kind, loaded.language)}
                    </MenuItem>
                    {loaded.kind === 'sheet' && (
                      <>
                        <MenuItem icon={<PnxDownload />} secondaryContent=".xlsx" onClick={() => void sheetAsXlsx(readSheet(content)).then((b) => onDownload(b, downloadName(loaded.title, 'sheet').replace(/json$/, 'xlsx')), (e) => setError(errorText(e, 'Could not make the Excel file.')))}>
                          Excel workbook
                        </MenuItem>
                        <MenuItem icon={<PnxDownload />} secondaryContent=".csv" onClick={() => {
                          const f = readSheet(content);
                          const [r2, c2] = size(f.sheets[0]!);
                          onDownload(new Blob(['\ufeff', asText(f, 0, { r1: 1, c1: 1, r2: Math.max(1, r2), c2: Math.max(1, c2) }, ',')], { type: 'text/csv' }), downloadName(loaded.title, 'sheet').replace(/json$/, 'csv'));
                        }}>
                          CSV, the first sheet
                        </MenuItem>
                      </>
                    )}
                    {canvas && readable && (
                      <>
                        {loaded.kind === 'slides' && (
                          <MenuItem icon={<PnxSlides />} secondaryContent=".pptx" onClick={() => void canvasAsPptx(openCanvas(loaded!.kind, content)).then((b) => onDownload(b, downloadName(loaded.title, 'svg').replace(/svg$/, 'pptx')), (e) => setError(errorText(e, 'Could not make the PowerPoint file.')))}>
                            PowerPoint slides
                          </MenuItem>
                        )}
                        {loaded.kind === 'design' && artboards(openCanvas(loaded!.kind, content), pageAtMost).slice(0, 12).map((a, n) => (
                          <MenuItem key={n} icon={<PnxImage />} secondaryContent=".png" onClick={() => void svgToPng(svgOf(a.file, 0), 'transparent').then((b) => onDownload(b, downloadName(`${loaded.title} ${a.name}`, 'svg').replace(/svg$/, 'png')), () => setError('Could not turn this into a PNG. Save it as SVG instead.'))}>
                            {a.name}
                          </MenuItem>
                        ))}
                        <MenuItem icon={<PnxImage />} secondaryContent=".png" onClick={() => void svgToPng(svgOf(openCanvas(loaded!.kind, content), pageAtMost, { ink: '#1b1b20', bg: loaded.kind === 'board' ? '#ffffff' : undefined }), 'transparent').then((b) => onDownload(b, downloadName(loaded.title, 'svg').replace(/svg$/, 'png')), () => setError('Could not turn this into a PNG. Save it as SVG instead.'))}>
                          This page as a PNG
                        </MenuItem>
                        <MenuItem icon={<PnxImage />} secondaryContent=".svg" onClick={() => saveArtifact(loaded.title, 'svg', null, svgOf(openCanvas(loaded!.kind, content), pageAtMost, { ink: '#1b1b20', bg: loaded.kind === 'board' ? '#ffffff' : undefined }))}>
                          This page as an SVG
                        </MenuItem>
                      </>
                    )}
                    {loaded.kind === 'mermaid' && (
                      <>
                        <MenuItem icon={<PnxImage />} secondaryContent=".png" onClick={(e) => void saveDiagram('png', e.currentTarget)}>
                          Download as PNG
                        </MenuItem>
                        <MenuItem icon={<PnxImage />} secondaryContent=".svg" onClick={(e) => void saveDiagram('svg', e.currentTarget)}>
                          Download as SVG
                        </MenuItem>
                      </>
                    )}
                    {loaded.kind === 'svg' && (
                      <MenuItem icon={<PnxImage />} secondaryContent=".png" onClick={() => void savePng()}>
                        Download as PNG
                      </MenuItem>
                    )}
                    {loaded.kind === 'markdown' && (
                      <MenuItem
                        icon={<PnxGlobe />}
                        secondaryContent=".html"
                        disabled={showing !== 'preview'}
                        onClick={() => docRef.current && saveDocAsPage(loaded.title, docHtml(docRef.current))}
                      >
                        Download as HTML
                      </MenuItem>
                    )}
                    {loaded.kind === 'markdown' && (
                      <>
                        <MenuItem icon={<PnxDocument />} secondaryContent=".docx" disabled={busy} onClick={() => exportAs('docx')}>
                          Word document
                        </MenuItem>
                        <MenuItem icon={<PnxSlides />} secondaryContent=".pptx" disabled={busy} onClick={() => exportAs('pptx')}>
                          PowerPoint slides
                        </MenuItem>
                      </>
                    )}
                    {(loaded.kind === 'markdown' || loaded.kind === 'code') && (
                      <MenuItem
                        icon={<PnxPrint />}
                        disabled={loaded.kind === 'markdown' && showing !== 'preview'}
                        onClick={() =>
                          loaded.kind === 'markdown'
                            ? docRef.current && printPage(docAsPage(loaded.title, docHtml(docRef.current)))
                            : printPage(codeAsPage(loaded.title, loaded.content))
                        }
                      >
                        Print or save as PDF
                      </MenuItem>
                    )}
                    {shown > 1 && <MenuDivider />}
                    {shown > 1 && (
                      <MenuItem icon={<PnxList />} onClick={() => setView(showing === 'changes' ? 'preview' : 'changes')}>
                        {showing === 'changes' ? 'Hide changes' : 'Show changes'}
                      </MenuItem>
                    )}
                  </MenuList>
            </MenuPopover>
          </Menu>
        </div>
      )}

      {loaded && !atLatest && (
        <div className={styles.older} role="status">
          <Caption1 className={styles.grow}>
            Version {shown} of {latest}
            {loaded.summary && loaded.summary !== 'created' ? ` · ${loaded.summary}` : ''}
          </Caption1>
          <Button size="small" appearance="primary" icon={<PnxRefreshBack />} disabled={busy} onClick={restore}>
            Restore this version
          </Button>
        </div>
      )}

      {live && <div ref={setProblemsAt} />}

      {loaded && showUpdated && (
        <div className={styles.older} role="status">
          <Caption1 className={styles.grow}>
            Updated to version {latest}
            {loaded.summary && loaded.summary !== 'created' ? ` · ${loaded.summary}` : ''}
          </Caption1>
          <Button size="small" appearance="subtle" icon={<PnxUndo />} disabled={busy} onClick={undo}>
            Undo
          </Button>
          <Button size="small" appearance="transparent" icon={<PnxDismiss />} aria-label="Dismiss" onClick={() => setUpdated(null)} />
        </div>
      )}

      {savedVideo && (
        <MessageBar intent="success" role="status">
          <MessageBarBody>{savedVideo}</MessageBarBody>
          <MessageBarActions
            containerAction={
              <Button size="small" appearance="transparent" icon={<PnxDismiss />} aria-label="Dismiss" onClick={() => setSavedVideo(null)} />
            }
          />
        </MessageBar>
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

      {loaded && runtime.length > 0 && looking && (
        <MessageBar intent="error" layout="multiline" role="alert">
          <MessageBarBody>
            <MessageBarTitle>{runtime[0]!.startsWith('The page opened') ? 'This page is blank' : runtime[0]!.startsWith('Pressing ') ? 'This page doesn’t start' : 'This page hit an error'}</MessageBarTitle>
            {fixIn !== null ? `Primnox will fix it in ${fixIn} ${fixIn === 1 ? 'second' : 'seconds'}. ` : ''}
            {runtime[0]}
            {runtime.length > 1 ? ` (and ${runtime.length - 1} more)` : ''}
          </MessageBarBody>
          {onAsk && !working && (
            <MessageBarActions>
              <Button size="small" icon={<PnxWrench />} onClick={() => { setFixIn(null); ask(fixMessage(loaded.title, shown, runtime)); }}>
                {fixIn !== null ? 'Fix it now' : 'Try fixing'}
              </Button>
              {fixIn !== null && <Button size="small" onClick={() => setFixIn(null)}>Don’t fix</Button>}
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
        <div className="pnx-beside">
        <div
          className={styles.body}
          // A document saved while it is typed in is the same page, whatever its version says.
          key={live ? `${loaded.id}-${mode === 'suggest' ? `put${putRev}` : 'live'}` : `${loaded.id}-${shown}-${showing}-${comparing}`}
          ref={bodyRef}
          onMouseUp={() => {
            readSelection();
            // A press on words someone has said something about opens it.
            const s = window.getSelection();
            const hit = isDoc && s?.isCollapsed && s.anchorNode ? places.current.find((x) => x.r.isPointInRange(s.anchorNode!, s.anchorOffset)) : undefined;
            if (hit) { setOnRemark(hit.id); setRemarking(true); }
          }}
          onKeyUp={(e) => e.shiftKey && readSelection()}
          onScroll={() => !editing && sel && setSel(null)}
        >
          <div className={`pnx-reply-in ${styles.inner}`}>
            {draft !== null ? (
              <div className={styles.split2}>
                {editorPane}
                {sideBySide && <div className={styles.livePane} aria-label="How it looks" role="group">{picture(shownDraft)}</div>}
              </div>
            ) : comparing && compares ? (
              <ArtifactCompare id={id} kind={loaded.kind} title={loaded.title} versions={loaded.versions} shown={shown} storage={() => storedData.current} busy={busy} onKeep={(v) => void keep(v)} onClose={() => setComparing(false)} />
            ) : showing === 'changes' ? (
              !diff ? (
                <div className={styles.status}>
                  <CardLinesSkeleton label="Comparing versions…" lines={4} />
                </div>
              ) : (
                <div className={styles.changes}>
                  <div className={styles.changesHead}>
                    <Caption1 className={styles.grow}>
                      Changes since version {shown - 1}
                      <span className={styles.added}> +{diffCounts(diff).added}</span>
                      <span className={styles.removed}> −{diffCounts(diff).removed}</span>
                    </Caption1>
                    <Button size="small" appearance="subtle" onClick={() => setView('preview')}>
                      Hide changes
                    </Button>
                  </div>
                  <pre className={styles.source} tabIndex={0} aria-label={`Changes in version ${shown} of ${loaded.title}`}>
                    {diff.map((l, i) => (
                      <span key={i} className={mergeClasses(styles.diffLine, l.kind === 'add' && styles.diffAdd, l.kind === 'del' && styles.diffDel)}>
                        <span className={styles.diffMark} aria-hidden="true">
                          {l.kind === 'add' ? '+' : l.kind === 'del' ? '−' : ' '}
                        </span>
                        {l.kind === 'add' ? <ins className={styles.plain}>{l.text}</ins> : l.kind === 'del' ? <del className={styles.plain}>{l.text}</del> : l.text}
                        {'\n'}
                      </span>
                    ))}
                  </pre>
                </div>
              )
            ) : showing === 'source' ? (
              loaded.kind === 'code' ? (
                <div className={styles.wrapPad}>
                  <CodeBlock language={loaded.language ?? ''} code={content} />
                </div>
              ) : (
                <pre className={styles.source} tabIndex={0} aria-label={`Code of ${loaded.title}`}>
                  {content}
                </pre>
              )
            ) : blankData && looking ? (
              <DataStart key={loaded.id} title={loaded.title} working={working} onAsk={onAsk ? ask : undefined} />
            ) : live && !readable ? (
              <div className={styles.status}>This file has a mistake in it, so it can’t be opened to work on. Go back a version, fix it under As text, or ask Primnox to repair it.</div>
            ) : live && loaded.kind === 'board' ? (
              <CanvasEditor key={loaded.id} {...fileProps} mode="board" onPage={setPageShown} onAsk={onAsk ? ask : undefined} />
            ) : live && loaded.kind === 'slides' ? (
              <SlidesEditor key={loaded.id} {...fileProps} onPage={setPageShown} onAsk={onAsk ? ask : undefined} />
            ) : live && loaded.kind === 'design' ? (
              <DesignEditor key={loaded.id} {...fileProps} onPage={setPageShown} onAsk={onAsk ? ask : undefined} />
            ) : live && loaded.kind === 'sheet' ? (
              <SheetEditor {...fileProps} />
            ) : live ? (
              <DocEditor
                id={loaded.id}
                title={loaded.title}
                content={mode === 'suggest' ? suggested?.text ?? content : content}
                version={shown}
                newest={() => api.artifact(loaded.id)}
                keep={mode === 'suggest' ? keepSuggestion(putRev) : undefined}
                flush={flushDoc}
                bar={toolsAt}
                note={stateAt}
                problems={problemsAt}
                docRef={docRef}
                onSaved={onLiveSaved}
                onNamed={(t) => void nameIt(t)}
                onTyping={() => { setSel(null); redraw(); }}
              />
            ) : (
              picture(content)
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
                  <Button size="small" appearance="primary" type="submit" icon={<PnxSend />} disabled={!request.trim()} aria-label="Send edit" />
                </form>
              ) : (
                <>
                  <Button size="small" appearance="subtle" icon={<PnxEdit />} onMouseDown={(e) => e.preventDefault()} onClick={() => setEditing(true)}>
                    Edit
                  </Button>
                  <Button
                    size="small"
                    appearance="subtle"
                    icon={<PnxLightbulb />}
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => ask(`Explain this part of the artifact "${loaded.title}":\n\n${quoted(sel.text)}`)}
                  >
                    Explain
                  </Button>
                  {isDoc && looking && atLatest && (
                    <Button size="small" appearance="subtle" icon={<PnxComment />} onMouseDown={(e) => e.preventDefault()} onClick={remark}>
                      Comment
                    </Button>
                  )}
                </>
              )}
            </div>
          )}
        </div>
        {remarking && works && looking && atLatest && draft === null && (
          <Remarks
            list={marks.remarks} on={onRemark} about={about} lost={lost} changes={changes} focusNew={newRemark}
            onAbout={setAbout} onOpen={openRemark}
            onAdd={(text) => { const x = stamp(); marks.change((l) => [...l, { id: x, text, at: Date.now(), replies: [], ...(about ? { place: about.place, label: about.label } : {}) }]); setOnRemark(x); if (isDoc) setAbout(null); }}
            onReply={(x, text) => marks.change((l) => l.map((r) => (r.id === x ? { ...r, replies: [...r.replies, { text, at: Date.now() }] } : r)))}
            onDone={(x, yes) => marks.change((l) => l.map((r) => { const { done: _, ...rest } = r; return r.id === x ? (yes ? { ...rest, done: Date.now() } : rest) : r; }))}
            onDelete={(x) => marks.change((l) => l.filter((r) => r.id !== x))}
            onAsk={onAsk && !working ? askRemarks : undefined}
            onAccept={(c) => void decide(c, true).catch((e) => setError(errorText(e, 'That could not be saved. Try again.')))}
            onReject={(c) => void decide(c, false).catch((e) => setError(errorText(e, 'That could not be saved. Try again.')))}
            onClose={() => { setRemarking(false); setOnRemark(null); }}
          />
        )}
        </div>
      )}

      {loaded && looking && isPage && (pointing || target || work) && (
        <ArtifactPoint
          target={target}
          can={can}
          changes={work?.undo.length ?? 0}
          busy={busy}
          onChange={changePart}
          onUp={() => frameHandle.current?.up()}
          onUndo={undoPart}
          onSave={() => void saveParts()}
          onDiscard={dropParts}
          onClose={() => { dropParts(); setPointing(false); setTarget(null); }}
          onAsk={onAsk ? (what) => void askPart(what) : undefined}
        />
      )}
      {loaded && timeline && draft === null && loaded.versions.length > 1 && (
        <ArtifactTimeline id={id} kind={loaded.kind} title={loaded.title} versions={loaded.versions} shown={viewing ?? latest} onPick={go} onClose={() => setTimeline(false)} />
      )}
      {loaded && tweaks && looking && (
        <ArtifactTweaks
          html={bare}
          value={tweaks.now}
          before={tweaks.before}
          busy={busy}
          onChange={(now) => setTweaks((t) => t && { ...t, now })}
          onSave={() => void saveTweaks()}
          onClose={() => setTweaks(null)}
        />
      )}
      {/* Not while editing by hand: a change from the chat would land under the typing. */}
      {loaded && draft === null && !blankData && <ArtifactDock over={live} lift={loaded.kind === 'sheet'} title={loaded.title} about={live && !isDoc ? about : null} tools={tools} lead={quickMenu} working={working} onAsk={onAsk ? ask : undefined} />}
      {deleting && loaded && (
        <Dialog open onOpenChange={(_, d) => !d.open && setDeleting(false)}>
          <DialogSurface><DialogBody>
            <DialogTitle>Delete “{loaded.title}”?</DialogTitle>
            <DialogContent>Every version of it goes too. This can’t be undone.</DialogContent>
            <DialogActions>
              <Button onClick={() => setDeleting(false)}>Cancel</Button>
              <Button appearance="primary" onClick={() => void remove()}>Delete</Button>
            </DialogActions>
          </DialogBody></DialogSurface>
        </Dialog>
      )}
      {presenting && loaded && <Present title={loaded.title} markdown={content} onClose={() => setPresenting(false)} />}
    </aside>
  );
}
