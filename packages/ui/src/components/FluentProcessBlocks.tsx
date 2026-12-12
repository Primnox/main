import { useEffect, useState } from 'react';
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  Body1,
  Button,
  Caption1,
  Link,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { QueuedLoader, ThinkLoader, ToolOrbit } from './FluidLoaders';
import {
  ArrowCounterclockwiseRegular,
  CheckmarkRegular,
  CodeRegular,
  CursorClickRegular,
  DesktopRegular,
  DocumentRegular,
  EyeRegular,
  HandRightRegular,
  KeyboardRegular,
  LightbulbRegular,
  TaskListSquareLtrRegular,
  ArrowSortDownLinesRegular,
  TextTRegular,
  WarningRegular,
  WrenchRegular,
  GlobeRegular,
  SearchRegular,
  FolderRegular,
  BookmarkRegular,
  HistoryRegular,
  BookRegular,
  OpenRegular,
  PaintBrushRegular,
  SlideTextRegular,
  InfoRegular,
} from '@fluentui/react-icons';
import { SHOWN_ELSEWHERE, toolWords, type ToolIcon } from './toolWords';
import type { ComputerAction, ComputerSession, Execution, ToolCall } from '../types';

const useStyles = makeStyles({
  card: {
    marginTop: tokens.spacingVerticalS,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    overflow: 'hidden',
  },
  cardLive: {
    border: `${tokens.strokeWidthThin} solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorBrandBackground2,
  },
  pad: { padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}` },
  /* Reasoning is a one-line disclosure in the reply's own flow, not a
     bordered card: collapsed it was a full-width 46px box above every answer,
     heavier than the answer's first line. */
  reasoning: { marginLeft: `calc(-1 * ${tokens.spacingHorizontalS})` },
  reasoningButton: {
    minHeight: '28px',
    paddingLeft: tokens.spacingHorizontalS,
    paddingRight: tokens.spacingHorizontalS,
    color: tokens.colorNeutralForeground3,
    ':hover': { color: tokens.colorNeutralForeground1 },
  },
  reasoningPanel: {
    margin: `${tokens.spacingVerticalXS} 0 ${tokens.spacingVerticalM} ${tokens.spacingHorizontalS}`,
    paddingLeft: tokens.spacingHorizontalM,
    borderLeft: `${tokens.strokeWidthThick} solid ${tokens.colorNeutralStroke2}`,
  },
  row: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  rowStart: { display: 'flex', alignItems: 'flex-start', gap: tokens.spacingHorizontalS },
  grow: { flex: 1, minWidth: 0 },
  muted: { color: tokens.colorNeutralForeground3 },
  prewrap: { whiteSpace: 'pre-wrap', color: tokens.colorNeutralForeground2 },
  mono: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200 },
  ok: { color: tokens.colorBrandForeground1, flex: 'none' },
  bad: { color: tokens.colorPaletteRedForeground1, flex: 'none' },
  truncate: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  toolRow: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalXXS} 0`, minWidth: 0 },
  toolIcon: { display: 'inline-flex', flex: 'none', fontSize: '14px' },
  toolText: { color: tokens.colorNeutralForeground2, minWidth: 0 },
  output: {
    margin: 0,
    padding: tokens.spacingHorizontalM,
    maxHeight: '260px',
    overflow: 'auto',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    whiteSpace: 'pre-wrap',
    backgroundColor: tokens.colorNeutralBackground3,
  },
  changes: { display: 'flex', gap: tokens.spacingHorizontalM, flexWrap: 'wrap' },
  actions: { listStyle: 'none', margin: 0, padding: 0 },
  action: { display: 'flex', alignItems: 'flex-start', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}` },
  actionIcon: { marginTop: '2px', flex: 'none', color: tokens.colorNeutralForeground3 },
  clock: { fontVariantNumeric: 'tabular-nums', color: tokens.colorNeutralForeground3, flex: 'none' },
  clockLow: { color: tokens.colorPaletteRedForeground1 },
  chips: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', marginTop: tokens.spacingVerticalS },
  chip: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    padding: `${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
  },
});

function StatusIcon({ status }: { status: string }) {
  const styles = useStyles();
  // R1 while a tool runs, Q2 while it waits its turn (the user's picks).
  if (status === 'running') return <ToolOrbit scale={0.42} />;
  if (status === 'queued') return <QueuedLoader scale={0.7} />;
  if (status === 'error' || status === 'failed') return <WarningRegular className={styles.bad} />;
  return <CheckmarkRegular className={styles.ok} />;
}

/* The model's reasoning, when the provider sends any. Renders nothing at all
 * when there is none — an empty "Thinking" shell above every reply from a
 * model that never reasons would be noise. Collapsed by default: reasoning can
 * run to several paragraphs and is process, not the answer. */
export function Reasoning({ thinking, live }: { thinking: string; live: boolean }) {
  const styles = useStyles();
  if (!thinking.trim()) return null;
  return (
    <Accordion collapsible className={styles.reasoning}>
      <AccordionItem value="thinking">
        <AccordionHeader
          size="small"
          button={{ className: styles.reasoningButton }}
          icon={live ? <ThinkLoader scale={0.62} /> : <LightbulbRegular />}
        >
          <Caption1>{live ? 'Thinking…' : 'Reasoning'}</Caption1>
        </AccordionHeader>
        <AccordionPanel className={styles.reasoningPanel}>
          <Body1 className={styles.prewrap}>{thinking}</Body1>
        </AccordionPanel>
      </AccordionItem>
    </Accordion>
  );
}

/* Always open, unlike reasoning: a plan is a few lines meant to be read before
 * the work it describes, so hiding it behind a disclosure defeats it. */
export function PlanNote({ plan }: { plan: string }) {
  const styles = useStyles();
  if (!plan.trim()) return null;
  return (
    <div className={mergeClasses(styles.card, styles.pad)}>
      <div className={styles.rowStart}>
        <TaskListSquareLtrRegular className={styles.muted} />
        <div className={styles.grow}>
          <Caption1 className={styles.muted}>Plan</Caption1>
          <Body1 block className={styles.prewrap}>
            {plan}
          </Body1>
        </div>
      </div>
    </div>
  );
}

const TOOL_ICONS: Record<ToolIcon, React.ReactElement> = {
  web: <GlobeRegular />,
  page: <GlobeRegular />,
  file: <DocumentRegular />,
  search: <SearchRegular />,
  folder: <FolderRegular />,
  code: <CodeRegular />,
  memory: <BookmarkRegular />,
  history: <HistoryRegular />,
  skill: <BookRegular />,
  app: <OpenRegular />,
  draw: <PaintBrushRegular />,
  slide: <SlideTextRegular />,
  workspace: <DocumentRegular />,
  info: <InfoRegular />,
  tool: <WrenchRegular />,
};

/* One step, in words (toolWords.ts): an icon for what kind of thing it did
 * and a sentence, with the raw tool name and its own summary on hover. */
export function ToolCallRow({ call }: { call: ToolCall }) {
  const styles = useStyles();
  if (SHOWN_ELSEWHERE.has(call.name) && call.status !== 'error') return null;
  const { icon, text } = toolWords(call.name, call.status, call.arguments);
  return (
    <div className={styles.toolRow} title={[call.name, call.summary].filter(Boolean).join(' · ')}>
      <StatusIcon status={call.status} />
      <span className={mergeClasses(styles.muted, styles.toolIcon)} aria-hidden="true">{TOOL_ICONS[icon]}</span>
      <Caption1 className={mergeClasses(styles.toolText, styles.truncate)}>{text}</Caption1>
      {call.status === 'error' && call.summary && (
        <Caption1 className={mergeClasses(styles.muted, styles.truncate)}>{call.summary}</Caption1>
      )}
    </div>
  );
}

/* One sandbox run: what it printed and what it changed. Collapsed by default —
 * an execution is worth reviewing after the fact, not worth defaulting to full
 * height. Opposite of ComputerTimeline, and on purpose. */
export function ExecutionRun({
  execution,
  onOpenArtifact,
}: {
  execution: Execution;
  onOpenArtifact?: (id: string, name: string) => void;
}) {
  const styles = useStyles();
  const c = execution.changes;
  const changeCount = c ? c.created.length + c.modified.length + c.deleted.length : 0;

  return (
    <Accordion collapsible className={styles.card}>
      <AccordionItem value="exec">
        <AccordionHeader icon={<StatusIcon status={execution.status} />}>
          <div className={styles.row}>
            <CodeRegular className={styles.muted} />
            <Caption1>{execution.summary || `${execution.runtime} run`}</Caption1>
            {changeCount > 0 && (
              <Caption1 className={styles.muted}>
                · {changeCount} file{changeCount === 1 ? '' : 's'} changed
              </Caption1>
            )}
          </div>
        </AccordionHeader>
        <AccordionPanel>
          {c && changeCount > 0 && (
            <div className={mergeClasses(styles.changes, styles.pad)}>
              {c.created.length > 0 && <Caption1>+{c.created.length} created</Caption1>}
              {c.modified.length > 0 && <Caption1>~{c.modified.length} modified</Caption1>}
              {c.deleted.length > 0 && <Caption1 className={styles.bad}>−{c.deleted.length} deleted</Caption1>}
            </div>
          )}
          {execution.output.length > 0 ? (
            <pre className={styles.output}>{execution.output.join('\n')}</pre>
          ) : (
            changeCount === 0 && <Caption1 className={mergeClasses(styles.muted, styles.pad)}>No output.</Caption1>
          )}
          {execution.artifacts.length > 0 && (
            <div className={mergeClasses(styles.chips, styles.pad)}>
              {execution.artifacts.map((a) => (
                <Link key={a.asset_id} onClick={() => onOpenArtifact?.(a.asset_id, a.name)}>
                  {a.name}
                </Link>
              ))}
            </div>
          )}
        </AccordionPanel>
      </AccordionItem>
    </Accordion>
  );
}

const ACTION_ICONS: Record<ComputerAction['kind'], React.ReactElement> = {
  read: <EyeRegular />,
  capture: <DesktopRegular />,
  click: <CursorClickRegular />,
  type: <TextTRegular />,
  scroll: <ArrowSortDownLinesRegular />,
  keys: <KeyboardRegular />,
  undo: <ArrowCounterclockwiseRegular />,
};

/* Shown because the grant really does expire: someone watching an agent work
 * in their editor should see the authority running out, not discover it when
 * an action fails. */
function Remaining({ session }: { session: ComputerSession }) {
  const styles = useStyles();
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (session.endedAt) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [session.endedAt]);

  if (session.endedAt || !session.ttlS) return null;
  const left = Math.max(0, session.ttlS - Math.floor((now - session.startedAt) / 1000));
  return (
    <Caption1 className={mergeClasses(styles.clock, left <= 30 && styles.clockLow)}>
      {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}
    </Caption1>
  );
}

/* What the agent did to an application Primnox does not own.
 *
 * Expanded while the session is live and collapsed once it ends — the opposite
 * of ExecutionRun, deliberately. A sandbox run is worth reviewing afterwards;
 * a click in someone's mail client is worth seeing AS it happens, because that
 * is the only moment anyone can intervene. Nothing here can be undone.
 *
 * It only collapses on its own if the user has not reached in themselves:
 * opening a panel and having it shut a second later is the kind of small
 * betrayal that makes an interface feel like it is fighting you. */
export function ComputerTimeline({
  session,
  onTakeBack,
}: {
  session: ComputerSession;
  /* Let go of every window this conversation controls. Without it the only
   * way to end control from here was holding Esc, which the card never said. */
  onTakeBack?: () => void;
}) {
  const styles = useStyles();
  const live = !session.endedAt;
  const [open, setOpen] = useState<string[]>(live ? ['session'] : []);
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    if (!live && !touched) setOpen([]);
  }, [live, touched]);

  const failed = session.actions.filter((a) => a.status === 'failed').length;
  const done = session.actions.filter((a) => a.status !== 'running').length;

  return (
    <Accordion
      collapsible
      openItems={open}
      onToggle={(_, d) => {
        setTouched(true);
        setOpen(d.openItems as string[]);
      }}
      className={mergeClasses(styles.card, live && styles.cardLive)}
    >
      <AccordionItem value="session">
        <AccordionHeader icon={<DesktopRegular />}>
          <div className={mergeClasses(styles.row, styles.grow)}>
            <Caption1 className={styles.truncate}>
              {live ? 'Controlling' : 'Controlled'} {session.label}
              {session.scope === 'read' ? ' · read only' : ''}
            </Caption1>
            <Caption1 className={styles.muted}>
              {done}/{session.actions.length}
              {failed > 0 ? ` · ${failed} failed` : ''}
            </Caption1>
            <Remaining session={session} />
          </div>
        </AccordionHeader>
        <AccordionPanel>
          {live && onTakeBack && (
            <div className={styles.pad}>
              <Button size="small" icon={<HandRightRegular />} onClick={onTakeBack}>
                Take back control
              </Button>
              <Caption1 className={styles.muted}> or hold Esc</Caption1>
            </div>
          )}
          {session.actions.length === 0 ? (
            <Caption1 className={mergeClasses(styles.muted, styles.pad)}>No actions yet.</Caption1>
          ) : (
            <ul className={styles.actions}>
              {session.actions.map((a) => (
                <li key={a.id} className={styles.action}>
                  <span className={styles.actionIcon}>{ACTION_ICONS[a.kind] ?? <CursorClickRegular />}</span>
                  <div className={styles.grow}>
                    <Caption1 block>{a.description}</Caption1>
                    {a.status === 'failed' && a.detail && (
                      <Caption1 block className={styles.bad}>
                        {a.detail}
                      </Caption1>
                    )}
                  </div>
                  <StatusIcon status={a.status} />
                </li>
              ))}
            </ul>
          )}
          {session.endReason && (
            <Caption1 block className={mergeClasses(styles.muted, styles.pad)}>
              Ended: {session.endReason}
            </Caption1>
          )}
        </AccordionPanel>
      </AccordionItem>
    </Accordion>
  );
}

export function AssetChips({
  assets,
  onOpen,
}: {
  assets: { id: string; name: string; kind: string }[];
  onOpen?: (id: string, name: string) => void;
}) {
  const styles = useStyles();
  if (assets.length === 0) return null;
  return (
    <div className={styles.chips}>
      {assets.map((a) => (
        <span key={a.id} className={styles.chip}>
          <DocumentRegular />
          <Link onClick={() => onOpen?.(a.id, a.name)}>{a.name}</Link>
        </span>
      ))}
    </div>
  );
}
