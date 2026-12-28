import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { keyHint } from '../shortcuts';
import { Body1Strong, Button, Caption1, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxAdd16, PnxDismiss12, PnxDismiss20, PnxRefresh16, PnxSend16 } from '@primnox/ui';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import '@xterm/xterm/css/xterm.css';
import { api, openSocket } from '../../lib/crs';
import { homeShort } from './paths';

/* The session's real terminal: PowerShell in a pseudo-console on this PC
 * (backend coding/pty.py), drawn by xterm.js. It keeps running when the pane
 * closes, so a dev server started here keeps serving; reopening shows what it
 * printed. Primnox never reads it unless the person sends it something. */

const useStyles = makeStyles({
  pane: {
    flexShrink: 0,
    height: '300px',
    display: 'flex',
    flexDirection: 'column',
    // A card like the panels: it ran edge to edge between the words and the box, square.
    margin: '0 16px 4px',
    borderRadius: '16px',
    overflow: 'hidden',
    backgroundColor: 'var(--pnx-desk)',
  },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, minHeight: '36px', padding: `0 ${tokens.spacingHorizontalS} 0 ${tokens.spacingHorizontalL}` },
  where: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: tokens.colorNeutralForeground3 },
  status: { color: tokens.colorNeutralForeground3, whiteSpace: 'nowrap' },
  bad: { color: tokens.colorPaletteRedForeground1 },
  hidden: { display: 'none' },
  tabs: { display: 'flex', alignItems: 'center', gap: '2px', minWidth: 0 },
  tabWrap: {
    display: 'inline-flex', alignItems: 'center', height: '24px', paddingRight: '2px',
    borderRadius: tokens.borderRadiusMedium, color: tokens.colorNeutralForeground3,
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover, color: tokens.colorNeutralForeground1 },
  },
  tab: {
    height: '24px', padding: '0 4px 0 8px', border: 'none', cursor: 'pointer', borderRadius: tokens.borderRadiusMedium,
    backgroundColor: 'transparent', color: 'inherit', fontSize: tokens.fontSizeBase200, fontFamily: tokens.fontFamilyBase,
    ':focus-visible': { outline: `2px solid var(--pnx-main, #8e95e1)`, outlineOffset: '1px' },
  },
  tabOn: {
    color: tokens.colorNeutralForeground1,
    backgroundColor: tokens.colorSubtleBackgroundSelected,
    boxShadow: `inset 0 -2px 0 var(--pnx-main, #8e95e1)`,
  },
  tabClose: {
    border: 'none', backgroundColor: 'transparent', cursor: 'pointer', padding: 0,
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center', width: '16px', height: '16px',
    borderRadius: tokens.borderRadiusSmall, color: tokens.colorNeutralForeground3,
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundPressed, color: tokens.colorNeutralForeground1 },
  },
  host: { flex: 1, minHeight: 0, padding: `0 ${tokens.spacingHorizontalS} ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalL}`, '& .xterm': { height: '100%' } },
});

/* Fluent's colours are CSS variables; xterm needs the values themselves. */
function themeFrom(el: HTMLElement) {
  const css = getComputedStyle(el);
  const v = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
  return {
    background: v('--pnx-desk', v('--colorNeutralBackground1', '#141414')), // the card's own
    foreground: v('--colorNeutralForeground1', '#e6e6e6'),
    cursor: v('--colorBrandForeground1', '#a6a6ff'),
    selectionBackground: v('--colorBrandBackground2', '#33335a'),
  };
}

type Status = 'connecting' | 'live' | 'exited' | 'reconnecting' | 'closed' | 'error';

/* A dropped connection is tried again this many times, backing off, before the
   pane asks for Restart: enough to ride out a backend restart or a PC used from
   Primnox Web waking from sleep, not so many that a session that is gone keeps trying. */
const RECONNECT_TRIES = 8;

