import { useEffect, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Divider,
  Input,
  Popover,
  PopoverSurface,
  PopoverTrigger,
  Text,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import {
  CheckmarkCircleRegular,
  CircleRegular,
  ClockRegular,
  EditRegular,
  ErrorCircleRegular,
  TaskListLtrRegular,
  WarningRegular,
} from '@fluentui/react-icons';
import { api, type TaskRecord } from '../lib/crs';

const POLL_MS = 5000;

const useStyles = makeStyles({
  trigger: { maxWidth: '280px', minWidth: 0, flexShrink: 1, whiteSpace: 'nowrap' },
  goal: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '160px', minWidth: 0 },
  // Beside the goal on one line: squeezed, the counts used to wrap under it.
  tally: { whiteSpace: 'nowrap', flexShrink: 0 },
  surface: { width: '400px', maxHeight: '480px', overflowY: 'auto', padding: tokens.spacingHorizontalM },
  task: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, padding: `${tokens.spacingVerticalS} 0` },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  grow: { flex: 1, minWidth: 0 },
  counts: { display: 'flex', gap: tokens.spacingHorizontalM, color: tokens.colorNeutralForeground3 },
  bad: { color: tokens.colorPaletteRedForeground1 },
  warn: { color: tokens.colorPaletteMarigoldForeground1 },
  sub: { color: tokens.colorNeutralForeground3 },
  actions: { display: 'flex', gap: tokens.spacingHorizontalXS, flexWrap: 'wrap' },
  edit: { display: 'flex', gap: tokens.spacingHorizontalXS },
});

/* Icon plus word, never colour alone: in dense telemetry a red dot is the only
   thing between "failed" and "running". */
function StatusIcon({ status }: { status: TaskRecord['status'] }) {
  const styles = useStyles();
  switch (status) {
    case 'active':
      return <ClockRegular />;
    case 'blocked':
    case 'partial':
      return <WarningRegular className={styles.warn} />;
    case 'completed':
      return <CheckmarkCircleRegular />;
    case 'failed':
      return <ErrorCircleRegular className={styles.bad} />;
    default:
      return <CircleRegular />;
  }
}

function counts(task: TaskRecord) {
  const done = task.actions.filter((a) => a.status === 'completed').length;
  const failed = task.actions.filter((a) => a.status === 'failed').length;
  // partial and unknown are neither done nor failed; rounding them into either
  // is what the four-valued model exists to stop.
  const unresolved = task.actions.filter((a) => ['partial', 'unknown', 'running', 'pending'].includes(a.status)).length;
  return { done, failed, unresolved, total: task.actions.length };
}

/* Work the assistant believes it is still in the middle of (v2/task_state.py).
 *
 * In the top bar rather than the conversation, because a task you can only see
 * from the chat that started it is one you have to remember to go back to.
 * Polled, not streamed — task state moves at the pace of tool calls — and the
 * repeats pause while the window is hidden, but the first read does not, so a
 * window restored in the background still shows its tasks.
 *
 * Retarget changes the goal the assistant is working toward; finishing lets
 * the backend derive an honest status from what actually ran, or records the
 * task as abandoned.
 */
