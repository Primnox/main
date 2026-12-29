import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Checkbox,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  Input,
  Link,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
  Radio,
  RadioGroup,
  Dropdown,
  Option,
  Textarea,
} from '@fluentui/react-components';
import { DeskTitle } from '../desk/DeskTitle';
import { Dialog } from '../Dialog';
import { GooSpinner, PnxArrowLeft16, PnxArrowRight16, PnxDelete16, PnxDismiss20, PnxGlobe16, PnxOpen16, PnxRefresh16, PnxSparkle16 } from '@primnox/ui';
import { api, errorText, type SessionBrowser } from '../../lib/crs';
import * as native from '../../lib/nativeBrowser';
import { LivePage } from './LivePage';
import { codeError } from './errors';
import { likelyBase, reviewPrompt, type ReviewTarget } from './reviewPrompt';
import type { CodeTurn } from './codeFold';
import { ResizeHandle, usePaneWidth } from '../ResizeHandle';
import { useNotifyOnChange } from '../notifyAway';

const useStyles = makeStyles({
  /* ── Browser ── */
  pane: {
    width: 'min(46%, 720px)',
    minWidth: '320px',
    flexShrink: 0,
    display: 'flex',
    flexDirection: 'column',
    minHeight: 0,
    // A card like the sidebar (.pnx-panel-card).
    marginLeft: 0,
    marginRight: '8px',
  },
  paneOverlay: { position: 'absolute', top: '48px', right: 0, bottom: 0, width: 'min(calc(100% - 16px), 560px)', zIndex: 20 },
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: '2px',
    minHeight: '44px',
    padding: `0 ${tokens.spacingHorizontalS}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  url: { flex: 1, minWidth: 0, margin: `0 ${tokens.spacingHorizontalXS}` },
  /* Set in from the card's round corners: on the desktop the page is a window of its own laid over this, with square ones. */
  frameWrap: { flex: 1, minHeight: 0, position: 'relative', backgroundColor: '#fff', margin: '0 8px 8px' },
  frame: { position: 'absolute', inset: 0, width: '100%', height: '100%', border: 'none' },
  frameNative: { backgroundColor: 'var(--pnx-desk)' },
  blank: {
    position: 'absolute',
    inset: 0,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalM,
    padding: tokens.spacingHorizontalXL,
    textAlign: 'center',
    backgroundColor: 'var(--pnx-desk)',
    color: tokens.colorNeutralForeground3,
  },
  chips: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS, justifyContent: 'center' },
  wrong: { padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`, color: tokens.colorPaletteRedForeground1 },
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
 * A page beside the session. Where Primnox opened it, it is the very page
 * Primnox is using, live, and the person's own clicks and keys go into it too
 * (LivePage). One the person opens themselves is, in the desktop app, a real
 * browser view, which Primnox doesn't see until it is handed over; elsewhere it
 * is the shared one as well, or, on a computer with no browser for that, an iframe. */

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
   page already showing there. An .html file of the project has no address
   here, and is '': it shows where the page is the shared one. */
export function browserCallsIn(turns: CodeTurn[]): string[] {
  const out: string[] = [];
  for (const t of turns)
    for (const it of t.items)
      if (it.k === 'tool' && it.name === 'code_browser') {
        const asked = String((it.args as Record<string, unknown>)?.url ?? '').trim();
        /* "index.html", "pages/a.html": a file it looked at by itself. As an address it opened
           https://index.html in the pane. */
        if (/\.html?$/i.test(asked) && !/^([a-z]+:|localhost\b|127\.0\.0\.1\b|:?\d{2,5}\/)/i.test(asked)) {
          out.push('');
          continue;
        }
        const url = normalise(asked);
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

/* In the desktop app the pane is a real browser: a native view over this
   pane's frame area (lib/nativeBrowser.ts). It follows the area as it moves
   or resizes and closes with the pane. */
function useNativeView(frame: React.RefObject<HTMLDivElement>, url: string, onNav: (n: native.Nav) => void) {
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
    if (!native.available() || !el || !url) return undefined;
    const rectOf = () => {
      const r = el.getBoundingClientRect();
      return { x: r.left, y: r.top, width: r.width, height: r.height };
    };
    setError(null);
    // The raw exception ("Error: invoke failed …") read as a crash; say what to do instead.
    native.open(url, rectOf()).catch(() => setError(`The browser could not open ${url}. Check the address, or open it in your own browser.`));
    let last = '';
    const sync = () => {
      const r = el.getBoundingClientRect();
      const visible = r.width > 4 && r.height > 4 && document.visibilityState === 'visible' && !covered(r, el.closest('aside') ?? el);
      const key = `${r.left},${r.top},${r.width},${r.height},${visible}`;
      if (key === last) return;
      last = key;
      void native.bounds(rectOf(), visible).catch(() => undefined);
    };
    const timer = window.setInterval(sync, 150);
    window.addEventListener('resize', sync);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('resize', sync);
    };
  }, [frame, url]);
  return error;
}

