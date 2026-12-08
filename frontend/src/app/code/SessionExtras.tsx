import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Body1,
  Body1Strong,
  Button,
  Caption1,
  Checkbox,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Tooltip,
  Menu,
  MenuItemCheckbox,
  MenuItemLink,
  MenuItemRadio,
  MenuList,
  MenuPopover,
  MenuTrigger,
  makeStyles,
  mergeClasses,
  shorthands,
  tokens,
  Radio,
  RadioGroup,
  Dropdown,
  Option,
  Textarea,
} from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import {
  Add16Regular,
  ArrowAutofitWidth20Regular,
  ArrowClockwise20Regular,
  ArrowLeft20Regular,
  ArrowRight20Regular,
  ArrowSync16Regular,
  Delete16Regular,
  Desktop16Regular,
  Desktop20Regular,
  Dismiss12Regular,
  Dismiss20Regular,
  Globe16Regular,
  GlobeRegular,
  ImageArrowForward20Regular,
  LockClosed16Regular,
  MoreHorizontal20Regular,
  Open20Regular,
  Phone16Regular,
  Phone20Regular,
  Tablet16Regular,
  Tablet20Regular,
} from '@fluentui/react-icons';
import { captureNative, captureRegion } from '../../lib/pageCapture';
import { api } from '../../lib/crs';
import * as native from '../../lib/nativeBrowser';
import { codeError } from './errors';
import { likelyBase, reviewPrompt, type ReviewTarget } from './reviewPrompt';
import type { CodeTurn } from './codeFold';
import { ResizeHandle, usePaneWidth } from '../ResizeHandle';

const useStyles = makeStyles({
  /* ── Browser ── */
  pane: {
    width: 'min(46%, 720px)',
    minWidth: '320px',
    flexShrink: 0,
    display: 'flex',
    flexDirection: 'column',
    minHeight: 0,
    borderLeft: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  paneOverlay: { position: 'absolute', top: '49px', right: 0, bottom: 0, width: 'min(100%, 560px)', zIndex: 20, boxShadow: tokens.shadow28 },
  /* Tabs sit on a darker strip; the shown one joins the toolbar below it. */
  tabStrip: {
    display: 'flex',
    alignItems: 'flex-end',
    gap: '2px',
    minHeight: '40px',
    padding: '6px 8px 0',
    backgroundColor: tokens.colorNeutralBackground3,
    overflowX: 'auto',
    scrollbarWidth: 'none',
  },
  tab: {
    display: 'flex',
    alignItems: 'center',
    gap: '2px',
    height: '34px',
    flex: '0 1 184px',
    minWidth: '84px',
    padding: '0 4px 0 10px',
    borderRadius: '10px 10px 0 0',
    color: tokens.colorNeutralForeground3,
    transitionProperty: 'background-color, color',
    transitionDuration: tokens.durationFaster,
    ':hover': { backgroundColor: tokens.colorNeutralBackground3Hover, color: tokens.colorNeutralForeground2 },
  },
  tabOn: {
    backgroundColor: tokens.colorNeutralBackground2,
    color: tokens.colorNeutralForeground1,
    boxShadow: `inset 0 1px 0 ${tokens.colorNeutralStroke2}`,
    ':hover': { backgroundColor: tokens.colorNeutralBackground2, color: tokens.colorNeutralForeground1 },
  },
  tabButton: {
    flex: 1,
    minWidth: 0,
    height: '100%',
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    padding: 0,
    border: 'none',
    background: 'transparent',
    color: 'inherit',
    font: 'inherit',
    fontSize: tokens.fontSizeBase200,
    textAlign: 'left',
    cursor: 'pointer',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px', borderRadius: '6px' },
  },
  tabLabel: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  tabDot: { width: '8px', height: '8px', borderRadius: '3px', flex: 'none', backgroundColor: tokens.colorNeutralForeground4 },
  tabDotLocal: { backgroundColor: tokens.colorPaletteGreenForeground1 },
  tabDragging: { opacity: 0.5 },
  favicon: { width: '14px', height: '14px', flex: 'none', borderRadius: '3px', objectFit: 'contain' },
  tabClose: { minWidth: '22px', width: '22px', height: '22px', padding: 0, flex: 'none' },
  newTab: { minWidth: '28px', width: '28px', height: '28px', margin: '0 0 3px 2px', flex: 'none' },
  bar: {
    position: 'relative',
    display: 'flex',
    alignItems: 'center',
    gap: '2px',
    minHeight: '46px',
    padding: `0 ${tokens.spacingHorizontalS}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  /* The address: a rounded field, a padlock for https and a Local badge for
     this machine. */
  url: {
    flex: 1,
    minWidth: 0,
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    height: '32px',
    margin: `0 ${tokens.spacingHorizontalXS}`,
    padding: '0 6px 0 12px',
    borderRadius: '999px',
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
    transitionProperty: 'border-color, box-shadow',
    transitionDuration: tokens.durationFast,
    ':hover': { ...shorthands.borderColor(tokens.colorNeutralStroke1Hover) },
    ':focus-within': {
      ...shorthands.borderColor(tokens.colorBrandStroke1),
      boxShadow: `0 0 0 3px color-mix(in srgb, ${tokens.colorBrandStroke1} 22%, transparent)`,
    },
  },
  urlInput: {
    flex: 1,
    minWidth: 0,
    height: '100%',
    padding: 0,
    border: 'none',
    outline: 'none',
    background: 'transparent',
    color: tokens.colorNeutralForeground1,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    '::placeholder': { color: tokens.colorNeutralForeground4, fontFamily: tokens.fontFamilyBase },
  },
  urlIcon: { display: 'flex', flex: 'none', color: tokens.colorNeutralForeground3 },
  urlSecure: { color: tokens.colorPaletteGreenForeground1 },
  badge: {
    display: 'inline-flex',
    alignItems: 'center',
    flex: 'none',
    height: '20px',
    padding: '0 8px',
    borderRadius: '999px',
    fontSize: '10.5px',
    fontWeight: tokens.fontWeightSemibold,
    letterSpacing: '0.02em',
    color: tokens.colorPaletteGreenForeground1,
    backgroundColor: tokens.colorPaletteGreenBackground1,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorPaletteGreenBorder1}`,
  },
  frameWrap: { flex: 1, minHeight: 0, position: 'relative', display: 'flex', justifyContent: 'center', backgroundColor: '#fff' },
  frameBox: { position: 'relative', width: '100%', height: '100%', flex: 'none' },
  /* A preview size: the page as a centred column, at most the pane's width. */
  frameBoxSized: { maxWidth: '100%', backgroundColor: '#fff', boxShadow: `0 0 0 1px ${tokens.colorNeutralStroke2}` },
  deviceOn: { color: tokens.colorBrandForeground1 },
  deviceBar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minHeight: '26px',
    padding: `2px ${tokens.spacingHorizontalM}`,
    fontSize: tokens.fontSizeBase100,
    color: tokens.colorNeutralForeground3,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  notice: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalXS} ${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalM}`,
    color: tokens.colorPaletteDarkOrangeForeground1,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  frame: { position: 'absolute', inset: 0, width: '100%', height: '100%', border: 'none' },
  frameHidden: { visibility: 'hidden' },
  frameNative: { backgroundColor: tokens.colorNeutralBackground2 },
  blank: {
    position: 'absolute',
    inset: 0,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalL,
    padding: tokens.spacingHorizontalXL,
    textAlign: 'center',
    overflowY: 'auto',
    backgroundColor: tokens.colorNeutralBackground2,
    color: tokens.colorNeutralForeground3,
  },
  tile: {
    width: '64px',
    height: '64px',
    borderRadius: '20px',
    display: 'grid',
    placeItems: 'center',
    fontSize: '32px',
    color: tokens.colorNeutralForeground2,
    backgroundColor: tokens.colorNeutralBackground1,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  blankText: { display: 'flex', flexDirection: 'column', gap: '4px', alignItems: 'center' },
  blankTitle: { color: tokens.colorNeutralForeground1 },
  recents: { display: 'flex', flexDirection: 'column', gap: '2px', width: '100%', maxWidth: '320px' },
  recent: {
    display: 'flex',
    alignItems: 'center',
    gap: '10px',
    width: '100%',
    height: '36px',
    padding: '0 10px',
    border: 'none',
    borderRadius: '10px',
    background: 'transparent',
    color: tokens.colorNeutralForeground3,
    font: 'inherit',
    cursor: 'pointer',
    transitionProperty: 'background-color',
    transitionDuration: tokens.durationFaster,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  recentUrl: {
    flex: 1,
    minWidth: 0,
    textAlign: 'left',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
  },
  recentHost: { color: tokens.colorNeutralForeground1 },
  recentWhen: { flex: 'none', fontSize: tokens.fontSizeBase100, color: tokens.colorNeutralForeground3 },
  chips: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS, justifyContent: 'center' },
  hint: {
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    color: tokens.colorNeutralForeground3,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },

  /* ── Dialog lists ── */
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, marginTop: tokens.spacingVerticalS },
  row: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, minWidth: 0 },
  mono: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0, flex: 1 },
  muted: { color: tokens.colorNeutralForeground3 },
  statusGrid: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, marginTop: tokens.spacingVerticalXS },
  statusRow: { display: 'grid', gridTemplateColumns: '128px minmax(0, 1fr)', alignItems: 'baseline', gap: tokens.spacingHorizontalM },
  statusValue: { minWidth: 0, display: 'flex', fontSize: tokens.fontSizeBase300 },
  statusList: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS, minWidth: 0 },
  inlineLink: { padding: 0, minWidth: 0, height: 'auto', verticalAlign: 'baseline', color: tokens.colorBrandForegroundLink },
  warn: { color: tokens.colorPaletteDarkOrangeForeground1 },
  ok: { color: tokens.colorPaletteGreenForeground1 },
});

/* ── Browser pane ─────────────────────────────────────────────────────────
 * Pages beside the session, in tabs, for what the project serves: a dev
 * server on localhost most of all. On the web each tab is an iframe, so a
 * site that refuses to be shown inside another page (most big ones do) stays
 * blank; "Open in your browser" is always one click away for those. */

const LOCAL_URL = /\bhttps?:\/\/(?:localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)(?::\d{2,5})?(?:\/[^\s'"`)]*)?/g;