export function TaskIndicator() {
  const styles = useStyles();
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [editing, setEditing] = useState<string | null>(null);
  const [goal, setGoal] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<{ id: string; text: string } | null>(null);

  const read = async () => {
    try {
      const { tasks: list } = await api.tasks();
      setTasks(list ?? []);
    } catch {
      // The connection indicator already reports a down backend.
      setTasks([]);
    }
  };

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      if (!live) return;
      if (document.visibilityState === 'visible') await read();
      timer = setTimeout(tick, POLL_MS);
    };
    read();
    timer = setTimeout(tick, POLL_MS);
    const onVisible = () => document.visibilityState === 'visible' && read();
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      live = false;
      if (timer) clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, []);

  const act = async (id: string, work: () => Promise<unknown>) => {
    setBusy(id);
    setError(null);
    try {
      await work();
      await read();
    } catch (e) {
      // The backend refuses "finished" while work is unresolved; that refusal
      // is information, not something to swallow.
      setError({ id, text: e instanceof Error ? e.message : 'That did not work.' });
    } finally {
      setBusy(null);
    }
  };

  // GET /tasks already returns only unfinished tasks.
  const open = tasks;
  if (open.length === 0) return null;

  const lead = open[0];
  const leadCounts = counts(lead);

  return (
    <Popover positioning="below-end" withArrow>
      <PopoverTrigger disableButtonEnhancement>
        <Tooltip content={`${open.length} open task${open.length === 1 ? '' : 's'}`} relationship="description">
          <Button appearance="subtle" icon={<TaskListLtrRegular />} className={styles.trigger}>
            <span className={styles.goal}>{lead.goal}</span>
            <Caption1 className={mergeClasses(styles.sub, styles.tally)}>
              {/* A task with no steps has no progress to show; "0/0" read as broken. */}
              {leadCounts.total > 0 ? ` ${leadCounts.done}/${leadCounts.total}` : ''}
              {open.length > 1 ? ` +${open.length - 1}` : ''}
            </Caption1>
          </Button>
        </Tooltip>
      </PopoverTrigger>
      <PopoverSurface className={styles.surface} aria-label="Open tasks">
        <Text weight="semibold">Open tasks</Text>
        {open.map((task, i) => {
          const c = counts(task);
          return (
            <div key={task.id}>
              {i > 0 && <Divider />}
              <div className={styles.task}>
                <div className={styles.head}>
                  <StatusIcon status={task.status} />
                  {editing === task.id ? (
                    <div className={mergeClasses(styles.grow, styles.edit)}>
                      <Input
                        size="small"
                        className={styles.grow}
                        value={goal}
                        onChange={(_, d) => setGoal(d.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && goal.trim()) {
                            act(task.id, () => api.retargetTask(task.id, goal.trim())).then(() => setEditing(null));
                          }
                          if (e.key === 'Escape') setEditing(null);
                        }}
                        autoFocus
                        aria-label="New goal"
                      />
                      <Button
                        size="small"
                        appearance="primary"
                        disabled={!goal.trim() || busy === task.id}
                        onClick={() => act(task.id, () => api.retargetTask(task.id, goal.trim())).then(() => setEditing(null))}
                      >
                        Save
                      </Button>
                    </div>
                  ) : (
                    <Text className={styles.grow}>{task.goal}</Text>
                  )}
                  <Badge appearance="tint" size="small" color={task.status === 'blocked' ? 'warning' : 'informative'}>
                    {task.status}
                  </Badge>
                </div>
                <div className={styles.counts}>
                  <Caption1>
                    {c.done}/{c.total} done
                  </Caption1>
                  {c.failed > 0 && <Caption1 className={styles.bad}>{c.failed} failed</Caption1>}
                  {c.unresolved > 0 && <Caption1 className={styles.warn}>{c.unresolved} unresolved</Caption1>}
                </div>
                {task.latest_observation && <Caption1 className={styles.sub}>{task.latest_observation}</Caption1>}
                {task.next_actions.length > 0 && <Caption1 className={styles.sub}>Next: {task.next_actions[0]}</Caption1>}
                {error?.id === task.id && <Caption1 className={styles.bad}>{error.text}</Caption1>}
                {editing !== task.id && (
                  <div className={styles.actions}>
                    <Button
                      size="small"
                      appearance="subtle"
                      icon={<EditRegular />}
                      onClick={() => {
                        setEditing(task.id);
                        setGoal(task.goal);
                      }}
                    >
                      Change goal
                    </Button>
                    <Button size="small" appearance="subtle" disabled={busy === task.id} onClick={() => act(task.id, () => api.finishTask(task.id))}>
                      Mark finished
                    </Button>
                    <Button
                      size="small"
                      appearance="subtle"
                      disabled={busy === task.id}
                      onClick={() => act(task.id, () => api.finishTask(task.id, 'abandoned'))}
                    >
                      Abandon
                    </Button>
                    {busy === task.id && <GooSpinner size="extra-tiny" />}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </PopoverSurface>
    </Popover>
  );
}
