import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Badge,
  Body1,
  Button,
  Caption1,
  Field,
  Input,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  Radio,
  RadioGroup,
  Spinner,
  Subtitle2,
  Text,
  Title2,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { DeleteRegular, HatGraduationRegular } from '@fluentui/react-icons';
import { StudyStage, type StudyObject, type StudyStyle } from '@primnox/ui';
import { api, type LessonBranch, type LessonDepth, type LessonDetail, type LessonStatus, type LessonSummary } from '../../lib/crs';
import { StudyAsk, answersAt } from './StudyAsk';

/* The Study screen: lessons drawn and narrated step by step.
 *
 * A lesson is written once (by the local model, or built in) and kept, so
 * opening it again resumes at the saved step with earlier answers in place.
 * While the model is still writing, the lesson is polled and new beats join
 * the player as they are saved; the backend never streams these over the
 * conversation socket, which is scoped to chats.
 */

const POLL_MS = 1500;
const STEP_SAVE_MS = 500;
const LAST_LESSON_KEY = 'primnox.study.lastLesson';

const STATUS: Record<LessonStatus, { label: string; color: 'brand' | 'success' | 'warning' | 'informative' | 'danger' }> = {
  generating: { label: 'Writing…', color: 'brand' },
  ready: { label: 'Ready', color: 'success' },
  partial: { label: 'Partly written', color: 'warning' },
  fallback: { label: 'Built-in', color: 'informative' },
  failed: { label: "Couldn't write", color: 'danger' },
};

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%', minHeight: 0 },
  list: {
    width: '320px',
    flex: 'none',
    borderRight: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    display: 'flex',
    flexDirection: 'column',
    minHeight: 0,
  },
  listHeader: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalM,
    padding: tokens.spacingHorizontalL,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  intro: { color: tokens.colorNeutralForeground3 },
  form: { display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalS },
  depth: { display: 'flex', flexDirection: 'row' },
  quick: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS },
  sectionLabel: {
    color: tokens.colorNeutralForeground3,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL} ${tokens.spacingVerticalXS}`,
  },
  rows: { flex: 1, minHeight: 0, overflowY: 'auto' },
  row: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalXXS,
    width: '100%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}`,
    textAlign: 'left',
    color: tokens.colorNeutralForeground1,
    backgroundColor: 'transparent',
    border: 'none',
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  rowActive: { backgroundColor: tokens.colorNeutralBackground1Selected },
  rowTop: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: tokens.spacingHorizontalS },
  rowTitle: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  meta: { color: tokens.colorNeutralForeground3 },
  empty: { padding: tokens.spacingHorizontalL, color: tokens.colorNeutralForeground3 },
  main: { flex: 1, minWidth: 0, minHeight: 0, overflowY: 'auto' },
  pane: {
    maxWidth: '920px',
    margin: '0 auto',
    padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalXXL}`,
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalL,
  },
  paneBar: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: tokens.spacingHorizontalM },
  paneTitle: { display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalXXS, minWidth: 0 },
  confirm: { display: 'flex', alignItems: 'center', columnGap: tokens.spacingHorizontalS },
  waiting: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    rowGap: tokens.spacingVerticalM,
    padding: `${tokens.spacingVerticalXXXL} 0`,
    color: tokens.colorNeutralForeground3,
  },
  layout: { display: 'flex', columnGap: tokens.spacingHorizontalXXL, alignItems: 'flex-start' },
  stage: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalL },
  path: {
    width: '240px',
    flex: 'none',
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalXS,
    '@media (max-width: 1280px)': { display: 'none' },
  },
  pathItem: {
    display: 'flex',
    columnGap: tokens.spacingHorizontalS,
    alignItems: 'flex-start',
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    textAlign: 'left',
    color: tokens.colorNeutralForeground2,
    backgroundColor: 'transparent',
    border: 'none',
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
  },
  pathNow: { backgroundColor: tokens.colorNeutralBackground1Selected, color: tokens.colorNeutralForeground1 },
  pathNum: {
    flex: 'none',
    width: '20px',
    height: '20px',
    borderRadius: tokens.borderRadiusCircular,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: tokens.fontSizeBase100,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStrokeAccessible}`,
  },
  pathNumDone: { backgroundColor: tokens.colorBrandBackground, color: tokens.colorNeutralForegroundOnBrand, border: 'none' },
  pathText: { display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' },
  hero: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalM,
    padding: `${tokens.spacingVerticalXXXL} 0`,
    maxWidth: '56ch',
  },
  heroIcon: { fontSize: '40px', color: tokens.colorBrandForeground1 },
});