/* Local addresses this session has printed (command output, the terminal),
   newest first, so a dev server that just started is one click away. */
export function localUrlsIn(turns: CodeTurn[], extra: string[] = []): string[] {
  const seen = new Set<string>();
  const add = (text: string) => {
    for (const m of text.match(LOCAL_URL) ?? []) seen.add(m.replace('0.0.0.0', 'localhost').replace(/[.,]$/, ''));
  };
  extra.forEach(add);
  for (const t of turns) for (const it of t.items) if (it.k === 'tool') add(it.output.join('\n'));
  return [...seen].reverse().slice(0, 6);
}

/* Pages the agent opened with code_browser (coding/tools.py), newest last,
   from requests still running: those open in the pane at once, even over a
   page already showing there. */
export function browserCallsIn(turns: CodeTurn[]): string[] {
  const out: string[] = [];
  for (const t of turns)
    for (const it of t.items)
      if (it.k === 'tool' && it.name === 'code_browser') {
        const url = normalise(String((it.args as Record<string, unknown>)?.url ?? ''));
        if (/^https?:\/\//i.test(url)) out.push(url);
      }
  return out;
}

function normalise(raw: string): string {
  const text = raw.trim();
  if (!text) return '';
  /* "5173", ":5173" or "5173/docs": a port on this machine. */
  const port = text.match(/^:?(\d{2,5})(\/.*)?$/);
  if (port) return `http://localhost:${port[1]}${port[2] ?? ''}`;
  if (/^(localhost|127\.0\.0\.1)(:\d+)?/.test(text)) return `http://${text}`;
  if (!/^[a-z]+:\/\//i.test(text)) return `https://${text}`;
  return text;
}

/* Overlays drawn by the page (menus, dialogs, pickers) can't sit above a
   native view, so the view steps aside while one covers it. */
const OVERLAYS = '[role=dialog],[role=menu],[role=listbox],[role=alertdialog]';
function covered(rect: DOMRect, own: Element): boolean {
  for (const el of document.querySelectorAll(OVERLAYS)) {
    if (own.contains(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width && r.height && r.left < rect.right && r.right > rect.left && r.top < rect.bottom && r.bottom > rect.top) return true;
  }
  return false;
}

/* In the desktop app the pane is a real browser: one native view per tab
   (lib/nativeBrowser.ts), the shown one laid over this pane's frame area. It
   follows the area as it moves or resizes; every view closes with the pane. */
function useNativeView(
  frame: React.RefObject<HTMLDivElement>,
  tab: string,
  url: string,
  onNav: (n: native.Nav) => void,
  onTitle: (t: { tab: string; title: string }) => void,
) {
  const nav = useRef(onNav);
  nav.current = onNav;
  const title = useRef(onTitle);
  title.current = onTitle;
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!native.available()) return undefined;
    let off: (() => void) | undefined;
    let offTitle: (() => void) | undefined;
    void native.onNav((n) => nav.current(n)).then((u) => (off = u));
    void native.onTitle((t) => title.current(t)).then((u) => (offTitle = u));
    return () => {
      off?.();
      offTitle?.();
      void native.close().catch(() => undefined);
    };
  }, []);
  useEffect(() => {
    const el = frame.current;
    if (!native.available() || !el) return undefined;
    const rectOf = () => {
      const r = el.getBoundingClientRect();
      return { x: r.left, y: r.top, width: r.width, height: r.height };
    };
    setError(null);
    /* A tab with no page yet shows the empty state: every view steps aside. */
    if (!url) {
      void native.bounds(tab, rectOf(), false).catch(() => undefined);
      return undefined;
    }
    native.open(tab, url, rectOf()).catch((e) => setError(String(e)));
    let last = '';
    const sync = () => {
      const r = el.getBoundingClientRect();
      const visible = r.width > 4 && r.height > 4 && document.visibilityState === 'visible' && !covered(r, el.closest('aside') ?? el);
      const key = `${r.left},${r.top},${r.width},${r.height},${visible}`;
      if (key === last) return;
      last = key;
      void native.bounds(tab, rectOf(), visible).catch(() => undefined);
    };
    const timer = window.setInterval(sync, 150);
    window.addEventListener('resize', sync);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('resize', sync);
    };
  }, [frame, tab, url]);
  return error;
}

