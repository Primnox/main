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
  ArrowClockwise20Regular,
  ArrowLeft20Regular,
  ArrowRight20Regular,
  Delete16Regular,
  Dismiss12Regular,
  Dismiss20Regular,
  Globe16Regular,
  GlobeRegular,
  LockClosed16Regular,
  Open20Regular,
} from '@fluentui/react-icons';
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
    gap: '5px',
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
  badgeDot: { width: '5px', height: '5px', borderRadius: '50%', backgroundColor: 'currentColor', boxShadow: '0 0 6px currentColor' },
  frameWrap: { flex: 1, minHeight: 0, position: 'relative', backgroundColor: '#fff' },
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
    backgroundImage: `radial-gradient(ellipse at 50% 30%, color-mix(in srgb, ${tokens.colorBrandBackground} 8%, transparent), transparent 60%)`,
    color: tokens.colorNeutralForeground3,
  },
  tile: {
    width: '64px',
    height: '64px',
    borderRadius: '20px',
    display: 'grid',
    placeItems: 'center',
    fontSize: '32px',
    color: tokens.colorBrandForeground1,
    background: `radial-gradient(circle at 30% 20%, color-mix(in srgb, ${tokens.colorBrandBackground} 26%, ${tokens.colorNeutralBackground1}), ${tokens.colorNeutralBackground1} 70%)`,
    border: `${tokens.strokeWidthThin} solid color-mix(in srgb, ${tokens.colorBrandStroke1} 35%, transparent)`,
    boxShadow: `0 0 44px -10px color-mix(in srgb, ${tokens.colorBrandBackground} 55%, transparent)`,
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
function useNativeView(frame: React.RefObject<HTMLDivElement>, tab: string, url: string, onNav: (n: native.Nav) => void) {
  const nav = useRef(onNav);
  nav.current = onNav;
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!native.available()) return undefined;
    let off: (() => void) | undefined;
    void native.onNav((n) => nav.current(n)).then((u) => (off = u));
    return () => {
      off?.();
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
   own), where the real browser says it is, and whether it is loading. */
type Tab = { id: string; history: string[]; at: number; shown: string; loading: boolean; nonce: number };
const MAX_TABS = 8;
let tabSeq = 0;
function makeTab(url?: string): Tab {
  tabSeq += 1;
  return { id: `t${Date.now().toString(36)}${tabSeq}`, history: url ? [url] : [], at: url ? 0 : -1, shown: '', loading: !!url, nonce: 0 };
}
const pageOf = (t: Tab) => (t.at >= 0 ? t.history[t.at] : '');
const isLocal = (u: string) => /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])([:/]|$)/i.test(u);
const bare = (u: string) => u.replace(/^https?:\/\//, '').replace(/\/$/, '');
const originOf = (u: string) => {
  try {
    return new URL(u).origin;
  } catch {
    return '';
  }
};

/* Local addresses you opened before, kept on this device so the empty page
   can offer them in a later session too. */
const RECENT_KEY = 'code.browser.recent';
function readRecent(): string[] {
  try {
    const v: unknown = JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]');
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string').slice(0, 6) : [];
  } catch {
    return [];
  }
}
function remember(url: string) {
  if (!isLocal(url)) return;
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify([url, ...readRecent().filter((u) => u !== url)].slice(0, 6)));
  } catch {
    /* Private mode or full storage: the list is only a convenience. */
  }
}