function ago(ms: number): string {
  const minutes = Math.round((Date.now() - ms) / 60000);
  const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });
  if (minutes < 60) return rtf.format(-minutes, 'minute');
  if (minutes < 60 * 24) return rtf.format(-Math.round(minutes / 60), 'hour');
  return rtf.format(-Math.round(minutes / 1440), 'day');
}

function remembered(): string | null {
  try { return window.localStorage.getItem(LAST_LESSON_KEY); } catch { return null; }
}

function remember(id: string | null) {
  try {
    if (id) window.localStorage.setItem(LAST_LESSON_KEY, id);
    else window.localStorage.removeItem(LAST_LESSON_KEY);
  } catch {
    // Storage blocked: the lesson just won't reopen by itself next time.
  }
}

export function StudyView() {
  const s = useStyles();
  const [rows, setRows] = useState<LessonSummary[] | null>(null);
  const [builtIn, setBuiltIn] = useState<{ key: string; title: string }[]>([]);
  const [selected, setSelected] = useState<string | null>(remembered);
  const [detail, setDetail] = useState<LessonDetail | null>(null);
  const [topic, setTopic] = useState('');
  const [depth, setDepth] = useState<LessonDepth>('beginner');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  // Bumped to remount the player at a beat picked from the lesson path.
  const [jump, setJump] = useState<{ beat: number; n: number } | null>(null);
  const stepTimer = useRef<number | null>(null);
  // Objects picked on the drawing to ask about; facts are per step, so a new
  // step starts with nothing picked.
  const [selection, setSelection] = useState<string[]>([]);

  const refresh = useCallback(async () => {
    try {
      const out = await api.lessons();
      setRows(out.lessons);
      setBuiltIn(out.built_in);
    } catch (e) {
      setRows([]);
      setError(e instanceof Error ? e.message : 'Couldn’t load your lessons.');
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    setConfirmDelete(false);
    setJump(null);
    setSelection([]);
    remember(selected);
    if (!selected) { setDetail(null); return; }
    let live = true;
    api.lesson(selected)
      .then((d) => { if (live) setDetail(d); })
      .catch(() => { if (live) { setDetail(null); setSelected(null); } });
    return () => { live = false; };
  }, [selected]);

  /* While the model writes, poll; each saved beat joins the player. */
  useEffect(() => {
    if (!detail || detail.status !== 'generating') return;
    const id = detail.id;
    const timer = window.setInterval(async () => {
      try {
        const next = await api.lesson(id);
        setDetail((prev) => (prev && prev.id === id && prev.updated_at === next.updated_at ? prev : next));
        if (next.status !== 'generating') void refresh();
      } catch {
        // A missed poll is retried on the next tick.
      }
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [detail?.id, detail?.status, refresh]);

  const start = async (body: { topic: string; quick?: boolean }) => {
    setBusy(true);
    setError(null);
    try {
      const made = await api.createLesson({ ...body, depth, style: 'whiteboard' });
      setTopic('');
      setDetail(made);
      setSelected(made.id);
      void refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Couldn’t start that lesson.');
    } finally {
      setBusy(false);
    }
  };

  const saveStep = (index: number) => {
    if (!detail) return;
    const id = detail.id;
    if (stepTimer.current !== null) window.clearTimeout(stepTimer.current);
    stepTimer.current = window.setTimeout(() => {
      stepTimer.current = null;
      api.setLessonStep(id, index)
        .then((d) => setRows((r) => r?.map((x) => (x.id === id ? { ...x, current_step: d.current_step } : x)) ?? r))
        .catch(() => undefined);
    }, STEP_SAVE_MS);
    if (detail.current_step !== index) setSelection([]);
    setDetail((d) => (d && d.id === id ? { ...d, current_step: index } : d));
  };

  const addBranch = (branch: LessonBranch) =>
    setDetail((d) => (d ? { ...d, branches: [...(d.branches ?? []), branch] } : d));
  const removeBranch = (id: string) =>
    setDetail((d) => (d ? { ...d, branches: (d.branches ?? []).filter((b) => b.id !== id) } : d));

  const saveStyle = (style: StudyStyle) => {
    if (!detail) return;
    setDetail({ ...detail, style });
    api.setLessonStyle(detail.id, style).catch(() => undefined);
  };

  const answer = (step: number, choice: number) => {
    if (!detail) return;
    const id = detail.id;
    api.answerPrediction(id, step, choice)
      .then((r) => setDetail((d) => (d && d.id === id
        ? { ...d, attempts: [...d.attempts, { step, choice, correct: r.correct, created_at: Date.now() }] }
        : d)))
      .catch(() => undefined);
  };

  const remove = async () => {
    if (!detail) return;
    try {
      await api.deleteLesson(detail.id);
      setSelected(null);
      void refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Couldn’t delete that lesson.');
    }
  };

  /* The first answer to each prediction stands; a resumed lesson shows it. */
  const initialAnswers = useMemo(() => {
    const out: Record<number, number> = {};
    for (const a of detail?.attempts ?? []) if (out[a.step] === undefined) out[a.step] = a.choice;
    return out;
    // Recomputed per lesson, not per answer: the player already holds new ones.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail?.id, jump?.n]);

  const lesson = detail?.lesson ?? null;
  const beats = useMemo(() => [...(lesson?.beats ?? [])].sort((a, b) => a.index - b.index), [lesson]);
  const generating = detail?.status === 'generating';
  // Stable between renders, so saving the step doesn't hand the player a new
  // lesson (which would restart what it is drawing).
  const playable = useMemo(() => (lesson ? { ...lesson, beats } : null), [lesson, beats]);
  const step = detail?.current_step ?? 0;
  const objectsHere = useMemo(() => {
    const map = new Map<string, StudyObject>();
    for (const frame of beats[step]?.frames ?? []) for (const o of frame.objects) map.set(o.id, o);
    return map;
  }, [beats, step]);
  const branches = detail?.branches ?? [];
  const pins = useMemo(
    () => answersAt(branches, step).flatMap((b, i) => b.refers_to.map((id) => ({ id, label: String(i + 1) }))),
    [branches, step],
  );

  return (
    <div className={s.root}>
      <aside className={s.list} aria-label="Lessons">
        <div className={s.listHeader}>
          <Title2 as="h1">Study</Title2>
          <Caption1 className={s.intro}>
            Lessons drawn and explained step by step. Your local model writes them, so nothing leaves this PC.
          </Caption1>
          <form
            className={s.form}
            onSubmit={(e) => {
              e.preventDefault();
              if (topic.trim()) void start({ topic });
            }}
          >
            <Field label="What do you want to learn?">
              <Input
                value={topic}
                onChange={(_, d) => setTopic(d.value)}
                placeholder="AVL rotations, binary search…"
                maxLength={300}
                disabled={busy}
              />
            </Field>
            <RadioGroup
              className={s.depth}
              layout="horizontal"
              value={depth}
              onChange={(_, d) => setDepth(d.value as LessonDepth)}
              aria-label="Depth"
            >
              <Radio value="beginner" label="Beginner" />
              <Radio value="detailed" label="Detailed" />
            </RadioGroup>
            <Button appearance="primary" type="submit" disabled={busy || !topic.trim()}>
              {busy ? 'Starting…' : 'Start lesson'}
            </Button>
          </form>
          {builtIn.length > 0 && (
            <div className={s.form}>
              <Caption1 className={s.intro}>Or open a built-in lesson right away:</Caption1>
              <div className={s.quick}>
                {builtIn.map((b) => (
                  <Button key={b.key} size="small" disabled={busy} onClick={() => void start({ topic: b.title, quick: true })}>
                    {b.title}
                  </Button>
                ))}
              </div>
            </div>
          )}
        </div>

        <Caption1 className={s.sectionLabel}>Your lessons</Caption1>
        <div className={s.rows}>
          {rows === null && <Spinner size="tiny" className={s.empty} />}
          {rows?.length === 0 && <Body1 className={s.empty}>No lessons yet. Start one above.</Body1>}
          {rows?.map((r) => (
            <button
              key={r.id}
              type="button"
              className={mergeClasses(s.row, r.id === selected && s.rowActive)}
              aria-current={r.id === selected ? 'page' : undefined}
              onClick={() => setSelected(r.id)}
            >
              <span className={s.rowTop}>
                <Text weight="semibold" className={s.rowTitle}>{r.title}</Text>
                <Badge appearance="tint" size="small" color={STATUS[r.status].color}>{STATUS[r.status].label}</Badge>
              </span>
              <Caption1 className={s.meta}>
                {r.beats ? `Step ${Math.min(r.current_step + 1, r.beats)} of ${r.beats} · ` : ''}{ago(r.updated_at)}
              </Caption1>
            </button>
          ))}
        </div>
      </aside>

      <main className={s.main}>
        <div className={s.pane}>
          {error && (
            <MessageBar intent="error">
              <MessageBarBody>{error}</MessageBarBody>
              <MessageBarActions>
                <Button size="small" appearance="transparent" onClick={() => setError(null)}>Dismiss</Button>
              </MessageBarActions>
            </MessageBar>
          )}

          {!detail && (
            <div className={s.hero}>
              <HatGraduationRegular className={s.heroIcon} aria-hidden />
              <Subtitle2 as="h2">Learn a concept by watching it happen</Subtitle2>
              <Body1 className={s.intro}>
                Type a topic and your local model plans a lesson: the drawing is computed by Primnox, so every step is
                right, and it stops to ask what you think happens next. Built-in lessons open without waiting.
              </Body1>
            </div>
          )}

          {detail && (
            <>
              <div className={s.paneBar}>
                <div className={s.paneTitle}>
                  <Caption1 className={s.meta}>{detail.topic}</Caption1>
                </div>
                {confirmDelete ? (
                  <div className={s.confirm}>
                    <Caption1>Delete this lesson?</Caption1>
                    <Button size="small" appearance="primary" onClick={() => void remove()}>Delete</Button>
                    <Button size="small" onClick={() => setConfirmDelete(false)}>Cancel</Button>
                  </div>
                ) : (
                  <Button size="small" appearance="subtle" icon={<DeleteRegular />} onClick={() => setConfirmDelete(true)}>
                    Delete
                  </Button>
                )}
              </div>

              {detail.reason && detail.status !== 'generating' && (
                <MessageBar intent={detail.status === 'failed' ? 'error' : detail.status === 'ready' ? 'info' : 'warning'}>
                  <MessageBarBody>{detail.reason}</MessageBarBody>
                  {detail.status === 'failed' && (
                    <MessageBarActions>
                      <Button size="small" onClick={() => void start({ topic: detail.topic })}>Try again</Button>
                    </MessageBarActions>
                  )}
                </MessageBar>
              )}

              {playable && beats.length > 0 ? (
                <div className={s.layout}>
                  <div className={s.stage}>
                    <StudyStage
                      key={`${detail.id}:${jump?.n ?? 0}`}
                      lesson={playable}
                      style={detail.style}
                      onStyleChange={saveStyle}
                      initialBeat={jump?.beat ?? detail.current_step}
                      onBeatChange={saveStep}
                      initialAnswers={initialAnswers}
                      onAnswer={answer}
                      pending={generating}
                      selected={selection}
                      onSelect={setSelection}
                      pins={pins}
                    />
                    <StudyAsk
                      lessonId={detail.id}
                      step={step}
                      objects={objectsHere}
                      selection={selection}
                      onSelectionChange={setSelection}
                      branches={branches}
                      onBranchAdded={addBranch}
                      onBranchRemoved={removeBranch}
                      onGoToStep={(beat) => setJump({ beat, n: (jump?.n ?? 0) + 1 })}
                    />
                  </div>
                  <nav className={s.path} aria-label="Lesson path">
                    <Caption1 className={s.meta}>Lesson path</Caption1>
                    {beats.map((b, i) => (
                      <button
                        key={b.index}
                        type="button"
                        className={mergeClasses(s.pathItem, i === detail.current_step && s.pathNow)}
                        aria-current={i === detail.current_step ? 'step' : undefined}
                        onClick={() => setJump({ beat: i, n: (jump?.n ?? 0) + 1 })}
                      >
                        <span className={mergeClasses(s.pathNum, i < detail.current_step && s.pathNumDone)}>{i + 1}</span>
                        <Caption1 className={s.pathText}>{b.beat.say}</Caption1>
                      </button>
                    ))}
                    {generating && <Caption1 className={s.meta}>More steps are on the way…</Caption1>}
                  </nav>
                </div>
              ) : generating ? (
                <div className={s.waiting} role="status">
                  <Spinner />
                  <Body1>Your local model is planning this lesson. The first step usually takes a little while.</Body1>
                </div>
              ) : null}
            </>
          )}
        </div>
      </main>
    </div>
  );
}