/* One tab: its own history (used by the iframe; the native view keeps its
   own), where the real browser says it is, its page title, and whether it is
   loading. */
type Tab = { id: string; history: string[]; at: number; shown: string; title: string; loading: boolean; nonce: number };
const MAX_TABS = 8;
let tabSeq = 0;
function makeTab(url?: string): Tab {
  tabSeq += 1;
  return { id: `t${Date.now().toString(36)}${tabSeq}`, history: url ? [url] : [], at: url ? 0 : -1, shown: '', title: '', loading: !!url, nonce: 0 };
}
const pageOf = (t: Tab) => (t.at >= 0 ? t.history[t.at] : '');
const addressOf = (t: Tab) => t.shown || pageOf(t);
const isLocal = (u: string) => /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])([:/]|$)/i.test(u);
const bare = (u: string) => u.replace(/^https?:\/\//, '').replace(/\/$/, '');
const originOf = (u: string) => {
  try {
    return new URL(u).origin;
  } catch {
    return '';
  }
};

/* Small things kept on this device: recent local addresses (offered on an
   empty page in later sessions too), each session's tabs, the device size and
   whether to reload after edits. Storage may be missing or full; each is only
   a convenience. */
function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw == null ? fallback : (JSON.parse(raw) as T);
  } catch {
    return fallback;
  }
}
function writeJson(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* Private mode or full storage. */
  }
}
const RECENT_KEY = 'code.browser.recent';
function readRecent(): string[] {
  const v = readJson<unknown>(RECENT_KEY, []);
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string').slice(0, 6) : [];
}
function remember(url: string) {
  if (isLocal(url)) writeJson(RECENT_KEY, [url, ...readRecent().filter((u) => u !== url)].slice(0, 6));
}
/* Tabs per session, the 30 most recently used sessions. */
const TABS_KEY = 'code.browser.tabs';
type SavedTabs = Record<string, { pages: string[]; active: number; at: number }>;
function readTabs(session: string): { pages: string[]; active: number } | null {
  const all = readJson<SavedTabs>(TABS_KEY, {});
  const it = all && typeof all === 'object' ? all[session] : undefined;
  if (!it || !Array.isArray(it.pages)) return null;
  const pages = it.pages.filter((p) => typeof p === 'string' && /^https?:\/\//i.test(p)).slice(0, MAX_TABS);
  return { pages, active: Number.isInteger(it.active) ? it.active : 0 };
}
function writeTabs(session: string, pages: string[], active: number) {
  const all = readJson<SavedTabs>(TABS_KEY, {});
  const next: SavedTabs = { ...(all && typeof all === 'object' ? all : {}), [session]: { pages, active, at: Date.now() } };
  const keep = Object.entries(next)
    .sort((a, b) => (b[1]?.at ?? 0) - (a[1]?.at ?? 0))
    .slice(0, 30);
  writeJson(TABS_KEY, Object.fromEntries(keep));
}

/* Preview widths. A size wider than the pane is shown at the pane's width
   (the real view can't hang outside the pane), and says so. */
type Device = 'fit' | 'desktop' | 'tablet' | 'phone';
const DEVICES: Record<Device, { label: string; width: number | null; icon: JSX.Element; small: JSX.Element }> = {
  fit: { label: 'Fit to pane', width: null, icon: <ArrowAutofitWidth20Regular />, small: <ArrowAutofitWidth20Regular /> },
  desktop: { label: 'Desktop', width: 1280, icon: <Desktop20Regular />, small: <Desktop16Regular /> },
  tablet: { label: 'Tablet', width: 768, icon: <Tablet20Regular />, small: <Tablet16Regular /> },
  phone: { label: 'Phone', width: 390, icon: <Phone20Regular />, small: <Phone16Regular /> },
};
const DEVICE_KEY = 'code.browser.device';
const RELOAD_KEY = 'code.browser.reloadOnEdit';

/* A tab's site icon, or a dot while there is none (no page, or the site has
   no /favicon.ico). */
function TabIcon({ page }: { page: string }) {
  const s = useStyles();
  const origin = originOf(page);
  const [failed, setFailed] = useState<string | null>(null);
  if (!origin || failed === origin) return <span className={mergeClasses(s.tabDot, isLocal(page) && s.tabDotLocal)} aria-hidden="true" />;
  return <img className={s.favicon} src={`${origin}/favicon.ico`} alt="" width={14} height={14} onError={() => setFailed(origin)} />;
}

const mod = /Mac|iPhone|iPad/.test(typeof navigator === 'undefined' ? '' : navigator.platform) ? '⌘' : 'Ctrl+';

export function BrowserPane({
  overlay,
  suggestions,
  start,
  sessionId,
  editTick,
  onSendToChat,
  onClose,
}: {
  overlay: boolean;
  suggestions: string[];
  /** Opens on this address (a dev server that just started, or a page the
   *  agent asked to show); a later one opens in a tab of its own. */
  start?: string;
  /** Tabs are kept per session, on this device. */
  sessionId?: string;
  /** Changes when a request finishes having edited files: with "Reload after
   *  edits" on, local pages reload. */
  editTick?: number;
  /** "Send to chat": a picture of the page, for the composer. */
  onSendToChat?: (picture: File, address: string) => void;
  onClose: () => void;
}) {
  const s = useStyles();
  const pane = usePaneWidth('code.browser', 560, 320, 1100);
  const real = native.available();
  const init = useRef<{ tabs: Tab[]; active: string } | null>(null);
  if (!init.current) {
    const saved = sessionId ? readTabs(sessionId) : null;
    let ts = (saved?.pages ?? []).map((p) => makeTab(p));
    let active = ts[saved?.active ?? 0]?.id ?? ts[0]?.id;
    if (start) {
      const hit = ts.find((t) => pageOf(t) === start);
      if (hit) active = hit.id;
      else {
        const t = makeTab(start);
        ts = [...ts.slice(0, MAX_TABS - 1), t];
        active = t.id;
      }
    }
    if (!ts.length) ts = [makeTab()];
    init.current = { tabs: ts, active: active ?? ts[0].id };
  }
  const [tabs, setTabs] = useState<Tab[]>(init.current.tabs);
  const [activeId, setActiveId] = useState(init.current.active);
  const tab = tabs.find((t) => t.id === activeId) ?? tabs[0];
  const url = pageOf(tab);
  /* In the real browser the address follows the page (links, redirects);
     the requested address is only what was asked for. */
  const address = addressOf(tab);
  const [typed, setTyped] = useState(address);
  const [recent, setRecent] = useState(readRecent);
  const [device, setDevice] = useState<Device>(() => {
    const d = readJson<string>(DEVICE_KEY, 'fit');
    return d in DEVICES ? (d as Device) : 'fit';
  });
  const [reloadOnEdit, setReloadOnEdit] = useState(() => readJson<boolean>(RELOAD_KEY, false) === true);
  const [capturing, setCapturing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [dragId, setDragId] = useState<string | null>(null);
  const [wrapWidth, setWrapWidth] = useState(0);
  const frame = useRef<HTMLDivElement>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const addressInput = useRef<HTMLInputElement>(null);

  const update = (id: string, fn: (t: Tab) => Tab) => setTabs((ts) => ts.map((t) => (t.id === id ? fn(t) : t)));
  const nativeError = useNativeView(
    frame,
    tab.id,
    url,
    (n) => update(n.tab, (t) => ({ ...t, shown: n.url, loading: n.loading })),
    (n) => update(n.tab, (t) => ({ ...t, title: n.title })),
  );
  useEffect(() => setTyped(address), [address, activeId]);
  useEffect(() => {
    if (!url) return;
    remember(url);
    setRecent(readRecent());
  }, [url]);
  useEffect(() => writeJson(DEVICE_KEY, device), [device]);
  useEffect(() => writeJson(RELOAD_KEY, reloadOnEdit), [reloadOnEdit]);
  /* Keep this session's tabs: where each one is now, and which is shown. */
  const savedKey = tabs.map(addressOf).join('\n') + `\n${activeId}`;
  useEffect(() => {
    if (!sessionId) return;
    const open = tabs.filter((t) => addressOf(t));
    writeTabs(sessionId, open.map(addressOf), Math.max(0, open.findIndex((t) => t.id === activeId)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, savedKey]);
  /* How wide the frame area is, to say when a preview size doesn't fit. */
  useEffect(() => {
    const el = wrap.current;
    if (!el || typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver(() => setWrapWidth(el.clientWidth));
    ro.observe(el);
    setWrapWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  const navigate = (id: string, next: string) =>
    update(id, (t) => ({ ...t, history: [...t.history.slice(0, t.at + 1), next], at: t.at + 1, shown: '', title: '', loading: true }));
  const go = (raw: string) => {
    const next = normalise(raw);
    if (next) navigate(tab.id, next);
  };
  const openTab = (next?: string) => {
    if (tabs.length >= MAX_TABS) {
      if (next) navigate(tab.id, next);
      return;
    }
    const t = makeTab(next);
    setTabs((ts) => [...ts, t]);
    setActiveId(t.id);
    if (!next) requestAnimationFrame(() => addressInput.current?.focus());
  };
  const closeTab = (id: string) => {
    if (real) void native.close(id).catch(() => undefined);
    const i = tabs.findIndex((t) => t.id === id);
    const rest = tabs.filter((t) => t.id !== id);
    if (!rest.length) {
      const t = makeTab();
      setTabs([t]);
      setActiveId(t.id);
      return;
    }
    setTabs(rest);
    if (id === activeId) setActiveId(rest[Math.min(i, rest.length - 1)].id);
  };
  const moveTab = (from: string, to: string) =>
    setTabs((ts) => {
      const a = ts.findIndex((t) => t.id === from);
      const b = ts.findIndex((t) => t.id === to);
      if (a < 0 || b < 0 || a === b) return ts;
      const next = [...ts];
      const [it] = next.splice(a, 1);
      next.splice(b, 0, it);
      return next;
    });

  /* A new start address: show it where it already is, in this tab when the
     tab is empty or on the same site, otherwise in a new tab. */
  const lastStart = useRef(start);
  useEffect(() => {
    if (!start || start === lastStart.current) return;
    lastStart.current = start;
    const open = tabs.find((t) => pageOf(t) === start || t.shown === start);
    if (open) setActiveId(open.id);
    else if (!url || originOf(url) === originOf(start)) navigate(tab.id, start);
    else openTab(start);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [start]);

  const reloadTab = (t: Tab) => (real ? void native.go(t.id, 'reload') : update(t.id, (x) => ({ ...x, nonce: x.nonce + 1, loading: true })));
  /* Primnox finished editing files: reload the local pages, if asked to. */
  const lastTick = useRef(editTick);
  useEffect(() => {
    if (editTick === lastTick.current) return;
    lastTick.current = editTick;
    if (!reloadOnEdit) return;
    tabs.filter((t) => isLocal(addressOf(t))).forEach(reloadTab);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editTick]);

  const back = () => (real ? void native.go(tab.id, 'back') : update(tab.id, (t) => ({ ...t, at: t.at - 1, title: '', loading: true })));
  const forward = () => (real ? void native.go(tab.id, 'forward') : update(tab.id, (t) => ({ ...t, at: t.at + 1, title: '', loading: true })));
  const stop = () => {
    void native.go(tab.id, 'stop');
    update(tab.id, (t) => ({ ...t, loading: false }));
  };

  const sendToChat = async () => {
    if (!url || !onSendToChat || capturing) return;
    setCapturing(true);
    setNotice(null);
    try {
      const picture = real ? await captureNative(tab.id) : await captureRegion(frame.current!);
      const name = `${bare(address).replace(/[^a-z0-9.-]+/gi, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'page'}.jpg`;
      onSendToChat(new File([picture], name, { type: picture.type || 'image/jpeg' }), address);
    } catch (e) {
      const why = e instanceof Error ? e.message : String(e);
      setNotice(/denied|NotAllowed|Permission/i.test(why) ? 'No picture taken: sharing the tab was cancelled.' : why);
    } finally {
      setCapturing(false);
    }
  };

  /* Shortcuts while the pane has focus (a click into the page itself gives the
     page the keys). Ctrl+R here reloads the tab, not the app. */
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
    const k = e.key.toLowerCase();
    if (k === 'l') {
      addressInput.current?.focus();
      addressInput.current?.select();
    } else if (k === 't' && !e.shiftKey) openTab();
    else if (k === 'w' && !e.shiftKey) closeTab(tab.id);
    else if (k === 'r' && !e.shiftKey && url) reloadTab(tab);
    else if (e.key === 'Tab' && tabs.length > 1) {
      const i = tabs.findIndex((t) => t.id === tab.id);
      setActiveId(tabs[(i + (e.shiftKey ? tabs.length - 1 : 1)) % tabs.length].id);
    } else return;
    e.preventDefault();
    e.stopPropagation();
  };

  const local = isLocal(address);
  const secure = /^https:/i.test(address);
  const offers = [...new Set([...suggestions, ...recent])].slice(0, 6);
  const size = DEVICES[device];
  const tooWide = !!size.width && wrapWidth > 0 && size.width > wrapWidth;

  return (
    <aside
      className={mergeClasses(s.pane, overlay && s.paneOverlay)}
      style={overlay ? undefined : { width: pane.width, maxWidth: '60%', position: 'relative' }}
      aria-label="Browser"
      onKeyDown={onKeyDown}
    >
      {!overlay && <ResizeHandle pane={pane} edge="left" label="Resize browser" />}
      <div className={s.tabStrip} role="tablist" aria-label="Browser tabs">
        {tabs.map((t) => {
          const page = addressOf(t);
          const on = t.id === tab.id;
          const name = t.title || (page ? bare(page) : 'New tab');
          return (
            <div
              key={t.id}
              className={mergeClasses('pnx-pop', s.tab, on && s.tabOn, dragId === t.id && s.tabDragging)}
              draggable
              onDragStart={(e) => {
                setDragId(t.id);
                e.dataTransfer.effectAllowed = 'move';
                e.dataTransfer.setData('text/plain', page || t.id);
              }}
              onDragOver={(e) => {
                if (!dragId) return;
                e.preventDefault();
                if (dragId !== t.id) moveTab(dragId, t.id);
              }}
              onDrop={(e) => e.preventDefault()}
              onDragEnd={() => setDragId(null)}
              onAuxClick={(e) => {
                if (e.button === 1) closeTab(t.id);
              }}
            >
              <button
                type="button"
                role="tab"
                aria-selected={on}
                className={s.tabButton}
                title={page ? `${name}\n${page}` : 'New tab'}
                onClick={() => setActiveId(t.id)}
              >
                <TabIcon page={page} />
                <span className={s.tabLabel}>{name}</span>
              </button>
              <Button
                appearance="subtle"
                size="small"
                className={s.tabClose}
                icon={<Dismiss12Regular className="pnx-i-close" />}
                aria-label={`Close ${name}`}
                title={`Close tab (${mod}W)`}
                onClick={() => closeTab(t.id)}
              />
            </div>
          );
        })}
        <Tooltip content={tabs.length >= MAX_TABS ? `Up to ${MAX_TABS} tabs` : `New tab (${mod}T)`} relationship="label">
          <Button
            appearance="subtle"
            size="small"
            className={s.newTab}
            icon={<Add16Regular className="pnx-i-add" />}
            disabled={tabs.length >= MAX_TABS}
            onClick={() => openTab()}
          />
        </Tooltip>
      </div>
      <div className={s.bar}>
        <Tooltip content="Back" relationship="label">
          <Button
            appearance="subtle"
            icon={<ArrowLeft20Regular className="pnx-i-back" />}
            disabled={real ? !url : tab.at <= 0}
            onClick={back}
          />
        </Tooltip>
        <Tooltip content="Forward" relationship="label">
          <Button
            appearance="subtle"
            icon={<ArrowRight20Regular className="pnx-i-forward" />}
            disabled={real ? !url : tab.at >= tab.history.length - 1}
            onClick={forward}
          />
        </Tooltip>
        {real && tab.loading && url ? (
          <Tooltip content="Stop loading" relationship="label">
            <Button appearance="subtle" icon={<Dismiss20Regular className="pnx-i-close" />} onClick={stop} />
          </Tooltip>
        ) : (
          <Tooltip content={`Reload (${mod}R)`} relationship="label">
            <Button appearance="subtle" icon={<ArrowClockwise20Regular className="pnx-i-reload" />} disabled={!url} onClick={() => reloadTab(tab)} />
          </Tooltip>
        )}
        <form
          className={s.url}
          onSubmit={(e) => {
            e.preventDefault();
            go(typed);
          }}
        >
          <span className={mergeClasses(s.urlIcon, secure && s.urlSecure)} aria-hidden="true">
            {secure ? <LockClosed16Regular className="pnx-i-lock" /> : <Globe16Regular />}
          </span>
          <input
            ref={addressInput}
            className={s.urlInput}
            value={typed}
            placeholder="localhost:5173, or any address"
            aria-label="Address"
            title={`Address (${mod}L)`}
            spellCheck={false}
            autoComplete="off"
            onChange={(e) => setTyped(e.target.value)}
            onFocus={(e) => e.target.select()}
          />
          {local && (
            <span className={mergeClasses('pnx-pop', s.badge)} title="Served from this machine">
              Local
            </span>
          )}
        </form>
        <Menu positioning="below-end">
          <Tooltip content={`Preview size: ${size.label}`} relationship="label">
            <MenuTrigger disableButtonEnhancement>
              <Button appearance={device === 'fit' ? 'subtle' : 'transparent'} icon={size.icon} className={mergeClasses(device !== 'fit' && s.deviceOn)} />
            </MenuTrigger>
          </Tooltip>
          <MenuPopover>
            <MenuList
              checkedValues={{ device: [device] }}
              onCheckedValueChange={(_, d) => d.checkedItems[0] && setDevice(d.checkedItems[0] as Device)}
            >
              {(Object.keys(DEVICES) as Device[]).map((d) => (
                <MenuItemRadio key={d} name="device" value={d} icon={DEVICES[d].small} secondaryContent={DEVICES[d].width ? `${DEVICES[d].width} px` : undefined}>
                  {DEVICES[d].label}
                </MenuItemRadio>
              ))}
            </MenuList>
          </MenuPopover>
        </Menu>
        {onSendToChat && (
          <Tooltip content={real ? 'Send a picture of this page to the chat' : 'Send a picture of this page to the chat (asks to share this tab)'} relationship="label">
            <Button
              appearance="subtle"
              icon={capturing ? <GooSpinner size="extra-tiny" /> : <ImageArrowForward20Regular className="pnx-i-send" />}
              disabled={!url || capturing}
              onClick={() => void sendToChat()}
            />
          </Tooltip>
        )}
        <Menu positioning="below-end">
          <Tooltip content="More" relationship="label">
            <MenuTrigger disableButtonEnhancement>
              <Button appearance="subtle" icon={<MoreHorizontal20Regular />} />
            </MenuTrigger>
          </Tooltip>
          <MenuPopover>
            <MenuList
              checkedValues={{ options: reloadOnEdit ? ['reload'] : [] }}
              onCheckedValueChange={(_, d) => setReloadOnEdit(d.checkedItems.includes('reload'))}
            >
              <MenuItemLink href={address || '#'} target="_blank" rel="noreferrer" icon={<Open20Regular />} disabled={!url}>
                Open in your browser
              </MenuItemLink>
              <MenuItemCheckbox name="options" value="reload" icon={<ArrowSync16Regular />}>
                Reload local pages after Primnox edits files
              </MenuItemCheckbox>
            </MenuList>
          </MenuPopover>
        </Menu>
        <Tooltip content="Close browser" relationship="label">
          <Button appearance="subtle" icon={<Dismiss20Regular className="pnx-i-close" />} onClick={onClose} />
        </Tooltip>
        {tab.loading && url && <div className="pnx-load-bar" role="progressbar" aria-label="Loading page" />}
      </div>
      {size.width && (
        <div className={s.deviceBar}>
          {size.small}
          <span>
            {size.label} · {size.width} px{tooWide ? ` · the pane is ${wrapWidth} px wide, so it shows at that width: widen the pane to see all of it` : ''}
          </span>
        </div>
      )}
      <div ref={wrap} className={mergeClasses(s.frameWrap, (real || !!size.width) && s.frameNative)}>
        <div
          ref={frame}
          className={mergeClasses(s.frameBox, !!size.width && s.frameBoxSized)}
          style={size.width ? { width: `${size.width}px` } : undefined}
        >
          {!real &&
            tabs.map((t) => {
              const page = pageOf(t);
              return page ? (
                <iframe
                  key={`${t.id}#${page}#${t.nonce}`}
                  className={mergeClasses(s.frame, t.id !== tab.id && s.frameHidden)}
                  src={page}
                  title={t.id === tab.id ? 'Browser' : `Browser tab: ${bare(page)}`}
                  aria-hidden={t.id !== tab.id}
                  tabIndex={t.id === tab.id ? undefined : -1}
                  sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals allow-downloads"
                  onLoad={(e) => {
                    /* A same-origin page can tell its title; others can't. */
                    let title = '';
                    try {
                      title = e.currentTarget.contentDocument?.title ?? '';
                    } catch {
                      title = '';
                    }
                    update(t.id, (x) => ({ ...x, loading: false, title: title || x.title }));
                  }}
                />
              ) : null;
            })}
        </div>
        {url && real && nativeError && (
          <div className={s.blank}>
            <Body1>{nativeError}</Body1>
          </div>
        )}
        {!url && (
          <div className={s.blank}>
            <div className={mergeClasses('pnx-pop', s.tile)} aria-hidden="true">
              <GlobeRegular className="pnx-i-globe" />
            </div>
            <div className={s.blankText}>
              <Body1Strong className={s.blankTitle}>Nothing open yet</Body1Strong>
              <Caption1>Type an address above. A port number on its own means localhost.</Caption1>
            </div>
            {offers.length > 0 && (
              <div className={mergeClasses('pnx-stagger', s.recents)} aria-label="Recent addresses">
                {offers.map((u) => (
                  <button key={u} type="button" className={s.recent} onClick={() => go(u)}>
                    <Globe16Regular className="pnx-i-globe" aria-hidden="true" />
                    <span className={s.recentUrl}>
                      <span className={s.recentHost}>{bare(u).split('/')[0]}</span>
                      {bare(u).includes('/') ? `/${bare(u).split('/').slice(1).join('/')}` : ''}
                    </span>
                    <span className={s.recentWhen}>{suggestions.includes(u) ? 'this session' : 'recent'}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
      {notice && (
        <div className={s.notice} role="status">
          <Caption1>{notice}</Caption1>
          <Button appearance="transparent" size="small" icon={<Dismiss12Regular />} aria-label="Dismiss" onClick={() => setNotice(null)} />
        </div>
      )}
      {!notice && url && !local && !real && (
        <Caption1 className={s.hint}>Many sites refuse to show inside another app. If it stays blank, open it in your browser.</Caption1>
      )}
    </aside>
  );
}

/* ── Rewind ───────────────────────────────────────────────────────────── */

export function RewindDialog({
  sessionId,
  turnId,
  onClose,
  onDone,
  onRestoreConversation,
}: {
  sessionId: string;
  turnId: string | null;
  onClose: () => void;
  onDone: (message: string) => void;
  /** Go back in the conversation to before this request (a new session that
   *  ends there, with the request back in the box). */
  onRestoreConversation?: () => Promise<void>;
}) {
  const s = useStyles();
  const [what, setWhat] = useState<'code' | 'conversation' | 'both'>('code');
  const [files, setFiles] = useState<{ path: string; action: 'restore' | 'delete'; conflict: boolean }[] | null>(null);
  const [force, setForce] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setFiles(null);
    setForce(false);
    setError(null);
    setWhat('code');
    if (!turnId) return;
    api
      .codeRewindPreview(sessionId, turnId)
      .then((r) => setFiles(r.files))
      .catch((e) => setError(codeError(e)));
  }, [sessionId, turnId]);
  const conflicts = files?.filter((f) => f.conflict).length ?? 0;
  const run = async () => {
    if (!turnId) return;
    setBusy(true);
    try {
      if (what !== 'conversation' && files?.length) {
        const r = await api.codeRewind(sessionId, turnId, force);
        onDone(
          `Rewound ${r.restored.length} ${r.restored.length === 1 ? 'file' : 'files'}${
            r.skipped.length ? `; left ${r.skipped.length} you changed since` : ''
          }.`,
        );
      }
      if (what !== 'code') await onRestoreConversation?.();
      onClose();
    } catch (e) {
      setError(codeError(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={!!turnId} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface style={{ maxWidth: 520 }}>
        <DialogBody>
          <DialogTitle>Rewind to before this request</DialogTitle>
          <DialogContent>
            {onRestoreConversation && (
              <RadioGroup value={what} onChange={(_, d) => setWhat(d.value as typeof what)} aria-label="What to rewind">
                <Radio value="code" label="Restore code" disabled={!!files && !files.length} />
                <Radio value="conversation" label="Restore conversation" />
                <Radio value="both" label="Restore code and conversation" disabled={!!files && !files.length} />
              </RadioGroup>
            )}
            <Body1 className={s.muted}>
              {what === 'conversation'
                ? 'Opens a new session that ends just before this request, with the request back in the box to change and send again. Files stay as they are; this session is kept.'
                : 'Puts back every file Primnox edited in this request and the ones after it. Changes made by commands it ran can’t be undone this way.' +
                  (what === 'both' ? ' Then opens a new session that ends just before this request, with the request back in the box.' : '')}
            </Body1>
            {error && <Body1 className={s.warn}>{error}</Body1>}
            {!files && !error && <GooSpinner size="small" label="Checking the files…" />}
            {files && !files.length && what !== 'conversation' && <Body1>Nothing to undo: Primnox didn't edit any files from here on.</Body1>}
            {files && files.length > 0 && what !== 'conversation' && (
              <div className={s.list}>
                {files.map((f) => (
                  <div key={f.path} className={s.row}>
                    <span className={s.mono} title={f.path}>
                      {f.path}
                    </span>
                    <Caption1 className={f.conflict ? s.warn : s.muted}>
                      {f.conflict ? 'changed since' : f.action === 'delete' ? 'remove (new file)' : 'restore'}
                    </Caption1>
                  </div>
                ))}
              </div>
            )}
            {conflicts > 0 && what !== 'conversation' && (
              <Checkbox
                style={{ marginTop: tokens.spacingVerticalS }}
                checked={force}
                onChange={(_, d) => setForce(!!d.checked)}
                label={`Also undo ${conflicts === 1 ? 'the file' : `the ${conflicts} files`} changed since (loses those changes)`}
              />
            )}
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button appearance="primary" disabled={busy || (what !== 'conversation' && !files?.length)} onClick={() => void run()}>
              {busy ? 'Rewinding…' : what === 'code' ? 'Restore code' : what === 'conversation' ? 'Restore conversation' : 'Restore both'}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/* ── Review ───────────────────────────────────────────────────────────── */

type Commit = { sha: string; short: string; subject: string; author: string; when: string };

/** /review: pick what to review, as in Codex. Read-only; findings by priority. */
export function ReviewDialog({
  sessionId,
  open,
  onClose,
  onReview,
}: {
  sessionId: string;
  open: boolean;
  onClose: () => void;
  onReview: (prompt: string) => void;
}) {
  const s = useStyles();
  const [kind, setKind] = useState<ReviewTarget['kind']>('uncommitted');
  const [branches, setBranches] = useState<string[] | null>(null);
  const [base, setBase] = useState<string | null>(null);
  const [commits, setCommits] = useState<Commit[] | null>(null);
  const [sha, setSha] = useState<string | null>(null);
  const [custom, setCustom] = useState('');
  useEffect(() => {
    if (!open) return;
    setKind('uncommitted');
    setCustom('');
    api
      .codeBranches(sessionId)
      .then((r) => {
        const others = r.branches.filter((b) => b !== r.current);
        setBranches(others);
        setBase(likelyBase(r.branches, r.current));
      })
      .catch(() => setBranches([]));
    api
      .codeCommits(sessionId)
      .then((r) => {
        setCommits(r.commits);
        setSha(r.commits[0]?.sha ?? null);
      })
      .catch(() => setCommits([]));
  }, [open, sessionId]);
  const commit = commits?.find((c) => c.sha === sha);
  const target: ReviewTarget | null =
    kind === 'uncommitted'
      ? { kind }
      : kind === 'base'
        ? base ? { kind, branch: base } : null
        : kind === 'commit'
          ? commit ? { kind, sha: commit.sha, subject: commit.subject } : null
          : custom.trim() ? { kind, instructions: custom } : null;
  const go = () => {
    if (!target) return;
    onReview(reviewPrompt(target));
    onClose();
  };
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface style={{ maxWidth: 520 }}>
        <DialogBody>
          <DialogTitle>Review</DialogTitle>
          <DialogContent>
            <Body1 className={s.muted}>
              Primnox reads the changes and lists what it finds, most serious first. Nothing is changed.
            </Body1>
            <RadioGroup
              style={{ marginTop: tokens.spacingVerticalS }}
              value={kind}
              onChange={(_, d) => setKind(d.value as ReviewTarget['kind'])}
              aria-label="What to review"
            >
              <Radio value="uncommitted" label="Uncommitted changes" />
              <Radio value="base" label="Against a base branch, like a pull request" disabled={!!branches && !branches.length} />
              <Radio value="commit" label="A commit" disabled={!!commits && !commits.length} />
              <Radio value="custom" label="Custom instructions" />
            </RadioGroup>
            {kind === 'base' && branches && branches.length > 0 && (
              <Dropdown
                aria-label="Base branch"
                style={{ marginTop: tokens.spacingVerticalS, width: '100%' }}
                value={base ?? ''}
                selectedOptions={base ? [base] : []}
                onOptionSelect={(_, d) => setBase(d.optionValue ?? null)}
              >
                {branches.map((b) => (
                  <Option key={b} value={b}>
                    {b}
                  </Option>
                ))}
              </Dropdown>
            )}
            {kind === 'commit' && commits && commits.length > 0 && (
              <Dropdown
                aria-label="Commit"
                style={{ marginTop: tokens.spacingVerticalS, width: '100%' }}
                value={commit ? `${commit.short} ${commit.subject}` : ''}
                selectedOptions={sha ? [sha] : []}
                onOptionSelect={(_, d) => setSha(d.optionValue ?? null)}
              >
                {commits.map((c) => (
                  <Option key={c.sha} value={c.sha} text={`${c.short} ${c.subject}`}>
                    <span className={s.row} style={{ width: '100%' }}>
                      <span className={s.mono} style={{ flex: 'none' }}>{c.short}</span>
                      <span style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{c.subject}</span>
                      <Caption1 className={s.muted}>{c.when}</Caption1>
                    </span>
                  </Option>
                ))}
              </Dropdown>
            )}
            {kind === 'custom' && (
              <Textarea
                aria-label="Review instructions"
                style={{ marginTop: tokens.spacingVerticalS, width: '100%' }}
                placeholder="For example: check the new upload code for security problems"
                value={custom}
                onChange={(_, d) => setCustom(d.value)}
                resize="vertical"
              />
            )}
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button appearance="primary" disabled={!target} onClick={go}>
              Start review
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/* ── Status ───────────────────────────────────────────────────────────── */

const kb = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n));

/** /status: what this session is working with, as Claude Code's and Codex's
 *  /status show it: where, which branch, how it may act, how full the
 *  context is, and which project files steer it. */
export function StatusDialog({
  sessionId,
  open,
  onClose,
  folder,
  mode,
  git,
  context,
  onRules,
}: {
  sessionId: string;
  open: boolean;
  onClose: () => void;
  folder: string;
  mode: string;
  git: import('../../lib/crs').CodeGitStatus | null;
  context: { tokens: number; budget: number; dropped: number; source?: string } | null;
  onRules: () => void;
}) {
  const s = useStyles();
  const [files, setFiles] = useState<{ name: string; chars: number }[] | null>(null);
  const [limit, setLimit] = useState(16000);
  const [rules, setRules] = useState<number | null>(null);
  const [commands, setCommands] = useState<string[] | null>(null);
  useEffect(() => {
    if (!open) return;
    api
      .codeInstructions(sessionId)
      .then((r) => {
        setFiles(r.files ?? (r.file ? [{ name: r.file, chars: 0 }] : []));
        if (r.limit) setLimit(r.limit);
      })
      .catch(() => setFiles([]));
    api.codeRules(sessionId).then((r) => setRules(r.rules.length)).catch(() => setRules(0));
    api.codeCommands(sessionId).then((r) => setCommands(r.commands.map((c) => c.name))).catch(() => setCommands([]));
  }, [open, sessionId]);
  const total = files?.reduce((n, f) => n + f.chars, 0) ?? 0;
  const pct = context ? Math.min(100, Math.round((100 * context.tokens) / context.budget)) : 0;
  const row = (label: string, value: React.ReactNode) => (
    <div className={s.statusRow}>
      <Caption1 className={s.muted}>{label}</Caption1>
      <div className={s.statusValue}>{value}</div>
    </div>
  );
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface style={{ maxWidth: 540 }}>
        <DialogBody>
          <DialogTitle>Session status</DialogTitle>
          <DialogContent>
            <div className={s.statusGrid}>
              {row('Folder', <span className={s.mono} title={folder}>{folder}</span>)}
              {row(
                'Branch',
                git?.repo ? (
                  <span>
                    <span className={s.mono}>{git.branch ?? 'detached'}</span>
                    {git.ahead ? ` · ${git.ahead} ahead` : ''}
                    {git.behind ? ` · ${git.behind} behind` : ''}
                    {` · ${git.files.length ? `${git.files.length}${git.truncated ? '+' : ''} changed ${git.files.length === 1 ? 'file' : 'files'}` : 'no changes'}`}
                  </span>
                ) : (
                  <span className={s.muted}>Not a git repository</span>
                ),
              )}
              {row('Mode', mode)}
              {row(
                'Context',
                context ? (
                  <span>
                    {pct}% full · {kb(context.tokens)} of {kb(context.budget)} tokens
                    {context.dropped > 0 ? ` · ${context.dropped} older ${context.dropped === 1 ? 'turn' : 'turns'} left out` : ''}
                    <Caption1 className={s.muted} style={{ display: 'block' }}>
                      {context.source === 'estimate'
                        ? 'Window size guessed from the model’s name; the provider didn’t say.'
                        : context.source === 'error'
                          ? 'Window size taken from the provider’s “too long” reply.'
                          : context.source
                            ? 'Window size reported by the provider.'
                            : ''}
                    </Caption1>
                  </span>
                ) : (
                  <span className={s.muted}>Nothing sent yet</span>
                ),
              )}
              {row(
                'Instructions',
                files == null ? (
                  <GooSpinner size="extra-tiny" />
                ) : files.length ? (
                  <span className={s.statusList}>
                    {files.map((f) => (
                      <span key={f.name} className={s.row}>
                        <span className={s.mono}>{f.name}</span>
                        {f.chars > 0 && <Caption1 className={s.muted}>{kb(f.chars)} characters</Caption1>}
                      </span>
                    ))}
                    {total > limit && (
                      <Caption1 className={s.warn}>
                        Over the {kb(limit)} characters a session reads; the end is left out.
                      </Caption1>
                    )}
                  </span>
                ) : (
                  <span className={s.muted}>None. /init writes a PRIMNOX.md.</span>
                ),
              )}
              {row(
                'Commands',
                rules == null ? (
                  <GooSpinner size="extra-tiny" />
                ) : (
                  <span>
                    {rules ? `${rules} allowed without asking` : 'Every command asks first'}
                    {' · '}
                    <Button appearance="transparent" size="small" className={s.inlineLink} onClick={onRules}>
                      Manage
                    </Button>
                  </span>
                ),
              )}
              {row(
                'Project commands',
                commands == null ? (
                  <GooSpinner size="extra-tiny" />
                ) : commands.length ? (
                  <span className={s.mono} title={commands.map((c) => `/${c}`).join(' ')} style={{ whiteSpace: 'normal' }}>
                    {commands.map((c) => `/${c}`).join('  ')}
                  </span>
                ) : (
                  <span className={s.muted}>None in .claude/commands or .primnox/commands</span>
                ),
              )}
            </div>
          </DialogContent>
          <DialogActions>
            <Button appearance="primary" onClick={onClose}>
              Done
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/* ── Allowed commands ─────────────────────────────────────────────────── */

export function RulesDialog({ sessionId, open, onClose }: { sessionId: string; open: boolean; onClose: () => void }) {
  const s = useStyles();
  const [rules, setRules] = useState<string[] | null>(null);
  useEffect(() => {
    if (open) api.codeRules(sessionId).then((r) => setRules(r.rules)).catch(() => setRules([]));
  }, [open, sessionId]);
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface style={{ maxWidth: 480 }}>
        <DialogBody>
          <DialogTitle>Commands that run without asking</DialogTitle>
          <DialogContent>
            <Body1 className={s.muted}>
              Added with “Always allow” on a command. Each covers that command with other arguments, never one chained to
              another. Every other command still asks.
            </Body1>
            {rules == null ? (
              <GooSpinner size="small" />
            ) : rules.length ? (
              <div className={s.list}>
                {rules.map((r) => (
                  <div key={r} className={s.row}>
                    <span className={s.mono}>{r}</span>
                    <Tooltip content="Ask again for this command" relationship="label">
                      <Button
                        appearance="subtle"
                        size="small"
                        icon={<Delete16Regular />}
                        onClick={() => api.deleteCodeRule(sessionId, r).then((x) => setRules(x.rules))}
                      />
                    </Tooltip>
                  </div>
                ))}
              </div>
            ) : (
              <Body1 style={{ display: 'block', marginTop: tokens.spacingVerticalS }}>None yet. Every command asks first.</Body1>
            )}
          </DialogContent>
          <DialogActions>
            <Button appearance="primary" onClick={onClose}>
              Done
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/* ── Compact ──────────────────────────────────────────────────────────── */

export const COMPACT_PROMPT =
  'Write a compact summary of this session so it can continue in a fresh one: the goal, what was decided, which files changed and how, where things stand now, and what is left to do. Plain and specific, no preamble.';

export const isCompactTurn = (t: CodeTurn) => t.userText.startsWith(COMPACT_PROMPT);

export function summaryOf(t: CodeTurn): string {
  return t.items
    .filter((it): it is { k: 'text'; text: string } => it.k === 'text')
    .map((it) => it.text)
    .join('\n')
    .trim();
}

/* ── Notify when done ─────────────────────────────────────────────────── */

/* A request that finishes, or stops to ask, while Primnox is in the
   background says so: a system notification when allowed, and a mark in the
   window title until it is looked at again. */
export function useNotifyWhenDone(title: string, turns: CodeTurn[]) {
  const states = useMemo(
    () =>
      turns.map((t) => ({
        id: t.id,
        state: t.items.some((it) => (it.k === 'permission' && !it.resolved) || (it.k === 'question' && !it.answered))
          ? 'waiting'
          : t.status,
      })),
    [turns],
  );
  useNotifyOnChange(title || 'Code session', states, 'Primnox Code');
}

/* The core both Code and Chat use (tracker 7.4): a turn moving to finished,
   failed or waiting-for-you, said while Primnox is in the background. What a
   conversation already held when it opened is not news. */
export function useNotifyOnChange(label: string, states: { id: string; state: string }[], app: string) {
  const seen = useRef<Map<string, string>>(new Map());
  const first = useRef(true);

  useEffect(() => {
    const restore = () => {
      if (document.title.startsWith('● ')) document.title = document.title.slice(2);
    };
    window.addEventListener('focus', restore);
    return () => window.removeEventListener('focus', restore);
  }, []);

  useEffect(() => {
    const events: string[] = [];
    for (const t of states) {
      const before = seen.current.get(t.id);
      if (before !== t.state) {
        seen.current.set(t.id, t.state);
        if (!first.current && before !== undefined) {
          if (t.state === 'completed') events.push('Finished');
          else if (t.state === 'failed') events.push('Stopped with an error');
          else if (t.state === 'waiting') events.push('Needs your approval');
        }
      }
    }
    first.current = false;
    if (events.length) notifyAway(events[events.length - 1], label, app);
  }, [states, label, app]);
}

/* Said only while Primnox is not in front: a system notification when
   allowed, and a mark in the window title until it is looked at again. */
function notifyAway(what: string, label: string, app = 'Primnox Code') {
  if (document.hasFocus()) return;
  if (!document.title.startsWith('● ')) document.title = `● ${document.title}`;
  try {
    if ('Notification' in window && Notification.permission === 'granted') {
      new Notification(`${what} · ${label}`, { body: app, tag: `${app}-${label}` });
    }
  } catch {
    /* no notifications here: the title mark is enough */
  }
}

/* The same for sessions that are not open: the list knows when one of them
   stops to ask, fails, or finishes. The open one is left to
   useNotifyWhenDone, which sees its turns. */
export function useNotifyFromList(sessions: { id: string; title: string; activity?: string | null }[], openId: string | null) {
  const seen = useRef<Map<string, string | null>>(new Map());
  useEffect(() => {
    for (const x of sessions) {
      const now = x.activity ?? null;
      const before = seen.current.has(x.id) ? seen.current.get(x.id)! : undefined;
      seen.current.set(x.id, now);
      if (before === undefined || before === now || x.id === openId) continue;
      const label = x.title || 'Code session';
      if (now === 'waiting') notifyAway('Needs your approval', label);
      else if (now === 'failed') notifyAway('Stopped with an error', label);
      else if (now === null && before === 'working') notifyAway('Finished', label);
    }
  }, [sessions, openId]);
}

/* Asked once, when the person first sends something: a notification nobody
   asked for is worse than none. */
export function askToNotify() {
  try {
    if ('Notification' in window && Notification.permission === 'default') void Notification.requestPermission();
  } catch {
    /* unsupported */
  }
}