export function BrowserPane({
  overlay,
  suggestions,
  start,
  onClose,
}: {
  overlay: boolean;
  suggestions: string[];
  /** Opens on this address (a dev server that just started, or a page the
   *  agent asked to show); a later one opens in a tab of its own. */
  start?: string;
  onClose: () => void;
}) {
  const s = useStyles();
  const pane = usePaneWidth('code.browser', 560, 320, 1100);
  const real = native.available();
  const first = useRef<Tab | null>(null);
  if (!first.current) first.current = makeTab(start);
  const [tabs, setTabs] = useState<Tab[]>(() => [first.current!]);
  const [activeId, setActiveId] = useState(first.current.id);
  const tab = tabs.find((t) => t.id === activeId) ?? tabs[0];
  const url = pageOf(tab);
  /* In the real browser the address follows the page (links, redirects);
     the requested address is only what was asked for. */
  const address = tab.shown || url;
  const [typed, setTyped] = useState(address);
  const [recent, setRecent] = useState(readRecent);
  const frame = useRef<HTMLDivElement>(null);

  const update = (id: string, fn: (t: Tab) => Tab) => setTabs((ts) => ts.map((t) => (t.id === id ? fn(t) : t)));
  const nativeError = useNativeView(frame, tab.id, url, (n) => update(n.tab, (t) => ({ ...t, shown: n.url, loading: n.loading })));
  useEffect(() => setTyped(address), [address, activeId]);
  useEffect(() => {
    if (!url) return;
    remember(url);
    setRecent(readRecent());
  }, [url]);

  const navigate = (id: string, next: string) =>
    update(id, (t) => ({ ...t, history: [...t.history.slice(0, t.at + 1), next], at: t.at + 1, shown: '', loading: true }));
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

  const back = () => (real ? void native.go(tab.id, 'back') : update(tab.id, (t) => ({ ...t, at: t.at - 1, loading: true })));
  const forward = () => (real ? void native.go(tab.id, 'forward') : update(tab.id, (t) => ({ ...t, at: t.at + 1, loading: true })));
  const reload = () => (real ? void native.go(tab.id, 'reload') : update(tab.id, (t) => ({ ...t, nonce: t.nonce + 1, loading: true })));

  const local = isLocal(address);
  const secure = /^https:/i.test(address);
  const offers = [...new Set([...suggestions, ...recent])].slice(0, 6);

  return (
    <aside
      className={mergeClasses(s.pane, overlay && s.paneOverlay)}
      style={overlay ? undefined : { width: pane.width, maxWidth: '60%', position: 'relative' }}
      aria-label="Browser"
    >
      {!overlay && <ResizeHandle pane={pane} edge="left" label="Resize browser" />}
      <div className={s.tabStrip} role="tablist" aria-label="Browser tabs">
        {tabs.map((t) => {
          const page = t.shown || pageOf(t);
          const on = t.id === tab.id;
          return (
            <div
              key={t.id}
              className={mergeClasses('pnx-pop', s.tab, on && s.tabOn)}
              onAuxClick={(e) => {
                if (e.button === 1) closeTab(t.id);
              }}
            >
              <button
                type="button"
                role="tab"
                aria-selected={on}
                className={s.tabButton}
                title={page || 'New tab'}
                onClick={() => setActiveId(t.id)}
              >
                <span className={mergeClasses(s.tabDot, isLocal(page) && s.tabDotLocal)} aria-hidden="true" />
                <span className={s.tabLabel}>{page ? bare(page) : 'New tab'}</span>
              </button>
              <Button
                appearance="subtle"
                size="small"
                className={s.tabClose}
                icon={<Dismiss12Regular className="pnx-i-close" />}
                aria-label={`Close ${page ? bare(page) : 'new tab'}`}
                onClick={() => closeTab(t.id)}
              />
            </div>
          );
        })}
        <Tooltip content={tabs.length >= MAX_TABS ? `Up to ${MAX_TABS} tabs` : 'New tab'} relationship="label">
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
        <Tooltip content="Reload" relationship="label">
          <Button appearance="subtle" icon={<ArrowClockwise20Regular className="pnx-i-reload" />} disabled={!url} onClick={reload} />
        </Tooltip>
        <form
          className={s.url}
          onSubmit={(e) => {
            e.preventDefault();
            go(typed);
          }}
        >
          <span className={mergeClasses(s.urlIcon, (secure || local) && s.urlSecure)} aria-hidden="true">
            {secure || local ? <LockClosed16Regular className="pnx-i-lock" /> : <Globe16Regular />}
          </span>
          <input
            className={s.urlInput}
            value={typed}
            placeholder="localhost:5173, or any address"
            aria-label="Address"
            spellCheck={false}
            autoComplete="off"
            onChange={(e) => setTyped(e.target.value)}
            onFocus={(e) => e.target.select()}
          />
          {local && (
            <span className={mergeClasses('pnx-pop', s.badge)} title="Served from this machine">
              <span className={s.badgeDot} aria-hidden="true" />
              Local
            </span>
          )}
        </form>
        <Tooltip content="Open in your browser" relationship="label">
          <Button
            appearance="subtle"
            icon={<Open20Regular className="pnx-i-open" />}
            disabled={!url}
            as="a"
            href={address || undefined}
            target="_blank"
            rel="noreferrer"
          />
        </Tooltip>
        <Tooltip content="Close browser" relationship="label">
          <Button appearance="subtle" icon={<Dismiss20Regular className="pnx-i-close" />} onClick={onClose} />
        </Tooltip>
        {tab.loading && url && <div className="pnx-load-bar" role="progressbar" aria-label="Loading page" />}
      </div>
      <div className={mergeClasses(s.frameWrap, real && s.frameNative)} ref={frame}>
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
                onLoad={() => update(t.id, (x) => ({ ...x, loading: false }))}
              />
            ) : null;
          })}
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
      {url && !local && !real && (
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