/** The browser this session shares with Primnox: whether that computer has one, and whether a page is open in it.
 *  Asked again while a call of Primnox's may just be opening it. */
export function useSessionBrowser(id: string, calls: number) {
  const [now, setNow] = useState<{ id: string; can: boolean; open: boolean; opening: boolean }>({ id, can: false, open: false, opening: false });
  // Another session, or the same one looked at again, is nothing being opened; one more call in it is.
  const had = useRef({ id, calls });
  useEffect(() => {
    let over = false;
    const more = had.current.id === id && calls > had.current.calls;
    had.current = { id, calls };
    const ends = Date.now() + (more ? 15_000 : 0);
    if (more) setNow((n) => ({ ...n, opening: n.can && !n.open }));
    const ask = async (): Promise<void> => {
      const s = await api.codeBrowser(id).catch(() => null);
      if (over) return;
      const wait = !!s?.can && !s.open && Date.now() < ends;
      setNow({ id, can: !!s?.can, open: !!s?.open, opening: wait });
      if (!wait) return;
      await new Promise((r) => setTimeout(r, 400));
      if (!over) return ask();
    };
    void ask();
    return () => {
      over = true;
    };
  }, [id, calls]);
  return {
    ...(now.id === id ? now : { can: false, open: false, opening: false }),
    setOpen: (open: boolean) => setNow((n) => ({ ...n, id, can: n.can || open, open, opening: false })),
    /** Opens a page in it, for the person; throws the sentence that says why not. */
    go: async (url: string) => {
      const s = await api.codeBrowserDo(id, { do: 'open', url }).catch(async (e: unknown) => {
        // It didn't load, but the browser is there now, and says so in its own words.
        const at = await api.codeBrowser(id).catch(() => null);
        if (at?.open) setNow({ id, can: true, open: true, opening: false });
        throw e;
      });
      setNow({ id, can: true, open: s.open, opening: false });
    },
  };
}
export type SharedBrowser = ReturnType<typeof useSessionBrowser>;

