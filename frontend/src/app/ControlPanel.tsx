import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Input,
  Subtitle2,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { askInWords } from './askInWords';
import { formatElapsed, GooSpinner, PermissionPrompt, PnxCheckCircleFilled16, PnxErrorCircleFilled16, PnxExpand20, PnxPerson16, PnxRecordStopFilled20, PnxSendFilled20, PrimnoxMark, QuestionPrompt, TERMINAL, type ComputerSession, type ConversationState, type Turn, useElapsed } from '@primnox/ui';
import { api } from '../lib/crs';
import { isComposing } from '../lib/keys';

/* The window while Primnox works in another one: small, on top, and showing
   each step as it lands in the application behind it — the picture of
   Claude's own computer use. Stop is one click, and anything typed goes to
   the running task as a correction rather than queueing behind it.
   Spec: .planning/specs/agent-presence-panel.md. */

const useStyles = makeStyles({
  root: {
    display: 'flex',
    flexDirection: 'column',
    height: ['100vh', '100dvh'],
    backgroundColor: tokens.colorNeutralBackground1,
    color: tokens.colorNeutralForeground1,
    borderTop: `3px solid ${tokens.colorBrandBackground}`,
    boxSizing: 'border-box',
    overflow: 'hidden',
  },
  header: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}`,
    borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    userSelect: 'none',
    flex: 'none',
  },
  brandRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minHeight: '28px',
  },
  brandName: {
    color: tokens.colorNeutralForeground3,
    fontWeight: tokens.fontWeightSemibold,
    flex: 1,
  },
  statusRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minWidth: 0,
  },
  dot: {
    width: '8px',
    height: '8px',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorBrandBackground,
    flex: 'none',
    animationName: {
      '0%': { opacity: 1 },
      '50%': { opacity: 0.35 },
      '100%': { opacity: 1 },
    },
    animationDuration: '1.6s',
    animationIterationCount: 'infinite',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  dotIdle: {
    backgroundColor: tokens.colorNeutralForeground4,
    animationName: 'none',
  },
  title: {
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    minWidth: 0,
    flex: 1,
  },
  meta: {
    color: tokens.colorNeutralForeground3,
    flex: 'none',
    fontVariantNumeric: 'tabular-nums',
  },
  stopRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
  },
  stop: {
    backgroundColor: tokens.colorStatusDangerBackground3,
    color: tokens.colorNeutralForegroundOnBrand,
    border: 'none',
    ':hover': { backgroundColor: tokens.colorStatusDangerForeground1, color: tokens.colorNeutralForegroundOnBrand },
    ':hover:active': { backgroundColor: tokens.colorStatusDangerForeground2, color: tokens.colorNeutralForegroundOnBrand },
  },
  hint: {
    color: tokens.colorNeutralForeground3,
  },
  steps: {
    flex: 1,
    overflowY: 'auto',
    padding: `${tokens.spacingVerticalS} 0`,
    margin: 0,
    listStyle: 'none',
  },
  section: {
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    color: tokens.colorNeutralForeground3,
    textTransform: 'uppercase',
    letterSpacing: '0.04em',
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
  },
  step: {
    display: 'grid',
    gridTemplateColumns: '16px 1fr',
    columnGap: tokens.spacingHorizontalS,
    alignItems: 'start',
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
  },
  stepRunning: {
    backgroundColor: tokens.colorNeutralBackground1Hover,
  },
  stepIcon: {
    display: 'flex',
    alignItems: 'center',
    height: '20px',
  },
  ok: { color: tokens.colorStatusSuccessForeground1 },
  bad: { color: tokens.colorStatusDangerForeground1 },
  stepText: {
    overflowWrap: 'anywhere',
  },
  stepFailed: {
    color: tokens.colorStatusDangerForeground1,
    display: 'block',
  },
  note: {
    color: tokens.colorBrandForeground1,
  },
  noteState: {
    color: tokens.colorNeutralForeground3,
  },
  empty: {
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    color: tokens.colorNeutralForeground3,
  },
  prompts: {
    flex: 'none',
    maxHeight: '45vh',
    overflowY: 'auto',
    padding: `0 ${tokens.spacingHorizontalM}`,
    borderTop: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  said: {
    flex: 'none',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderTop: `1px solid ${tokens.colorNeutralStroke2}`,
    color: tokens.colorNeutralForeground2,
    display: '-webkit-box',
    WebkitLineClamp: 4,
    WebkitBoxOrient: 'vertical',
    overflow: 'hidden',
    whiteSpace: 'pre-wrap',
  },
  composer: {
    flex: 'none',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}`,
    borderTop: `1px solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
});

/* Tools that leave no action on a window's log of their own, so they get a row
   here. The rest (read_window, click_element, …) are in the log already, in
   the words of what actually happened. */
const OWN_ROW: Record<string, { running: (a: any) => string; done: (a: any) => string }> = {
  list_apps: { running: () => 'Looking for installed programs', done: () => 'Looked for installed programs' },
  launch_app: {
    running: (a) => `Starting ${a?.name ?? 'a program'}`,
    done: (a) => `Started ${a?.name ?? 'a program'}`,
  },
  list_windows: { running: () => 'Looking at the open windows', done: () => 'Looked at the open windows' },
};
const LOGGED_BY_WINDOW = new Set([
  'control_window', 'read_window', 'drag_element', 'click_element', 'read_page', 'wait_for',
  'type_into', 'click_at', 'drag_at', 'scroll_window', 'press_keys', 'run_steps', 'undo_last',
  'record_workflow', 'replay_workflow', 'end_control', 'draw',
]);

type Step =
  | { key: string; at: number; kind: 'step'; text: string; status: 'running' | 'done' | 'failed'; detail?: string }
  | { key: string; at: number; kind: 'note'; text: string; status: 'pending' | 'delivered' | 'missed' };

function stepsOf(turn: Turn): Step[] {
  const out: Step[] = [];
  turn.toolCalls.forEach((c, i) => {
    if (LOGGED_BY_WINDOW.has(c.name)) return;
    const label = OWN_ROW[c.name];
    const status = c.status === 'running' ? 'running' : c.status === 'error' || c.status === 'failed' ? 'failed' : 'done';
    out.push({
      key: `call-${i}`,
      at: c.at ?? turn.createdAt / 1000,
      kind: 'step',
      text: label ? (status === 'running' ? label.running(c.arguments) : label.done(c.arguments)) : c.summary || c.name,
      status,
      detail: status === 'failed' ? c.summary : undefined,
    });
  });
  for (const s of turn.computer) {
    out.push({
      key: `start-${s.id}`,
      at: s.startedAt / 1000,
      kind: 'step',
      text: `${s.scope === 'read' ? 'Allowed to read' : 'Allowed to control'} ${windowName(s.label)}`,
      status: 'done',
    });
    for (const a of s.actions) {
      out.push({ key: a.id, at: a.at, kind: 'step', text: a.description, status: a.status, detail: a.detail });
    }
  }
  // Notes have no time of their own; each sits after whatever had happened
  // when it was sent, which is the moment it arrived in this list.
  return out.sort((a, b) => a.at - b.at);
}

function useNoteTimes(turn: Turn | undefined) {
  const seen = useRef(new Map<string, number>());
  for (const n of turn?.notes ?? []) if (!seen.current.has(n.id)) seen.current.set(n.id, Date.now() / 1000);
  return seen.current;
}

/* A grant's label ends with the process ("Calculator — ApplicationFrameHost.exe");
   in a 400px panel the window's own name says it. */
const windowName = (label: string) => label.replace(/\s+—\s+[^—]*\.exe$/i, '');

const NOTE_STATE: Record<string, string> = {
  pending: 'sent · reaches Primnox at its next step',
  delivered: 'read by Primnox',
  missed: 'arrived after the last step · sent as a new message',
};

export function ControlPanel({
  state,
  live,
  onCancel,
  onSend,
  onExpand,
}: {
  state: ConversationState;
  live: ComputerSession[];
  onCancel: (turnId: string) => Promise<unknown>;
  onSend: (text: string) => Promise<void>;
  onExpand: () => void;
}) {
  const styles = useStyles();
  const inFlight = state.turns.filter((t) => !TERMINAL.includes(t.status));
  const turn = inFlight[inFlight.length - 1] ?? state.turns[state.turns.length - 1];
  const noteTimes = useNoteTimes(turn);
  const session = live[live.length - 1] ?? turn?.computer[turn.computer.length - 1];
  const elapsed = useElapsed(session?.startedAt ?? 0, !!session && !session.endedAt);

  const steps = useMemo<Step[]>(() => {
    if (!turn) return [];
    const notes: Step[] = (turn.notes ?? []).map((n) => ({
      key: n.id, at: noteTimes.get(n.id) ?? Date.now() / 1000, kind: 'note', text: n.text, status: n.status,
    }));
    return [...stepsOf(turn), ...notes].sort((a, b) => a.at - b.at);
  }, [turn, noteTimes]);

  /* Follows the newest step, unless the user has scrolled up to read. */
  const list = useRef<HTMLOListElement>(null);
  const pinned = useRef(true);
  useLayoutEffect(() => {
    const el = list.current;
    if (el && pinned.current) el.scrollTop = el.scrollHeight;
  }, [steps.length, steps[steps.length - 1]?.status]);

  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [stopping, setStopping] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!live.length) setStopping(false);
  }, [live.length]);

  const send = async () => {
    const text = draft.trim();
    if (!text || sending) return;
    setSending(true);
    try {
      const running = inFlight[inFlight.length - 1];
      const outcome = running ? await api.sendNote(running.id, text) : 'finished';
      if (outcome === 'finished') await onSend(text);
      setDraft('');
    } catch {
      /* Left in the box to send again; the composer says nothing went. */
    } finally {
      setSending(false);
      input.current?.focus();
    }
  };

  const stop = async () => {
    setStopping(true);
    if (state.id) await api.takeBackControl(state.id).catch(() => undefined);
    for (const t of inFlight) onCancel(t.id).catch(() => undefined);
  };

  const pendingPermissions = (turn?.permissions ?? []).filter((p) => !p.resolved && !p.auto);
  const openQuestions = (turn?.questions ?? []).filter((q) => !q.answered);
  const working = live.length > 0;
  const said = turn?.assistantText.trim().slice(-600) ?? '';
  const target = session ? windowName(session.label) : 'another window';
  const done = steps.filter((s) => s.kind === 'step' && s.status !== 'running').length;

  return (
    <div className={styles.root}>
      <header data-tauri-drag-region className={styles.header}>
        <div data-tauri-drag-region className={styles.brandRow}>
          <PrimnoxMark size={18} />
          <Caption1 data-tauri-drag-region className={styles.brandName}>Primnox</Caption1>
          <Tooltip content="Open the full window" relationship="label">
            <Button appearance="subtle" size="small" icon={<PnxExpand20 />} onClick={onExpand} />
          </Tooltip>
        </div>
        <div data-tauri-drag-region className={styles.statusRow}>
          <span className={mergeClasses(styles.dot, !working && styles.dotIdle)} aria-hidden="true" />
          <Subtitle2 data-tauri-drag-region className={styles.title}>
            {working ? `Working in ${target}` : `Let go of ${target}`}
          </Subtitle2>
          <Caption1 className={styles.meta}>
            {done} step{done === 1 ? '' : 's'}
            {session ? ` · ${formatElapsed(elapsed)}` : ''}
          </Caption1>
        </div>
        <div className={styles.stopRow}>
          <Button
            className={styles.stop}
            icon={<PnxRecordStopFilled20 />}
            onClick={stop}
            disabled={stopping || !working}
          >
            {stopping ? 'Stopping…' : 'Stop'}
          </Button>
          <Caption1 className={styles.hint}>or hold Esc anywhere</Caption1>
        </div>
      </header>

      <ol
        ref={list}
        className={styles.steps}
        aria-live="polite"
        onScroll={(e) => {
          const el = e.currentTarget;
          pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
        }}
      >
        <li className={styles.section}>Steps</li>
        {steps.length === 0 && <li className={styles.empty}><Caption1>Nothing done yet.</Caption1></li>}
        {steps.map((s) =>
          s.kind === 'note' ? (
            <li key={s.key} className={styles.step}>
              <span className={mergeClasses(styles.stepIcon, styles.note)}><PnxPerson16 /></span>
              <div>
                <Body1 className={mergeClasses(styles.stepText, styles.note)}>“{s.text}”</Body1>
                <Caption1 block className={styles.noteState}>{NOTE_STATE[s.status]}</Caption1>
              </div>
            </li>
          ) : (
            <li key={s.key} className={mergeClasses(styles.step, s.status === 'running' && styles.stepRunning)}>
              <span className={styles.stepIcon}>
                {s.status === 'running' ? (
                  <GooSpinner size="extra-tiny" />
                ) : s.status === 'failed' ? (
                  <PnxErrorCircleFilled16 className={styles.bad} />
                ) : (
                  <PnxCheckCircleFilled16 className={styles.ok} />
                )}
              </span>
              <div>
                <Body1 className={styles.stepText}>{s.text}</Body1>
                {s.status === 'failed' && s.detail && (
                  <Caption1 className={styles.stepFailed}>{s.detail}</Caption1>
                )}
              </div>
            </li>
          ),
        )}
      </ol>

      {(pendingPermissions.length > 0 || openQuestions.length > 0) && (
        <div className={styles.prompts}>
          {pendingPermissions.map((p) => (
            <PermissionPrompt key={p.id} request={askInWords(p)} onResolve={api.resolvePermission} />
          ))}
          {openQuestions.map((q) => (
            <QuestionPrompt key={q.id} question={q} onAnswer={api.resolvePermission} />
          ))}
        </div>
      )}

      {said && <Body1 className={styles.said}>{said}</Body1>}

      <div className={styles.composer}>
        <Input
          ref={input}
          value={draft}
          onChange={(_, d) => setDraft(d.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !isComposing(e) && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          placeholder={inFlight.length ? 'Correct or redirect Primnox…' : 'Message Primnox…'}
          aria-label="Message Primnox while it works"
          disabled={!state.id}
          contentAfter={
            <Button
              appearance="transparent"
              size="small"
              icon={<PnxSendFilled20 />}
              aria-label="Send"
              disabled={!draft.trim() || sending}
              onClick={() => void send()}
            />
          }
        />
        <Caption1 className={styles.hint}>
          {inFlight.length ? 'Primnox reads it before its next step.' : 'Sends a new message.'}
        </Caption1>
      </div>
    </div>
  );
}