export function XtermPane({
  sessionId,
  folder,
  onClose,
  onSendToChat,
  onLocalUrl,
  tab = 1,
  program,
  nudge = 0,
  hidden = false,
  title,
}: {
  sessionId: string;
  folder: string;
  /** Which of the session's terminals (tracker 9.5); 1 when there is one. */
  tab?: number;
  /** Opens with Claude Code in it, instead of a shell. */
  program?: 'claude';
  /** Goes up when what this tab opens is asked for again: started once more if it has closed. */
  nudge?: number;
  /** Kept connected but not shown (another tab is in front). */
  hidden?: boolean;
  /** In place of the "Terminal" heading: the tab strip. */
  title?: ReactNode;
  onClose: () => void;
  onSendToChat: (text: string) => void;
  /** A localhost address the terminal printed (a dev server starting), for the browser pane. */
  onLocalUrl?: (url: string) => void;
}) {
  const s = useStyles();
  const host = useRef<HTMLDivElement>(null);
  const term = useRef<Terminal | null>(null);
  const socket = useRef<WebSocket | null>(null);
  const [status, setStatus] = useState<Status>('connecting');
  const [error, setError] = useState<string | null>(null);
  /* Bumped to connect again after the backend went away (it restarted). */
  const [generation, setGeneration] = useState(0);
  const retries = useRef(0);
  const urlCb = useRef(onLocalUrl);
  urlCb.current = onLocalUrl;

  useEffect(() => {
    const el = host.current;
    if (!el) return undefined;
    const t = new Terminal({
      fontFamily: getComputedStyle(el).getPropertyValue('--fontFamilyMonospace').trim() || 'Consolas, monospace',
      fontSize: 13,
      lineHeight: 1.2,
      cursorBlink: true,
      scrollback: 5000,
      allowProposedApi: false,
      theme: themeFrom(el),
    });
    const fit = new FitAddon();
    t.loadAddon(fit);
    t.open(el);
    try {
      fit.fit();
    } catch {
      /* not laid out yet */
    }
    term.current = t;

    const ws = openSocket(`/code/sessions/${encodeURIComponent(sessionId)}/pty?tab=${tab}&cols=${t.cols}&rows=${t.rows}${program ? `&program=${program}` : ''}`);
    socket.current = ws;
    let disposed = false;
    let ended = false;
    /* A connection after the first gets the shell's history back as its first
       output. Questions the shell asked the terminal long ago are in it (\e[c,
       "what are you?"), and xterm answers them as if typed: "[?1;2c" landed on
       the prompt after every reconnect. While that history is written, what
       xterm says back is dropped. */
    let replaying = generation > 0;
    let retry: ReturnType<typeof setTimeout> | undefined;
    const send = (msg: object) => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify(msg));
    ws.onopen = () => {
      retries.current = 0;
      // A shell with no history sends none: typing must not stay dropped waiting for it.
      if (replaying) setTimeout(() => (replaying = false), 2000);
      setStatus('live');
      send({ type: 'resize', cols: t.cols, rows: t.rows });
      t.focus();
    };
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data);
      if (msg.type === 'output') {
        if (replaying) t.write(msg.data, () => (replaying = false));
        else t.write(msg.data);
        /* Colour codes split an address, so they come out before matching. */
        const plain = String(msg.data).replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '');
        for (const m of plain.match(/\bhttps?:\/\/(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d{2,5})?(?:\/[^\s'"`)]*)?/g) ?? [])
          urlCb.current?.(m.replace('0.0.0.0', 'localhost').replace(/[.,]$/, ''));
      }
      else if (msg.type === 'exit') {
        ended = true;
        setStatus('exited');
      } else if (msg.type === 'error') {
        ended = true;
        setError(msg.message);
        setStatus('error');
      }
    };
    ws.onclose = () => {
      if (disposed || ended) return;
      // Dropped, not finished: connect again by itself (the backend keeps the shell and sends its scrollback).
      if (retries.current >= RECONNECT_TRIES) {
        setStatus('closed');
        return;
      }
      setStatus('reconnecting');
      retry = setTimeout(() => setGeneration((g) => g + 1), Math.min(1000 * 2 ** retries.current++, 15_000));
    };
    const input = t.onData((data) => {
      if (!replaying) send({ type: 'input', data });
    });

    /* Ctrl+C copies when there is a selection (and interrupts when not);
       Ctrl+V pastes, as in Windows Terminal. */
    t.attachCustomKeyEventHandler((ev) => {
      if (ev.type !== 'keydown' || !ev.ctrlKey) return true;
      const key = ev.key.toLowerCase();
      if (key === 'c' && t.hasSelection()) {
        void navigator.clipboard.writeText(t.getSelection()).catch(() => undefined);
        t.clearSelection();
        return false;
      }
      if (key === 'v') {
        void navigator.clipboard.readText().then((text) => text && send({ type: 'input', data: text })).catch(() => undefined);
        return false;
      }
      if (key === '`') return false; // the pane's own toggle
      /* Ctrl+letter as its control character (Ctrl+C is 0x03). xterm does this
         from keyCode, which some input paths leave at 0. */
      if (/^[a-z]$/.test(key) && !ev.altKey && !ev.metaKey && !ev.shiftKey) {
        send({ type: 'input', data: String.fromCharCode(key.charCodeAt(0) - 96) });
        return false;
      }
      return true;
    });

    const ro = new ResizeObserver(() => {
      try {
        fit.fit();
        send({ type: 'resize', cols: t.cols, rows: t.rows });
      } catch {
        /* hidden */
      }
    });
    ro.observe(el);
    return () => {
      disposed = true;
      if (retry) clearTimeout(retry);
      ro.disconnect();
      input.dispose();
      ws.close();
      t.dispose();
      term.current = null;
    };
  }, [sessionId, tab, generation]);

  /* Brought to the front: fit to the pane and take the keys. */
  useEffect(() => {
    if (!hidden) term.current?.focus();
  }, [hidden]);

  const restart = () => {
    const t = term.current;
    const ws = socket.current;
    if (!t || !ws || ws.readyState !== WebSocket.OPEN) {
      /* The connection is gone: open a new one (the backend keeps or
         restarts the terminal itself). */
      setStatus('connecting');
      setError(null);
      retries.current = 0;
      setGeneration((g) => g + 1);
      return;
    }
    t.reset();
    ws.send(JSON.stringify({ type: 'restart', cols: t.cols, rows: t.rows }));
    setStatus('live');
    t.focus();
  };

  useEffect(() => {
    if (nudge && status === 'exited') restart();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nudge]);

  /* The selection, or the last screenful when nothing is selected. */
  const sendToChat = () => {
    const t = term.current;
    if (!t) return;
    let text = t.getSelection();
    if (!text) {
      const buf = t.buffer.active;
      const lines: string[] = [];
      for (let i = Math.max(0, buf.length - t.rows - 20); i < buf.length; i++) lines.push(buf.getLine(i)?.translateToString(true) ?? '');
      text = lines.join('\n').replace(/\n+$/, '');
    }
    if (text.trim()) onSendToChat(`From my terminal:\n\n\`\`\`\n${text.trim().slice(-6000)}\n\`\`\`\n\n`);
  };

  return (
    <section className={mergeClasses(s.pane, hidden && s.hidden)} aria-label={tab === 1 && !title ? 'Terminal' : `Terminal ${tab}`} hidden={hidden} role={title ? 'tabpanel' : undefined} id={`pnx-term-${tab}`}>
      <div className={s.head}>
        {title ?? <Body1Strong>Terminal</Body1Strong>}
        <Caption1 className={s.where} title={folder}>
          {program ? 'Claude Code' : 'PowerShell'} · {homeShort(folder)}
        </Caption1>
        {/* Announced: "Disconnected" appeared silently, and typing went nowhere. */}
        <Caption1 role="status" className={status === 'error' ? s.bad : s.status}>
          {status === 'connecting' ? 'Starting…' : status === 'exited' ? (program ? 'Claude Code has closed. Restart to open it again.' : 'The shell exited. Restart to open a new one.') : status === 'reconnecting' ? 'Disconnected. Reconnecting…' : status === 'closed' ? 'Disconnected. Restart to reconnect.' : status === 'error' ? error : ''}
        </Caption1>
        <Tooltip content="Send the selection (or the last screen) to Primnox" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxSend16 />} onClick={sendToChat} />
        </Tooltip>
        <Tooltip content="Restart the terminal" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxRefresh16 />} onClick={restart} disabled={status === 'error'} />
        </Tooltip>
        <Tooltip content={`Hide (${keyHint(['Ctrl', '`'])}). It keeps running.`} relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxDismiss20 />} onClick={onClose} />
        </Tooltip>
      </div>
      <div className={s.host} ref={host} />
    </section>
  );
}