const LOOPBACK = /^https?:\/\/(?:localhost|127\.0\.0\.1)(?::\d+)?(?:[/?#]|$)/i;

export function BrowserPane({
  overlay,
  suggestions,
  start,
  changed = 0,
  session,
  shared,
  onClose,
}: {
  session: string;
  /** The browser Primnox drives. While a page is open in it, that page is what this pane shows. */
  shared: SharedBrowser;
  overlay: boolean;
  suggestions: string[];
  /** Counts the requests that changed what the page is made of: each shows it anew. */
  changed?: number;
  /** Opens on this address (a dev server that just started). */
  start?: string;
  onClose: () => void;
}) {
  const s = useStyles();
  const pane = usePaneWidth('code.browser', 560, 320, 1100);
  const real = native.available();
  const [history, setHistory] = useState<string[]>(() => (start ? [start] : []));
  const [at, setAt] = useState(start ? 0 : -1);
  const [typed, setTyped] = useState('');
  const [nonce, setNonce] = useState(0);
  const [loading, setLoading] = useState(false);
  /* In the real browser the address follows the page (links, redirects);
     the requested address is only what was asked for. */
  const [shown, setShown] = useState('');
  const live = shared.open || shared.opening;
  const [page, setPage] = useState<SessionBrowser | null>(null);
  const [liveError, setLiveError] = useState<string | null>(null);
  const address = useRef<HTMLInputElement>(null);
  const own = at >= 0 ? history[at] : '';
  const url = live ? page?.url ?? '' : own;
  const frame = useRef<HTMLDivElement>(null);
  // Its own window over the pane, so there is none while the shared page is what shows here.
  const nativeError = useNativeView(frame, live ? '' : own, (n) => {
    setShown(n.url);
    setLoading(n.loading);
  });
  useEffect(() => {
    // Not from under somebody who is typing the next one.
    if (document.activeElement !== address.current) setTyped(live ? url : shown || url);
  }, [url, shown, live]);
  useEffect(() => setShown(''), [url, live]);
  useEffect(() => {
    if (!live) setPage(null);
    else if (real) void native.close().catch(() => undefined);
  }, [live, real]);
  /** One thing the bar above the shared page does. */
  const drive = (what: () => Promise<unknown>) => {
    setLiveError(null);
    what().catch((e) => setLiveError(errorText(e)));
  };

  const go = (raw: string) => {
    const next = normalise(raw);
    if (!next) return;
    if (live || (shared.can && !real)) return drive(() => shared.go(next));
    setHistory((h) => [...h.slice(0, at + 1), next]);
    setAt((a) => a + 1);
  };
  const local = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])/.test(url);
  const seenChange = useRef(changed);
  useEffect(() => {
    if (seenChange.current === changed) return;
    seenChange.current = changed;
    if (!local) return;
    if (live) void api.codeBrowserDo(session, { do: 'reload' }).catch(() => undefined);
    else if (real) void native.go('reload').catch(() => undefined);
    else setNonce((n) => n + 1);
  }, [changed, local, real, live, session]);

  return (
    <aside
      className={mergeClasses('pnx-panel-card', s.pane, overlay && s.paneOverlay)}
      style={overlay ? undefined : { width: pane.width, maxWidth: '52%', position: 'relative' }}
      aria-label="Browser"
    >
      {!overlay && <ResizeHandle pane={pane} edge="left" label="Resize browser" />}
      <div className={s.bar}>
        <Tooltip content="Back" relationship="label">
          <Button
            appearance="subtle"
            size="small"
            icon={<PnxArrowLeft16 />}
            disabled={live ? !page?.back : real ? !url : at <= 0}
            onClick={() => (live ? drive(() => api.codeBrowserDo(session, { do: 'back' })) : real ? void native.go('back') : setAt((a) => a - 1))}
          />
        </Tooltip>
        <Tooltip content="Forward" relationship="label">
          <Button
            appearance="subtle"
            size="small"
            icon={<PnxArrowRight16 />}
            disabled={live ? !page?.forward : real ? !url : at >= history.length - 1}
            onClick={() => (live ? drive(() => api.codeBrowserDo(session, { do: 'forward' })) : real ? void native.go('forward') : setAt((a) => a + 1))}
          />
        </Tooltip>
        <Tooltip content="Reload" relationship="label">
          <Button appearance="subtle" size="small" icon={(live ? page?.loading : loading) ? <GooSpinner size="extra-tiny" /> : <PnxRefresh16 />}
            disabled={!url}
            onClick={() => (live ? drive(() => api.codeBrowserDo(session, { do: 'reload' })) : real ? void native.go('reload') : setNonce((n) => n + 1))}
          />
        </Tooltip>
        <form
          className={s.url}
          onSubmit={(e) => {
            e.preventDefault();
            go(typed);
          }}
        >
          <Input
            size="small"
            style={{ width: '100%' }}
            input={{ ref: address }}
            contentBefore={<PnxGlobe16 />}
            value={typed}
            placeholder="localhost:5173, or any address"
            aria-label="Address"
            onChange={(_, d) => setTyped(d.value)}
          />
        </form>
        {!live && url && shared.can && (
          <Tooltip content="Let Primnox use this page" relationship="label">
            <Button appearance="subtle" size="small" icon={<PnxSparkle16 />} onClick={() => drive(() => shared.go(shown || url))} />
          </Tooltip>
        )}
        <Tooltip content="Open in your browser" relationship="label">
          <Button
            appearance="subtle"
            size="small"
            icon={<PnxOpen16 />}
            disabled={!url}
            as="a"
            href={(shown || url) || undefined}
            target="_blank"
            rel="noreferrer"
          />
        </Tooltip>
        <Tooltip content="Close browser" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxDismiss20 />} onClick={onClose} />
        </Tooltip>
      </div>
      {liveError && <Caption1 className={s.wrong} role="alert">{liveError}</Caption1>}
      <div className={mergeClasses(s.frameWrap, real && !live && s.frameNative)} ref={frame}>
        {live ? (
          shared.open ? (
            <LivePage id={session} onError={setLiveError} onClosed={() => shared.setOpen(false)} leave={() => address.current?.focus()}
              onState={(n) => { setPage(n); if (!n.failed) setLiveError(null); }} />
          ) : (
            <div className={s.blank}><GooSpinner size="tiny" /><Caption1>Primnox is opening the page…</Caption1></div>
          )
        ) : url && real ? (
          nativeError ? (
            <div className={s.blank}>
              <Body1>{nativeError}</Body1>
            </div>
          ) : null
        ) : url && !LOOPBACK.test(url) ? (
          // Without the desktop's real browser this is a frame, and frames stay on this computer (index.html).
          <div className={s.blank}>
            <PnxGlobe16 style={{ width: 28, height: 28 }} />
            <Body1>
              This page is on the internet, so it opens in your own browser: <Link href={url} target="_blank" rel="noreferrer">{url}</Link>
            </Body1>
          </div>
        ) : url ? (
          <iframe
            key={`${url}#${nonce}`}
            className={s.frame}
            src={url}
            title="Browser"
            sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals allow-downloads"
          />
        ) : (
          <div className={s.blank}>
            <PnxGlobe16 style={{ width: 28, height: 28 }} />
            <Body1>See what your project serves, beside the work.</Body1>
            {suggestions.length > 0 && (
              <>
                <Caption1>Seen in this session</Caption1>
                <div className={s.chips}>
                  {suggestions.map((u) => (
                    <Button key={u} size="small" shape="circular" appearance="outline" onClick={() => go(u)}>
                      {u.replace(/^https?:\/\//, '')}
                    </Button>
                  ))}
                </div>
              </>
            )}
            <Caption1>Type an address above. A port number on its own means localhost.</Caption1>
          </div>
        )}
      </div>
      {live && <Caption1 className={s.hint}>You and Primnox share this page: click and type in it as you like. Nothing in it is kept, and it isn’t signed in to your accounts.</Caption1>}
      {!live && url && !local && !real && (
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
  const group = useRef<HTMLDivElement>(null);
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
      .then((r) => {
        setFiles(r.files);
        /* With no files to put back, "Restore code" is greyed out; left chosen,
           it greyed out the main button too, and the dialog looked broken. */
        if (!r.files.length && onRestoreConversation) {
          setWhat('conversation');
          /* Focus was on "Restore code", which just became disabled: it fell to
             the page, outside the dialog, and Escape and Tab stopped working. */
          window.requestAnimationFrame(() => {
            const here = document.activeElement;
            if (!here || here === document.body || (here as HTMLInputElement).disabled)
              group.current?.querySelector<HTMLInputElement>('input[value="conversation"]')?.focus();
          });
        }
      })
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
      <DialogSurface className="pnx-window" style={{ maxWidth: 520 }}>
        <DialogBody>
          <DeskTitle small hue={3} drawn={0}>Rewind to before this request</DeskTitle>
          <DialogContent>
            {onRestoreConversation && (
              <RadioGroup ref={group} value={what} onChange={(_, d) => setWhat(d.value as typeof what)} aria-label="What to rewind">
                <Radio value="code" label="Restore code" disabled={!!files && !files.length} />
                <Radio value="conversation" label="Restore conversation" />
                <Radio value="both" label="Restore code and conversation" disabled={!!files && !files.length} />
              </RadioGroup>
            )}
            {/* Each its own line: as inline spans they ran together ("…this way.Nothing to undo"). */}
            <Body1 block className={s.muted}>
              {what === 'conversation'
                ? 'Opens a new session that ends just before this request, with the request back in the box to change and send again. Files stay as they are; this session is kept.'
                : 'Puts back every file Primnox edited in this request and the ones after it. Changes made by commands it ran can’t be undone this way.' +
                  (what === 'both' ? ' Then opens a new session that ends just before this request, with the request back in the box.' : '')}
            </Body1>
            {error && <Body1 className={s.warn}>{error}</Body1>}
            {!files && !error && <GooSpinner size="small" label="Checking the files…" />}
            {files && !files.length && (
              <Body1 block style={{ marginTop: tokens.spacingVerticalS }}>
                {what === 'conversation' ? 'Primnox didn’t edit any files from here on, so there is no code to put back.' : 'Nothing to undo: Primnox didn’t edit any files from here on.'}
              </Body1>
            )}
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
      <DialogSurface className="pnx-window" style={{ maxWidth: 520 }}>
        <DialogBody>
          <DeskTitle small hue={1} drawn={1}>Review</DeskTitle>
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
    // Answers for a session left behind are dropped: they could land after this
    // one's and show its instruction files, rules and commands here.
    let live = true;
    api
      .codeInstructions(sessionId)
      .then((r) => {
        if (!live) return;
        setFiles(r.files ?? (r.file ? [{ name: r.file, chars: 0 }] : []));
        if (r.limit) setLimit(r.limit);
      })
      .catch(() => live && setFiles([]));
    api.codeRules(sessionId).then((r) => live && setRules(r.rules.length)).catch(() => live && setRules(0));
    api
      .codeCommands(sessionId)
      .then((r) => live && setCommands(r.commands.map((c) => c.name)))
      .catch(() => live && setCommands([]));
    return () => {
      live = false;
    };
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
      <DialogSurface className="pnx-window" style={{ maxWidth: 540 }}>
        <DialogBody>
          <DeskTitle small hue={0} drawn={5}>Session status</DeskTitle>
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
  /* A list that failed to load said "None yet. Every command asks first.",
     which may be the opposite of true. */
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    setError(null);
    let live = true;
    api.codeRules(sessionId).then(
      (r) => live && setRules(r.rules),
      (e) => {
        if (!live) return;
        setRules([]);
        setError(`Could not read the rules. ${codeError(e)}`);
      },
    );
    return () => {
      live = false;
    };
  }, [open, sessionId]);
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className="pnx-window" style={{ maxWidth: 480 }}>
        <DialogBody>
          <DeskTitle small hue={3} drawn={3}>Commands that run without asking</DeskTitle>
          <DialogContent>
            <Body1 className={s.muted}>
              Added with “Always allow” on a command. Each covers that command with other arguments, never one chained to
              another. Every other command still asks.
            </Body1>
            {error && <Body1 block className={s.warn} role="alert">{error}</Body1>}
            {rules == null ? (
              <GooSpinner size="small" label="Reading the rules…" />
            ) : error ? null : rules.length ? (
              <div className={s.list}>
                {rules.map((r) => (
                  <div key={r} className={s.row}>
                    <span className={s.mono}>{r}</span>
                    <Tooltip content="Ask again for this command" relationship="description">
                      <Button
                        appearance="subtle"
                        size="small"
                        icon={<PnxDelete16 />}
                        aria-label={`Ask again for ${r}`}
                        onClick={() =>
                          api.deleteCodeRule(sessionId, r).then(
                            (x) => setRules(x.rules),
                            (e) => setError(`Could not remove that rule. ${codeError(e)}`),
                          )
                        }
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

const COMPACT_START = 'Write a compact summary of this session so it can continue in a fresh one: the goal, ';

/* The rules come before the work: "don't touch the migrations" was said once, a hundred messages ago, and a fresh
   session that isn't told of it will. What failed is there so that it isn't tried again. */
export const COMPACT_PROMPT =
  `${COMPACT_START}every rule and limit I gave that still holds (how to work, what not to touch, what to ask me about first), what was decided and why, what was tried and didn't work, which files changed and how, the names, numbers, commands and paths that matter exactly as they are, where things stand now, and what is left to do. Plain and specific, no preamble.`;

/** By its beginning: sessions from before keep theirs, which asked for less. */
export const isCompactTurn = (t: CodeTurn) => t.userText.startsWith(COMPACT_START);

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
