/* The page Primnox has open in the browser beside a session, as it happens, and usable by hand.

   The browser itself runs without a window (backend coding/browser.py), so what is here is its picture:
   asked for again as soon as something on it is different, one question at a time, which keeps the pace to
   what this screen can show. An unseen text box lies over it and takes the clicks, the keys, and whatever
   an input method or a phone's keyboard writes, and passes them on in order. */
import { Button, Caption1, Input, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, errorText, type BrowserHand, type BrowserMenu, type SessionBrowser } from '../../lib/crs';
import { IS_REMOTE } from '../../lib/platform';

const useStyles = makeStyles({
  page: { position: 'absolute', inset: 0, overflow: 'hidden', backgroundColor: '#fff' },
  picture: { position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'fill', userSelect: 'none', pointerEvents: 'none' },
  hands: {
    position: 'absolute', inset: 0, width: '100%', height: '100%', padding: 0, border: 'none', opacity: 0, resize: 'none', touchAction: 'none',
    caretColor: 'transparent', fontSize: '16px',        // smaller, and an iPhone zooms in on it
  },
  /* Whose keys go where: into the page, while it has them. */
  held: { boxShadow: `inset 0 0 0 2px ${tokens.colorCompoundBrandStroke}`, position: 'absolute', inset: 0, pointerEvents: 'none' },
  doing: {
    position: 'absolute', left: '12px', bottom: '12px', maxWidth: 'calc(100% - 24px)', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`, borderRadius: '16px', backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow8, pointerEvents: 'none',
  },
  doingWords: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  mark: {
    position: 'absolute', width: '28px', height: '28px', margin: '-14px 0 0 -14px', borderRadius: '9999px', pointerEvents: 'none',
    border: `2px solid ${tokens.colorCompoundBrandStroke}`, opacity: 0,
    animationName: { from: { opacity: 1, transform: 'scale(0.3)' }, to: { opacity: 0, transform: 'scale(1.4)' } }, animationDuration: '900ms',
    '@media (prefers-reduced-motion: reduce)': { animationName: { from: { opacity: 1 }, to: { opacity: 0 } } },
  },
  list: {
    position: 'absolute', maxHeight: '260px', overflowY: 'auto', padding: '4px', borderRadius: '8px', backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow16, zIndex: 2,
  },
  option: {
    display: 'block', width: '100%', textAlign: 'left', border: 'none', background: 'none', color: 'inherit', font: 'inherit', padding: '6px 10px', borderRadius: '4px',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover }, ':disabled': { color: tokens.colorNeutralForegroundDisabled },
  },
  chosen: { fontWeight: tokens.fontWeightSemibold },
  asks: {
    position: 'absolute', left: '50%', top: '16px', transform: 'translateX(-50%)', width: 'min(420px, calc(100% - 32px))', display: 'flex', flexDirection: 'column',
    gap: tokens.spacingVerticalS, padding: tokens.spacingHorizontalL, borderRadius: '12px', backgroundColor: tokens.colorNeutralBackground1, boxShadow: tokens.shadow28, zIndex: 3,
  },
  asksWords: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', maxHeight: '200px', overflowY: 'auto' },
  answers: { display: 'flex', gap: tokens.spacingHorizontalS, justifyContent: 'flex-end' },
  waiting: { position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: tokens.spacingHorizontalS, backgroundColor: tokens.colorNeutralBackground1 },
});

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const MAC = /mac/i.test(navigator.platform);
/* Keys with Ctrl or ⌘ that are the page's; the rest stay Primnox's own shortcuts. */
const PAGE_KEYS = new Set(['a', 'c', 'x', 'z', 'y', 'arrowleft', 'arrowright', 'arrowup', 'arrowdown', 'home', 'end', 'backspace', 'delete', 'enter']);
export const heldKeys = (e: { altKey: boolean; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }) =>
  (e.altKey ? 1 : 0) | (e.ctrlKey ? 2 : 0) | (e.metaKey ? 4 : 0) | (e.shiftKey ? 8 : 0);

/** Sends what the hands do, in order, one letter at a time on its way: moves and turns of the wheel that pile up meanwhile become one. */
export function useHands(id: string, onAnswer: (r: Awaited<ReturnType<typeof api.codeBrowserHands>>) => void, onError: (words: string) => void) {
  const queue = useRef<BrowserHand[]>([]);
  const busy = useRef(false);
  const told = useRef({ onAnswer, onError });
  told.current = { onAnswer, onError };
  return useCallback(
    (e: BrowserHand) => {
      const q = queue.current;
      const last = q[q.length - 1];
      if (e.t === 'move' && last?.t === 'move') q[q.length - 1] = e;
      else if (e.t === 'wheel' && last?.t === 'wheel') q[q.length - 1] = { ...e, dx: Number(e.dx) + Number(last.dx), dy: Number(e.dy) + Number(last.dy) };
      else q.push(e);
      if (busy.current) return;
      busy.current = true;
      void (async () => {
        while (queue.current.length) {
          const events = queue.current.splice(0);
          try {
            told.current.onAnswer(await api.codeBrowserHands(id, events));
          } catch (err) {
            queue.current = [];
            if (events.some((x) => x.t !== 'move')) told.current.onError(errorText(err, 'That didn’t reach the page. Try again.'));
          }
        }
        busy.current = false;
      })();
    },
    [id],
  );
}

export function LivePage({ id, onState, onClosed, onError, leave }: {
  id: string;
  onState: (s: SessionBrowser) => void;
  /** It has closed on the other side: idle for long, or its program ended. */
  onClosed: () => void;
  onError: (words: string) => void;
  /** F6: out of the page and back to Primnox. */
  leave: () => void;
}) {
  const s = useStyles();
  const box = useRef<HTMLDivElement>(null);
  const picture = useRef<HTMLImageElement>(null);
  const hands = useRef<HTMLTextAreaElement>(null);
  const [now, setNow] = useState<SessionBrowser | null>(null);
  const [shown, setShown] = useState(false);
  const [focused, setFocused] = useState(false);
  const [menu, setMenu] = useState<BrowserMenu | null>(null);
  const [answer, setAnswer] = useState('');
  const told = useRef({ onState, onClosed });
  told.current = { onState, onClosed };

  useEffect(() => {
    let over = false;
    let asking = new AbortController();
    let after = -1;
    let have = -1;
    let known = '';
    const size = () => {
      const r = box.current?.getBoundingClientRect();
      return { width: Math.round(r?.width ?? 0), height: Math.round(r?.height ?? 0), ratio: window.devicePixelRatio || 1 };
    };
    let last = JSON.stringify(size());
    let timer: number | undefined;
    const changed = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        const next = JSON.stringify(size());
        if (next !== last) {
          last = next;
          asking.abort();
        }
      }, 120);
    };
    const seen = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(changed);
    if (box.current) seen?.observe(box.current);
    void (async () => {
      let failed = 0;
      while (!over) {
        if (document.hidden) {
          await wait(400);
          continue;
        }
        asking = new AbortController();
        try {
          const { frame, ...state } = await api.codeBrowserLive(id, { after, have, ...size() }, asking.signal);
          if (over) return;
          failed = 0;
          if (!state.open) return told.current.onClosed();
          after = state.tick ?? -1;
          if (frame && picture.current) {
            have = state.n ?? -1;
            picture.current.src = `data:image/jpeg;base64,${frame}`;
            setShown(true);
            // From another device it all goes through Primnox's relay: a page is as good at four pictures a second there.
            if (IS_REMOTE) await wait(250);
          }
          // A picture alone is no news for the rest of the pane: a video sends thirty a second.
          const { tick: _t, n: _n, ...rest } = state;
          const text = JSON.stringify(rest);
          if (text !== known) {
            known = text;
            setNow(state);
            told.current.onState(state);
          }
        } catch {
          if (over) return;
          if (!asking.signal.aborted) await wait(Math.min(400 * 2 ** failed++, 5000));
        }
      }
    })();
    return () => {
      over = true;
      asking.abort();
      window.clearTimeout(timer);
      seen?.disconnect();
    };
  }, [id]);
  useEffect(() => setMenu(null), [now?.url]);
  useEffect(() => setAnswer(now?.dialog?.value ?? ''), [now?.dialog]);

  const send = useHands(
    id,
    (r) => {
      if (r.menu) setMenu(r.menu);
      if (r.cursor && hands.current) hands.current.style.cursor = r.cursor;
      if (r.copied) void navigator.clipboard?.writeText(r.copied).catch(() => undefined);
    },
    onError,
  );
  const at = (e: { clientX: number; clientY: number }) => {
    const r = box.current!.getBoundingClientRect();
    return { x: ((e.clientX - r.left) * (now?.width || r.width)) / (r.width || 1), y: ((e.clientY - r.top) * (now?.height || r.height)) / (r.height || 1) };
  };
  const BUTTONS = ['left', 'middle', 'right'] as const;
  const down = (e: React.MouseEvent) => {
    if (menu) setMenu(null);
    send({ t: 'down', ...at(e), button: BUTTONS[e.button] ?? 'left', buttons: e.buttons, clicks: e.detail || 1, held: heldKeys(e) });
    // Let go outside the pane is let go all the same, or the page would go on dragging.
    const button = BUTTONS[e.button] ?? 'left';
    const clicks = e.detail || 1;
    const move = (m: MouseEvent) => send({ t: 'move', ...at(m), button, buttons: m.buttons, held: heldKeys(m) });
    const up = (m: MouseEvent) => {
      window.removeEventListener('mousemove', move);
      window.removeEventListener('mouseup', up);
      send({ t: 'up', ...at(m), button, buttons: m.buttons, clicks, held: heldKeys(m) });
    };
    window.addEventListener('mousemove', move);
    window.addEventListener('mouseup', up);
  };
  const finger = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  const key = (e: React.KeyboardEvent, up = false) => {
    const n = e.nativeEvent;
    if (n.isComposing || ['Process', 'Dead', 'Unidentified'].includes(e.key)) return;
    if (e.key === 'F6') {
      if (!up) leave();
      e.preventDefault();
      return;
    }
    const printable = e.key.length === 1;
    const typed = printable && (e.getModifierState('AltGraph') || (MAC && e.altKey && !e.metaKey && !e.ctrlKey));
    const mod = !typed && (e.ctrlKey || e.metaKey);
    if (mod && (e.shiftKey || !PAGE_KEYS.has(e.key.toLowerCase()))) return;      // Ctrl+V too: the paste comes by itself, with its words
    if (!typed && e.altKey && !mod) return;
    e.preventDefault();
    e.stopPropagation();
    const letter = e.key.toLowerCase();
    if (mod && (letter === 'c' || letter === 'x')) {
      if (up || e.repeat) return;
      send({ t: 'copy' });
      if (letter === 'x') send({ t: 'key', key: 'Delete', code: 'Delete', number: 46 });
      return;
    }
    send({ t: 'key', key: e.key, code: e.code, number: e.keyCode, held: typed ? 0 : heldKeys(e), up: up || undefined, again: e.repeat || undefined,
      text: up || mod ? '' : printable ? e.key : e.key === 'Enter' ? '\r' : '' });
  };
  /** Whatever wrote itself into the box: a composed word, a phone's keyboard, a paste from a menu. */
  const written = () => {
    const el = hands.current;
    if (!el?.value) return;
    send({ t: 'text', text: el.value });
    el.value = '';
  };
  const reply = (yes: boolean) => void api.codeBrowserDo(id, { do: 'answer', yes, text: answer }).catch((e) => onError(errorText(e)));
  const scale = now?.width ? (box.current?.clientWidth || now.width) / now.width : 1;

  return (
    <div className={s.page} ref={box}>
      <img ref={picture} className={s.picture} alt="" decoding="sync" draggable={false} style={shown ? undefined : { visibility: 'hidden' }} />
      {!shown && <div className={s.waiting}><GooSpinner size="tiny" /><Caption1>Opening the page…</Caption1></div>}
      {now?.mark && <span key={now.mark.n} className={s.mark} style={{ left: now.mark.x * scale, top: now.mark.y * scale }} />}
      <textarea
        ref={hands}
        className={s.hands}
        aria-label={`The page in the browser: ${now?.title || now?.url || 'loading'}. What you type goes into it. F6 leaves it.`}
        autoComplete="off"
        autoCorrect="off"
        autoCapitalize="off"
        spellCheck={false}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        onMouseDown={down}
        onMouseMove={(e) => { if (!e.buttons) send({ t: 'move', ...at(e), held: heldKeys(e) }); }}
        onContextMenu={(e) => e.preventDefault()}
        onWheel={(e) => { if (!e.ctrlKey) { setMenu(null); const by = e.deltaMode === 1 ? 32 : 1; send({ t: 'wheel', ...at(e), dx: e.deltaX * by, dy: e.deltaY * by, held: heldKeys(e) }); } }}
        onTouchStart={(e) => { const t = e.touches[0]; finger.current = { x: t.clientX, y: t.clientY, moved: false }; }}
        onTouchMove={(e) => {
          const f = finger.current;
          const t = e.touches[0];
          if (!f || (!f.moved && Math.hypot(t.clientX - f.x, t.clientY - f.y) < 8)) return;
          send({ t: 'wheel', ...at(t), dx: f.x - t.clientX, dy: f.y - t.clientY });
          finger.current = { x: t.clientX, y: t.clientY, moved: true };
        }}
        onTouchEnd={(e) => { if (finger.current?.moved) e.preventDefault(); }}      // a drag is no click
        onKeyDown={(e) => key(e)}
        onKeyUp={(e) => key(e, true)}
        onPaste={(e) => { e.preventDefault(); const text = e.clipboardData.getData('text/plain'); if (text) send({ t: 'text', text }); }}
        onCompositionEnd={written}
        onInput={(e) => { if (!(e.nativeEvent as InputEvent).isComposing) written(); }}
      />
      {focused && <div className={s.held} aria-hidden />}
      <div role="status" aria-live="polite">
        {now?.acting && <div className={s.doing}><GooSpinner size="extra-tiny" /><Caption1 className={s.doingWords}>Primnox: {now.acting}</Caption1></div>}
      </div>
      {menu && (
        <div className={s.list} role="listbox" aria-label="Choose one" style={{ left: menu.x * scale, top: menu.y * scale, minWidth: Math.max(menu.width * scale, 80) }}
          onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); setMenu(null); hands.current?.focus(); } }}>
          {menu.options.map((o) => (
            <button key={o.value} type="button" role="option" aria-selected={o.chosen} autoFocus={o.chosen} disabled={o.off} className={mergeClasses(s.option, o.chosen && s.chosen)}
              onClick={() => { send({ t: 'pick', on: menu.on, value: o.value }); setMenu(null); hands.current?.focus(); }}>
              {o.label || ' '}
            </button>
          ))}
        </div>
      )}
      {now?.dialog && (
        <div className={s.asks} role="alertdialog" aria-label="The page asks">
          <Caption1 className={s.asksWords}>{now.dialog.text || (now.dialog.kind === 'beforeunload' ? 'Leave this page? What you changed on it may be lost.' : 'The page wants your attention.')}</Caption1>
          {now.dialog.kind === 'prompt' && <Input size="small" value={answer} aria-label="Your answer" onChange={(_, d) => setAnswer(d.value)} />}
          <div className={s.answers}>
            {now.dialog.kind !== 'alert' && <Button size="small" onClick={() => reply(false)}>Cancel</Button>}
            <Button size="small" appearance="primary" onClick={() => reply(true)}>OK</Button>
          </div>
        </div>
      )}
    </div>
  );
}