/* More than one terminal in a session (tracker 9.5): a dev server in one,
 * tests in another. Each tab is its own terminal on the backend and stays
 * connected while another is in front, so nothing it prints is missed. With
 * one tab the pane looks as it always did, plus a +. Closing a tab stops what
 * runs in it; hiding the pane stops nothing. */
export function TerminalTabs(props: {
  sessionId: string;
  folder: string;
  onClose: () => void;
  onSendToChat: (text: string) => void;
  onLocalUrl?: (url: string) => void;
  /** Claude Code was asked for: its tab comes to the front, or a new one opens with it. `onClaude` says it is seen to,
   *  with false when there is no room for another tab. */
  claude?: boolean;
  onClaude?: (opened: boolean) => void;
}) {
  const { sessionId, onClose, claude, onClaude, ...pane } = props;
  const s = useStyles();
  const [tabs, setTabs] = useState<number[] | null>(null);
  const [max, setMax] = useState(6);
  const [active, setActive] = useState(1);
  const [fresh, setFresh] = useState<number | null>(null);
  const [programs, setPrograms] = useState<Record<number, 'claude'>>({});
  const [nudge, setNudge] = useState(0);
  const strip = useRef<HTMLDivElement>(null);

  const wanted = useRef(false);
  wanted.current = !!claude;
  const openClaude = (have: number[], runs: Record<number, 'claude'>, most: number) => {
    let n = have.find((t) => runs[t]);
    if (n !== undefined) setNudge((x) => x + 1);
    else {
      n = 1;
      while (have.includes(n)) n += 1;
      if (n > most) {
        setTabs(have);
        onClaude?.(false);
        return;
      }
      setPrograms({ ...runs, [n]: 'claude' });
      setFresh(n);
      have = [...have, n].sort((a, b) => a - b);
    }
    setTabs(have);
    setActive(n);
    onClaude?.(true);
  };
  useEffect(() => {
    if (claude && tabs) openClaude(tabs, programs, max);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [claude]);

  /* The tabs that already run (the pane was hidden, or the app reloaded). */
  useEffect(() => {
    let live = true;
    setTabs(null);
    api
      .codeTerminals(sessionId)
      .then((r) => {
        if (!live) return;
        const have = r.tabs.map((t) => t.tab);
        const runs = Object.fromEntries(r.tabs.flatMap((t) => (t.program ? [[t.tab, t.program]] : [])));
        setMax(r.max);
        setPrograms(runs);
        if (wanted.current) return openClaude(have, runs, r.max);
        setTabs(have.length ? have : [1]);
        setActive(have.length ? have[0] : 1);
      })
      .catch(() => {
        if (!live) return;
        setPrograms({});
        if (wanted.current) return openClaude([], {}, max);
        setTabs([1]);
        setActive(1);
      });
    return () => {
      live = false;
    };
  }, [sessionId]);

  if (!tabs) return null;

  const add = () => {
    let n = 1;
    while (tabs.includes(n)) n += 1;
    if (n > max) return;
    setTabs([...tabs, n].sort((a, b) => a - b));
    setActive(n);
    setFresh(n);
  };

  const close = (n: number) => {
    void api.codeCloseTerminal(sessionId, n).catch(() => undefined);
    const left = tabs.filter((t) => t !== n);
    setPrograms(({ [n]: _gone, ...rest }) => rest);
    if (!left.length) {
      setTabs([1]);
      setActive(1);
      onClose();
      return;
    }
    setTabs(left);
    if (active === n) {
      const i = tabs.indexOf(n);
      setActive(left[Math.min(i, left.length - 1)]);
    }
  };

  const onKey = (e: KeyboardEvent) => {
    const i = tabs.indexOf(active);
    let to: number | undefined;
    if (e.key === 'ArrowRight') to = tabs[(i + 1) % tabs.length];
    else if (e.key === 'ArrowLeft') to = tabs[(i - 1 + tabs.length) % tabs.length];
    else if (e.key === 'Home') to = tabs[0];
    else if (e.key === 'End') to = tabs[tabs.length - 1];
    else if (e.key === 'Delete' && tabs.length > 1) {
      e.preventDefault();
      close(active);
      return;
    }
    if (to === undefined) return;
    e.preventDefault();
    setActive(to);
    requestAnimationFrame(() => strip.current?.querySelector<HTMLElement>(`[data-tab="${to}"]`)?.focus());
  };

  const full = tabs.length >= max;
  const title = (
    <div className={s.tabs}>
      <Body1Strong>Terminal</Body1Strong>
      {tabs.length > 1 && (
        <div role="tablist" aria-label="Terminals" ref={strip} className={s.tabs} onKeyDown={onKey}>
          {tabs.map((n) => (
            <div key={n} role="presentation" className={mergeClasses(s.tabWrap, n === active && s.tabOn, n === fresh && 'pnx-pop')}>
              <button
                type="button"
                role="tab"
                data-tab={n}
                aria-selected={n === active}
                aria-controls={`pnx-term-${n}`}
                aria-label={programs[n] ? `Claude Code, terminal ${n}` : `Terminal ${n}`}
                tabIndex={n === active ? 0 : -1}
                className={s.tab}
                onClick={() => setActive(n)}
                onAuxClick={(e) => e.button === 1 && close(n)}
              >
                {programs[n] ? 'Claude Code' : n}
              </button>
              <Tooltip content={`Close terminal ${n} (stops what runs in it)`} relationship="label">
                <button type="button" tabIndex={-1} className={s.tabClose} onClick={() => close(n)}>
                  <PnxDismiss12 />
                </button>
              </Tooltip>
            </div>
          ))}
        </div>
      )}
      <Tooltip content={full ? `Up to ${max} terminals in a session` : 'New terminal'} relationship="label">
        <Button appearance="subtle" size="small" icon={<PnxAdd16 />} onClick={add} disabled={full} aria-label="New terminal" />
      </Tooltip>
    </div>
  );

  return (
    <>
      {tabs.map((n) => (
        <XtermPane key={n} {...pane} sessionId={sessionId} onClose={onClose} tab={n} program={programs[n]} nudge={programs[n] ? nudge : 0} hidden={n !== active} title={title} />
      ))}
    </>
  );
}
