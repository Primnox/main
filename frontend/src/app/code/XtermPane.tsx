import { useEffect, useRef, useState } from 'react';
import { keyHint } from '../shortcuts';
import { Body1Strong, Button, Caption1, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { ArrowClockwise16Regular, Dismiss20Regular, Send16Regular } from '@fluentui/react-icons';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import '@xterm/xterm/css/xterm.css';
import { API } from '../../lib/crs';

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
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
  },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, minHeight: '36px', padding: `0 ${tokens.spacingHorizontalS} 0 ${tokens.spacingHorizontalL}` },
  where: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: tokens.colorNeutralForeground3 },
  status: { color: tokens.colorNeutralForeground3, whiteSpace: 'nowrap' },
  bad: { color: tokens.colorPaletteRedForeground1 },
  host: { flex: 1, minHeight: 0, padding: `0 ${tokens.spacingHorizontalS} ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalL}`, '& .xterm': { height: '100%' } },
});

/* Fluent's colours are CSS variables; xterm needs the values themselves. */
function themeFrom(el: HTMLElement) {
  const css = getComputedStyle(el);
  const v = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
  return {
    background: v('--colorNeutralBackground1', '#141414'),
    foreground: v('--colorNeutralForeground1', '#e6e6e6'),
    cursor: v('--colorBrandForeground1', '#a6a6ff'),
    selectionBackground: v('--colorBrandBackground2', '#33335a'),
  };
}

type Status = 'connecting' | 'live' | 'exited' | 'closed' | 'error';

export function XtermPane({
  sessionId,
  folder,
  onClose,
  onSendToChat,
  onLocalUrl,
}: {
  sessionId: string;
  folder: string;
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

    const ws = new WebSocket(
      `${API.replace(/^http/, 'ws')}/code/sessions/${encodeURIComponent(sessionId)}/pty?cols=${t.cols}&rows=${t.rows}`,
    );
    socket.current = ws;
    const send = (msg: object) => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify(msg));
    ws.onopen = () => {
      setStatus('live');
      send({ type: 'resize', cols: t.cols, rows: t.rows });
      t.focus();
    };
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data);
      if (msg.type === 'output') {
        t.write(msg.data);
        /* Colour codes split an address, so they come out before matching. */
        const plain = String(msg.data).replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '');
        for (const m of plain.match(/\bhttps?:\/\/(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d{2,5})?(?:\/[^\s'"`)]*)?/g) ?? [])
          urlCb.current?.(m.replace('0.0.0.0', 'localhost').replace(/[.,]$/, ''));
      }
      else if (msg.type === 'exit') setStatus('exited');
      else if (msg.type === 'error') {
        setError(msg.message);
        setStatus('error');
      }
    };
    ws.onclose = () => setStatus((st) => (st === 'error' || st === 'exited' ? st : 'closed'));
    const input = t.onData((data) => send({ type: 'input', data }));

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
      ro.disconnect();
      input.dispose();
      ws.close();
      t.dispose();
      term.current = null;
    };
  }, [sessionId, generation]);

  const restart = () => {
    const t = term.current;
    const ws = socket.current;
    if (!t || !ws || ws.readyState !== WebSocket.OPEN) {
      /* The connection is gone: open a new one (the backend keeps or
         restarts the terminal itself). */
      setStatus('connecting');
      setError(null);
      setGeneration((g) => g + 1);
      return;
    }
    t.reset();
    ws.send(JSON.stringify({ type: 'restart', cols: t.cols, rows: t.rows }));
    setStatus('live');
    t.focus();
  };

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
    <section className={s.pane} aria-label="Terminal">
      <div className={s.head}>
        <Body1Strong>Terminal</Body1Strong>
        <Caption1 className={s.where} title={folder}>
          PowerShell · {folder}
        </Caption1>
        <Caption1 className={status === 'error' ? s.bad : s.status}>
          {status === 'connecting' ? 'Starting…' : status === 'exited' ? 'Exited, restart to start again' : status === 'closed' ? 'Disconnected, restart to reconnect' : status === 'error' ? error : ''}
        </Caption1>
        <Tooltip content="Send the selection (or the last screen) to Primnox" relationship="label">
          <Button appearance="subtle" size="small" icon={<Send16Regular />} onClick={sendToChat} />
        </Tooltip>
        <Tooltip content="Restart the terminal" relationship="label">
          <Button appearance="subtle" size="small" icon={<ArrowClockwise16Regular />} onClick={restart} disabled={status === 'error'} />
        </Tooltip>
        <Tooltip content={`Hide (${keyHint(['Ctrl', '`'])}). It keeps running.`} relationship="label">
          <Button appearance="subtle" size="small" icon={<Dismiss20Regular />} onClick={onClose} />
        </Tooltip>
      </div>
      <div className={s.host} ref={host} />
    </section>
  );
}
