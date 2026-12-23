import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { keyHint } from '../shortcuts';
import type { CSSProperties, ReactNode } from 'react';
import { Button, makeStyles, Tooltip } from '@fluentui/react-components';
import '@fontsource/geist-mono/400.css';
import '@fontsource/geist-mono/500.css';
import '@fontsource/geist-mono/600.css';
import '@fontsource/geist-mono/700.css';
import '@fontsource/patrick-hand/400.css';
import { objectLabel, onDeviceFor, PnxSearch20, SkeletonRows, STUDY_FONT, StudyStage, studyVar as v, type StudyObject, useStudyVars } from '@primnox/ui';
import { api, type LessonBranch, type LessonCanvasObject, type LessonDepth, type LessonDetail, type LessonSummary, type ModelProfiles, type CourseMap, type CourseSource, type CourseTopic, type StudyCourse, type LessonState, type ReviewOverview, type ReviewScope, ApiError, errorText } from '../../lib/crs';
import { StudyKeeping } from './study/StudyKeeping';
import { AllowMore } from '../settings/SpendSection';
import { FilePreviewDialog, type PreviewTarget } from '../FilePreviewDialog';
import { createAutosaver, type Autosaver, type SaveStatus } from '../data/autosave';
import { StudyCanvas, type CanvasApi, type CanvasTool, type ConnectorSpec } from './study/StudyCanvas';
import {
  BranchCard,
  ConceptsCard,
  LessonPathCard,
  OutsideCard,
  SourceExcerpt,
  StartLessonCard,
  StatusCard,
  StickyNote,
  citationOf,
  type ConceptLine,
} from './study/StudyCards';
import { AskBar, CanvasToolbar, CodeLesson, TextLesson, type LessonFormat } from './study/StudyBars';
import { snippetFor } from './study/codeSnippets';
import { StudyCoursePage, StudyHome, lessonToContinue } from './study/StudyHome';
import { StudyCourseForm } from './study/StudyCourseForm';
import { StudyStory } from './study/StudyStory';
import { StudyExam } from './study/StudyExam';
import { StudyReview } from './study/StudyReview';
import { EngineSimulator } from './study/EngineSimulator';
import { ModelSimulator } from './study/ModelSimulator';
import { modelFor } from './study/models/models';
import { StudyMaterialPicker } from './study/StudyMaterialPicker';
import { failed } from '../../lib/notice';
import { sayAloud, useLessonVoice } from '../speech';

/* The Study screen: the design board's Home, then its lesson canvas, with
 * real lessons.
 *
 * Positions are the board's, in canvas units: the lesson path at the left
 * edge, the lesson card and its prediction in the middle, branches and related
 * concepts to the right, notes beyond them. The canvas pans and zooms, so a
 * narrow window shows the same layout smaller rather than a different one.
 *
 * A lesson is written once and kept: reopening resumes at the saved step with
 * earlier answers in place. While the model writes, the lesson is polled and
 * new beats join the card as they are saved.
 */

const POLL_MS = 1500;
const STEP_SAVE_MS = 500;
const REVIEW_POLL_MS = 4000;
const LAST_LESSON_KEY = 'primnox.study.lastLesson';

/* What the quiet save status says. A saved change says nothing. */
const SAVE_TEXT: Record<SaveStatus, string> = {
  saved: '',
  saving: 'Saving…',
  retrying: 'Not saved yet. Trying again.',
  failed: 'Couldn’t save this change. Your copy is kept.',
};

const COL = {
  left: { x: 20, y: 76, w: 236 },
  lesson: { x: 316, y: 76, w: 520 },
  right: { x: 876, y: 76, w: 300 },
  note: { x: 1206, y: 92, w: 150, h: 110, gap: 140 },
};
const COLUMN_GAP = 24;

const useStyles = makeStyles({
  page: { display: 'flex', flex: 1, minHeight: 0, minWidth: 0, height: '100%', fontFamily: STUDY_FONT },
  // Until the lesson list is in. It used to be a blank page, for two seconds
  // while the backend was held up checking for Ollama.
  loading: { flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' },
  column: { position: 'absolute', display: 'flex', flexDirection: 'column', rowGap: `${COLUMN_GAP}px` },
  hint: {
    position: 'absolute',
    left: '50%',
    top: '64px',
    transform: 'translateX(-50%)',
    zIndex: 3,
    padding: '6px 12px',
    borderRadius: '12px',
    fontSize: '12px',
    backgroundColor: v('brandChip'),
    color: v('brandText'),
    border: `1px solid ${v('cardBorder')}`,
  },
  crumbs: { display: 'flex', alignItems: 'center', columnGap: '8px', fontSize: '13px', color: v('text3'), fontFamily: STUDY_FONT },
  crumbNow: { color: v('text'), fontWeight: 600 },
  saveNote: { fontSize: '12px', color: v('text3'), whiteSpace: 'nowrap' },
  crumbBack: {
    pointerEvents: 'auto', border: 0, padding: '2px 4px', margin: '0 -4px', borderRadius: '4px', background: 'transparent',
    color: v('text3'), font: 'inherit', cursor: 'pointer',
    ':hover': { color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}` },
  },
  quiz: {
    border: 0, padding: '2px 4px', margin: '0 -4px', borderRadius: '4px', backgroundColor: 'transparent', color: v('brandText'),
    font: 'inherit', fontWeight: 600, cursor: 'pointer',
    ':hover': { textDecorationLine: 'underline' },
    ':focus-visible': { outline: `2px solid ${v('brand')}` },
  },
  /* Model chip, then search at the bar's end, where the top bar keeps search. */
  homeBar: { display: 'flex', alignItems: 'center', justifyContent: 'flex-end', columnGap: '8px', width: '100%' },
  modelChip: { display: 'inline-flex', alignItems: 'center', columnGap: '6px', height: '24px', padding: '0 10px', fontSize: '12px', color: v('text2') },
  modelDot: { width: '7px', height: '7px', borderRadius: '50%', backgroundColor: v('brand') },
});

/* What a topic builds on and leads to, per engine. A course graph would
   supply this; until then it is the standard order the topics are taught in. */
function relatedFor(lesson: LessonDetail['lesson']): { builds: string[]; next: string[] } | null {
  const engine = lesson?.engine as { name?: string; params?: Record<string, unknown>; ops?: { op?: string; args?: Record<string, unknown> }[] } | null;
  switch (engine?.name) {
    case 'avl': return { builds: ['BST ordering', 'Tree height', 'Balance factor'], next: ['Red-black trees'] };
    case 'search': return { builds: ['Arrays', 'Sorted order'], next: ['Binary search trees'] };
    case 'graph': return engine.ops?.[0]?.op === 'dfs'
      ? { builds: ['Graphs', 'Stacks'], next: ['Topological sort'] }
      : { builds: ['Graphs', 'Queues'], next: ['Shortest paths'] };
    case 'linear': return engine.params?.kind === 'queue'
      ? { builds: ['Arrays'], next: ['Breadth-first search'] }
      : engine.params?.kind === 'both'
        ? { builds: ['Stacks', 'Queues'], next: ['Breadth-first search', 'Depth-first search'] }
        : { builds: ['Arrays'], next: ['Recursion'] };
    case 'sorting': {
      const algo = engine.ops?.[0]?.args?.algorithm;
      return algo === 'merge' ? { builds: ['Arrays', 'Recursion'], next: ['Quick sort'] }
        : algo === 'quick' ? { builds: ['Arrays', 'Recursion'], next: ['Heaps and heapsort'] }
          : algo === 'bubble' || algo === 'selection' ? { builds: ['Arrays', 'Comparisons'], next: ['Insertion sort'] }
            : { builds: ['Arrays', 'Comparisons'], next: ['Merge sort'] };
    }
    default: return null;
  }
}

function modelLabel(model: string): string {
  const base = model.split(':')[0].split('/').pop() ?? model;
  const m = base.match(/^([a-z]+)(\d[\d.]*)/i);
  return m ? `${m[1][0].toUpperCase()}${m[1].slice(1)} ${m[2]}` : base;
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

/* The lesson as the backend has it now, with what the learner has done here
   kept as it is on screen: their step, answers, questions and notes are saved a
   moment after they are made, so a copy read in between is behind on them. */
function refreshed(here: LessonDetail, next: LessonDetail): LessonDetail {
  return { ...next, current_step: here.current_step, attempts: here.attempts, branches: here.branches, objects: here.objects };
}

const at = (x: number, y: number, w: number): CSSProperties => ({ left: x, top: y, width: w });

export function StudyView({ onTitle, onInside, onSearch, homeSignal, incognito = false, startTopic = null, onStartTopicUsed, startReview = false, onStartReviewUsed }: {
  /* An incognito chat is open: lessons are saved, so Study is not offered there. */
  incognito?: boolean;
  onTitle?: (node: ReactNode | null) => void;
  /** Whether a course or a lesson is open, rather than the list of them. */
  onInside?: (inside: boolean) => void;
  /* Opens the app's search, from the search box the home puts in the title bar. */
  onSearch?: () => void;
  /* Changes when the rail's Study item is clicked while Study is open. */
  homeSignal?: number;
  /* A topic a chat handed over ("teach me X", "Open as a lesson"): its lesson
     opens, or is started if there is none yet. Reported used once acted on. */
  startTopic?: string | null;
  onStartTopicUsed?: () => void;
  /* Asked for from Home: open in the round of what is due. */
  startReview?: boolean;
  onStartReviewUsed?: () => void;
} = {}) {
  const s = useStyles();
  const vars = useStudyVars();
  const canvas = useRef<CanvasApi | null>(null);
  const askInput = useRef<HTMLInputElement>(null);
  const [screen, setScreen] = useState<'home' | 'course' | 'lesson' | 'review' | 'exam'>('home');
  const [examId, setExamId] = useState('');
  const screenNow = useRef(screen);
  screenNow.current = screen;
  const [courses, setCourses] = useState<StudyCourse[]>([]);
  // What is due, and the round that is open: what it asks about, and the screen it goes back to.
  const [due, setDue] = useState<ReviewOverview | null>(null);
  const [round, setRound] = useState<{ scope: ReviewScope; title: string | null; from: 'home' | 'course' | 'lesson' } | null>(null);
  const [subjects, setSubjects] = useState<{ key: string; label: string }[]>([]);
  // The course page open, and the course a new lesson is started in.
  const [courseId, setCourseId] = useState<string | null>(null);
  const [startCourse, setStartCourse] = useState<string | null>(null);
  // The course stays while the dialog fades out, so its title doesn't flip.
  const [courseForm, setCourseForm] = useState<{ course: StudyCourse | null; open: boolean }>({ course: null, open: false });
  // The open course's documents (null while they load), and the picker that adds them.
  const [material, setMaterial] = useState<CourseSource[] | null>(null);
  const [picking, setPicking] = useState(false);
  // The course laid out from its material: of the course page, or of the
  // course the open lesson is in (to say what comes after it).
  const [courseMap, setCourseMap] = useState<{ of: string; map: CourseMap } | null>(null);
  const [rows, setRows] = useState<LessonSummary[] | null>(null);
  const [recentAnswers, setRecentAnswers] = useState<number[]>([]);
  const [contDetail, setContDetail] = useState<LessonDetail | null>(null);
  // A step to open at, for a lesson that is still loading (the home's "Fix").
  const pendingStep = useRef<number | null>(null);
  const [builtIn, setBuiltIn] = useState<{ key: string; title: string }[]>([]);
  const [selected, setSelected] = useState<string | null>(remembered);
  const [loaded, setDetail] = useState<LessonDetail | null>(null);
  // Only ever the lesson that is open: while another loads, the last one is not
  // shown in its place, nor asked about or answered by mistake.
  const detail = loaded && loaded.id === selected ? loaded : null;
  // The open lesson for work that ends later, when another may have been opened.
  const openId = useRef(selected);
  openId.current = selected;
  const listed = useRef(rows);
  listed.current = rows;
  const [loadError, setLoadError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [tool, setTool] = useState<CanvasTool>('select');
  const [wanted, setWanted] = useState<LessonFormat>('visual');
  const [selection, setSelection] = useState<string[]>([]);
  const [connectFrom, setConnectFrom] = useState<string | null>(null);
  const [models, setModels] = useState<ModelProfiles | null>(null);
  // Bumped to remount the card at the lesson's step, when that was picked from
  // elsewhere on the canvas. The step itself is only in `detail`: kept here too,
  // it was the one last picked, and the card went back to it when reopened.
  const [jump, setJump] = useState(0);
  const aloud = useLessonVoice();
  // A question is being asked, or its answer read: the lesson keeps quiet
  // meanwhile and picks up where it was after.
  const [talking, setTalking] = useState(false);
  const [answerRead, setAnswerRead] = useState<LessonBranch | null>(null);
  useEffect(() => (answerRead ? sayAloud(answerRead.answer, () => setAnswerRead(null)) : undefined), [answerRead]);
  useEffect(() => { setAnswerRead(null); }, [selected, aloud.on]);
  const voice = aloud.available ? { on: aloud.on, onToggle: aloud.toggle, say: sayAloud, hold: talking || !!answerRead } : undefined;
  const stepSave = useRef<{ id: string; index: number; timer: number } | null>(null);
  // Counts the steps the backend has kept, which is what "Keeping in mind" is read from.
  const [stepsSaved, setStepsSaved] = useState(0);
  // "Keeping in mind" for the open lesson, read again when the step or the
  // lesson's questions and answers change.
  const [keeping, setKeeping] = useState<LessonState | null>(null);
  // A source document open in the app's preview (read-only).
  const [preview, setPreview] = useState<PreviewTarget | null>(null);
  // Notes and their positions are saved as the learner works, not per change:
  // see data/autosave.ts. The status is shown quietly in the breadcrumb.
  const [saveState, setSaveState] = useState<SaveStatus | null>(null);
  const notesSaver = useRef<Autosaver<LessonCanvasObject & { lessonId: string }> | null>(null);
  if (notesSaver.current === null) {
    notesSaver.current = createAutosaver<LessonCanvasObject & { lessonId: string }>({
      save: async (items) => {
        const byLesson = new Map<string, LessonCanvasObject[]>();
        for (const { lessonId, ...obj } of items) {
          byLesson.set(lessonId, [...(byLesson.get(lessonId) ?? []), obj as LessonCanvasObject]);
        }
        for (const [lessonId, objects] of byLesson) await api.saveLessonObjects(lessonId, objects);
      },
      onStatus: setSaveState,
    });
  }
  // Leaving the screen sends what is still waiting, so nothing the learner moved is lost.
  useEffect(() => () => { void notesSaver.current?.flush(); }, []);
  const [now, setNow] = useState(() => Date.now());

  const refreshDue = useCallback(() => {
    // Without it the home is as it was before Review: nothing to say about it.
    api.review().then(setDue).catch(() => undefined);
  }, []);
  const refresh = useCallback(async () => {
    refreshDue();
    try {
      const out = await api.lessons();
      setRows(out.lessons);
      setBuiltIn(out.built_in);
      setRecentAnswers(out.recent_answers ?? []);
      setLoadError(null);
      api.courses().then((c) => { setCourses(c.courses); setSubjects(c.subjects); }).catch(() => undefined);
      if (!out.lessons.length) setStarting(true);
    } catch (e) {
      // Not an empty list: that told someone with lessons they had none, and
      // had a chat's topic written a second time.
      setLoadError(errorText(e, 'Your lessons couldn’t be read. Try again.'));
    }
  }, [refreshDue]);

  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => { api.models().then(setModels).catch(() => undefined); }, []);
  /* While the model writes a finished lesson's questions, and when the window
     is looked at again: left open overnight, it said nothing was due. */
  const showsDue = screen === 'home' || screen === 'course';
  useEffect(() => {
    if (!showsDue) return;
    const timer = due?.writing ? window.setInterval(refreshDue, REVIEW_POLL_MS) : undefined;
    window.addEventListener('focus', refreshDue);
    return () => { window.clearInterval(timer); window.removeEventListener('focus', refreshDue); };
  }, [showsDue, due?.writing, refreshDue]);

  useEffect(() => {
    setJump(0);
    setSelection([]);
    setConnectFrom(null);
    remember(selected);
    if (!selected) { setDetail(null); return; }
    let live = true;
    api.lesson(selected)
      .then((d) => {
        if (!live) return;
        // Written ahead of being asked for, it joins the list now that it is opened.
        if (listed.current && !listed.current.some((r) => r.id === d.id)) void refresh();
        const at = pendingStep.current;
        pendingStep.current = null;
        if (at !== null && at !== d.current_step) {
          api.setLessonStep(d.id, at).catch(() => undefined);
          setDetail({ ...d, current_step: at });
          setJump(1);
        } else {
          setDetail(d);
        }
        setStarting(false);
      })
      .catch((e) => {
        if (!live) return;
        setDetail(null);
        setSelected(null);
        // At startup it is only the lesson remembered from last time, which may be gone.
        if (screenNow.current === 'lesson') failed('Could not open that lesson.')(e);
      });
    return () => { live = false; };
  }, [selected]);

  const contId = rows ? lessonToContinue(rows)?.id ?? null : null;
  useEffect(() => {
    if (screen !== 'home' || !contId || contId === detail?.id) return;
    let live = true;
    api.lesson(contId).then((d) => { if (live) setContDetail(d); }).catch(() => undefined);
    return () => { live = false; };
  }, [screen, contId, detail?.id]);

  /* While the model writes, poll; each saved beat joins the card, and so do
     the questions it writes once the steps are done. */
  const beingWritten = detail?.status === 'generating' || detail?.questions === 'writing';
  useEffect(() => {
    if (!detail || !beingWritten) return;
    const id = detail.id;
    const timer = window.setInterval(async () => {
      try {
        const next = await api.lesson(id);
        // An answer that lands after another lesson was opened is not that lesson's.
        setDetail((prev) => (prev?.id !== id || (prev.updated_at === next.updated_at && prev.questions === next.questions)
          ? prev : refreshed(prev, next)));
        if (next.status !== 'generating' && next.questions !== 'writing') void refresh();
      } catch {
        // A missed poll is retried on the next tick.
      }
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [detail?.id, beingWritten, refresh]);

  /* While a lesson is written, say how long it has taken: a minute of
     silence reads as broken. */
  useEffect(() => {
    if (detail?.status !== 'generating') return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [detail?.status]);
  const since = detail?.writing_since ?? detail?.created_at;
  const elapsed = detail?.status === 'generating' && since
    ? (() => { const s = Math.max(0, Math.round((now - since) / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; })()
    : null;

  // A course's documents are read after they're added; the card says how far
  // along that is until each one has its pages (or turns out to have none).
  const materialFor = screen === 'course' ? courseId : null;
  const stillReading = (material ?? []).some((m) => m.state === 'waiting' || m.state === 'reading');
  useEffect(() => {
    if (!materialFor) return;
    // The last course's material could land after this one's and be listed under it.
    let live = true;
    setMaterial(null);
    api.courseSources(materialFor).then((r) => live && setMaterial(r.sources)).catch(() => live && setMaterial([]));
    return () => {
      live = false;
    };
  }, [materialFor]);
  useEffect(() => {
    if (!materialFor || !stillReading) return;
    let live = true;
    const timer = window.setInterval(() => {
      api.courseSources(materialFor).then((r) => live && setMaterial(r.sources)).catch(() => undefined);
    }, 2000);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [materialFor, stillReading]);

  // The map is worked out from the material, the lessons and where each one
  // is, so it is read again when any of those may have moved.
  const atEnd = !!detail?.lesson && detail.status !== 'generating' && detail.current_step >= detail.lesson.beats.length - 1;
  const mapOf = screen === 'course' ? courseId : screen === 'lesson' && atEnd ? detail?.course_id ?? null : null;
  const map = courseMap && courseMap.of === mapOf ? courseMap.map : null;
  const mapMoves = !!map && (map.reading > 0 || map.topics.some((t) => t.state === 'writing' || t.ahead === 'writing'));
  const materialKey = (material ?? []).map((m) => `${m.asset_id}:${m.state}`).join();
  const readMap = useCallback(() => {
    if (mapOf) api.courseMap(mapOf).then((m) => setCourseMap({ of: mapOf, map: m })).catch(() => undefined);
  }, [mapOf]);
  useEffect(readMap, [readMap, materialKey, rows, stepsSaved]);
  useEffect(() => {
    if (!mapMoves) return;
    const timer = window.setInterval(readMap, 2000);
    return () => window.clearInterval(timer);
  }, [mapMoves, readMap]);

  const keepingFor = starting ? null : detail?.id ?? null;
  const keepingCount = `${detail?.attempts.length ?? 0}:${detail?.branches.length ?? 0}:${detail?.lesson?.beats.length ?? 0}`;
  useEffect(() => {
    if (!keepingFor) { setKeeping(null); return; }
    let live = true;
    api.lessonState(keepingFor).then((d) => { if (live) setKeeping(d); }).catch(() => { if (live) setKeeping(null); });
    return () => { live = false; };
    // The backend reads it at the step it has saved, so it is asked again once
    // a step is kept: asked as the step changed, it was always one behind.
  }, [keepingFor, stepsSaved, keepingCount]);
  const changeKeeping = (change: (id: string) => Promise<LessonState>) => {
    if (!detail) return;
    const id = detail.id;
    change(id).then((d) => { if (openId.current === id) setKeeping(d); }).catch(failed('Could not change what this lesson keeps.'));
  };

  const lesson = detail?.lesson ?? null;
  const beats = useMemo(() => [...(lesson?.beats ?? [])].sort((a, b) => a.index - b.index), [lesson]);
  const playable = useMemo(() => (lesson ? { ...lesson, beats } : null), [lesson, beats]);
  const step = Math.min(detail?.current_step ?? 0, Math.max(beats.length - 1, 0));
  const generating = detail?.status === 'generating';
  const branches = detail?.branches ?? [];
  const notes = detail?.objects ?? [];
  // Where "Back to step N" points: the step the learner's last question came
  // from, while they are somewhere else on the lesson. It is read from the saved
  // branches, so it is still offered after the lesson is reopened.
  const lastBranch = branches[branches.length - 1];
  const returnStep = lastBranch && lastBranch.step !== step ? lastBranch.step : null;
  const returnBeat = returnStep !== null ? beats.find((b) => b.index === returnStep) : undefined;
  const returnTarget = returnBeat
    ? { step: returnBeat.index, caption: String(returnBeat.beat.say ?? '').split(/(?<=[.!?])\s/)[0].slice(0, 70) }
    : null;

  const courseOf = (id: string | null | undefined) => (id ? courses.find((c) => c.id === id) ?? null : null);
  const crumbCourse = screen === 'course' || screen === 'exam' ? courseOf(courseId)
    : screen === 'lesson' ? courseOf(starting ? startCourse : detail?.course_id) : null;

  /* The title bar carries the board's breadcrumb and the model chip. */
  const activeProfile = models?.profiles.find((p) => p.name === models.active) ?? null;
  const local = activeProfile ? onDeviceFor(activeProfile.kind, activeProfile.base_url) : false;
  /* Read at click time: the app passes a new search callback each render, and
     as a dependency it re-ran the effect below, which re-renders the app —
     a loop ("Maximum update depth exceeded"). */
  const searchRef = useRef(onSearch);
  searchRef.current = onSearch;
  useEffect(() => {
    if (!onTitle) return;
    const chip = activeProfile && (
      <span className={s.modelChip}>
        <span className={s.modelDot} aria-hidden="true" />
        {`${modelLabel(activeProfile.model)} · ${local ? 'on this PC' : 'in the cloud'}`}
      </span>
    );
    onTitle(screen === 'home' ? (
      <div className={s.homeBar} style={vars}>
        {/* The same search as the app's top bar: an icon, not a wide field
            (the calm pass of 2026-11-25 took the field out everywhere else). */}
        {chip}
        <Tooltip content={`Search (${keyHint(['Ctrl', 'K'])})`} relationship="label">
          <Button appearance="subtle" size="large" icon={<PnxSearch20 />} onClick={() => searchRef.current?.()} aria-keyshortcuts="Control+K" />
        </Tooltip>
      </div>
    ) : (
      <div style={{ ...vars, display: 'flex', alignItems: 'center', columnGap: 16 }}>
        <nav aria-label="Breadcrumb" className={s.crumbs}>
          <button type="button" className={s.crumbBack} onClick={() => goHome()}>Study</button>
          {crumbCourse && (
            <>
              <span aria-hidden="true">›</span>
              {screen === 'course'
                ? <span className={s.crumbNow}>{crumbCourse.code || crumbCourse.name}</span>
                : <button type="button" className={s.crumbBack} onClick={() => openCourse(crumbCourse.id)}>{crumbCourse.code || crumbCourse.name}</button>}
            </>
          )}
          {screen === 'review' && <><span aria-hidden="true">›</span><span className={s.crumbNow}>Review</span></>}
          {screen === 'exam' && <><span aria-hidden="true">›</span><span className={s.crumbNow}>Practice exam</span></>}
          {screen === 'lesson' && detail && !starting && <><span aria-hidden="true">›</span><span className={s.crumbNow}>{detail.title}</span></>}
        </nav>
        {saveState && saveState !== 'saved' && (
          <span role="status" aria-live="polite" className={s.saveNote}>{SAVE_TEXT[saveState]}</span>
        )}
        {chip}
      </div>
    ));
    // goHome only reads setters and refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onTitle, screen, starting, detail?.title, activeProfile?.model, local, vars, s, detail, crumbCourse, saveState]);
  useEffect(() => () => onTitle?.(null), [onTitle]);
  useEffect(() => {
    onInside?.(screen !== 'home');
    return () => onInside?.(false);
  }, [onInside, screen]);

  const objectsHere = useMemo(() => {
    const map = new Map<string, StudyObject>();
    for (const frame of beats[step]?.frames ?? []) for (const o of frame.objects) map.set(o.id, o);
    return map;
  }, [beats, step]);
  const label = (id: string) => {
    const obj = objectsHere.get(id);
    return obj ? objectLabel(obj) : id;
  };

  const hereBranches = branches.filter((b) => b.step === step && b.on_topic);
  const outside = branches.filter((b) => !b.on_topic);
  /* What a branch hangs from: what the learner asked about, else the first
     object the answer is about. */
  const anchorOf = (b: LessonBranch): string | null => b.selected[0] ?? b.refers_to[0] ?? null;
  /* One answer on a step is joined to its object by a line, as on the board;
     with several, numbered pins say which answer belongs to which object. */
  const numbered = hereBranches.length > 1;
  const pins = useMemo(
    () => (numbered
      ? hereBranches.flatMap((b, i) => { const a = anchorOf(b); return a ? [{ id: a, label: String(i + 1) }] : []; })
      : []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [branches, step, numbered],
  );

  const predictionBeats = beats.filter((b) => b.beat.predict);
  const answeredSteps = new Set((detail?.attempts ?? []).map((a) => a.step));
  /* The answers so far, for whenever the card is put back on screen. Worked out
     once per lesson, it left out the ones given since, and a lesson resumed
     from the home asked them again. */
  const initialAnswers: Record<number, number> = {};
  for (const a of detail?.attempts ?? []) initialAnswers[a.step] ??= a.choice;

  // What the caption at this step quotes, each with the document and page it is from.
  const cited = (beats.find((b) => b.index === step)?.beat.sources ?? []).slice(0, 3);

  const related = relatedFor(lesson);
  const studiedTitles = (rows ?? []).filter((r) => r.beats > 0 && r.current_step >= r.beats - 1).map((r) => r.title.toLowerCase());
  const conceptLines = (names: string[], kind: 'builds' | 'next'): ConceptLine[] =>
    names.map((name) => {
      if (kind === 'next') return { name, state: 'next', note: 'Next' };
      const studied = studiedTitles.some((t) => t.includes(name.toLowerCase().split(' ')[0]));
      return { name, state: studied ? 'done' : 'now', note: studied ? 'Studied' : 'Not yet' };
    });

  const firstSignal = useRef(homeSignal);
  useEffect(() => {
    if (homeSignal !== firstSignal.current) goHome();
    // goHome only reads setters and refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [homeSignal]);

  // ── actions ───────────────────────────────────────────────────────────────
  const goHome = () => {
    setScreen('home');
    setTool('select');
    void refresh();
  };

  const openLesson = (id: string, at?: number) => {
    setStarting(false);
    setWanted('visual');
    setScreen('lesson');
    if (id === selected && detail?.id === id) {
      if (at !== undefined && at !== detail.current_step) goToStep(at);
      return;
    }
    pendingStep.current = at ?? null;
    setSelected(id);
  };

  const newLesson = (inCourse: string | null = null) => {
    setStartCourse(inCourse);
    setStarting(true);
    setScreen('lesson');
  };

  const openCourse = (id: string) => {
    setCourseId(id);
    setScreen('course');
    void refresh();
  };

  const saveCourse = async (input: { name: string; code?: string; subject?: string; exam_at?: number | null }) => {
    const editing = courseForm.course;
    const saved = editing ? await api.updateCourse(editing.id, input) : await api.createCourse(input);
    setCourses((list) => [saved, ...list.filter((c) => c.id !== saved.id)]);
    if (!editing) openCourse(saved.id);
  };

  const addMaterial = async (assetId: string) => {
    if (!courseId) return;
    setMaterial((await api.addCourseSource(courseId, assetId)).sources);
  };

  const uploadMaterial = async (file: File) => {
    if (!courseId) return;
    const asset = await api.upload(file);
    await addMaterial(asset.id);
  };

  const removeMaterial = (assetId: string) => {
    if (!courseId) return;
    setMaterial((list) => list && list.filter((m) => m.asset_id !== assetId));
    api.removeCourseSource(courseId, assetId)
      .catch(() => api.courseSources(courseId))  // put back what is really there
      .then((r) => setMaterial(r.sources))
      .catch(() => undefined);
  };

  const removeCourse = async (id: string) => {
    // Taken off the screen only once it is gone: a failed delete vanished and came back later.
    const gone = await api.deleteCourse(id).then(() => true, (e) => (failed('Could not delete that course.')(e), false));
    if (!gone) return;
    setCourses((list) => list.filter((c) => c.id !== id));
    goHome();
  };

  const start = async (body: { topic: string; quick?: boolean; depth: LessonDepth }, inCourse: string | null = startCourse) => {
    setBusy(true);
    setStartError(null);
    try {
      const made = await api.createLesson({ ...body, style: 'clean', course_id: inCourse });
      setDetail(made);
      setSelected(made.id);
      setStarting(false);
      void refresh();
      return true;
    } catch (e) {
      setStartError(errorText(e, 'Couldn’t start that lesson.'));
      // The start card says so itself; from "Try again" there is no card to say it.
      if (!starting) failed('Could not start that lesson.')(e);
      return false;
    } finally {
      setBusy(false);
    }
  };

  /* A topic of a course's map: its lesson, or one written for it now. */
  const openTopic = (inCourse: string, topic: Pick<CourseTopic, 'ask' | 'lesson_id' | 'state'>) => {
    if (topic.lesson_id) {
      openLesson(topic.lesson_id);
      return;
    }
    if (busy) return;
    setWanted('visual');
    void start({ topic: topic.ask, depth: 'beginner' }, inCourse).then((made) => made && setScreen('lesson'));
  };

  const markTopics = (keys: string[], mark: 'known' | 'skipped' | null) => {
    if (!courseId) return;
    const of = courseId;
    api.markCourseTopics(of, keys, mark)
      .then((m) => setCourseMap({ of, map: m }))
      .catch(failed('That could not be saved.'));
  };

  /* Written afresh, beside this one: it is a built-in lesson, or nobody knows
     what its other steps were to be. */
  const again = () => {
    if (detail && !busy) void start({ topic: detail.topic, depth: detail.depth }, detail.course_id);
  };

  /* What the model hasn't written of this lesson, in its own place: the steps
     after the app was closed, the ones it never answered for, or all of it. */
  const goOn = (auto = false) => {
    if (!detail) return;
    const id = detail.id;
    api.continueLesson(id, auto)
      .then((next) => {
        setDetail((d) => (d?.id === id ? refreshed(d, next) : d));
        if (next.status === 'generating') void refresh();
      })
      .catch(auto ? () => undefined : failed('The rest of that lesson could not be started.'));
  };
  // Opening it is enough, when the backend says it is worth asking again. Once
  // for each time it was cut short: a step taken in it doesn't ask twice.
  const wentOn = useRef('');
  const cutShort = screen === 'lesson' && !starting && detail && (detail.unwritten?.auto || detail.questions === 'wanted')
    ? `${detail.id}:${detail.reason}` : '';
  useEffect(() => {
    if (!cutShort) { wentOn.current = ''; return; }
    if (wentOn.current === cutShort) return;
    wentOn.current = cutShort;
    goOn(true);
    // Acts on a lesson being opened; goOn reads the one that is.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cutShort]);

  // A topic from a chat. Waits for the lesson list, so a lesson already made
  // on the same topic (the chat's button pressed twice) is reopened, not remade.
  // Each topic is handled once: the parent clears it only after its next render,
  // and an effect run again before then (StrictMode does exactly that) made the
  // same lesson twice — "teach me how a hash map works" left two "A hash map"s.
  const handledTopic = useRef<string | null>(null);
  useEffect(() => {
    const topic = startTopic?.trim();
    if (!topic) {
      handledTopic.current = null;
      return;
    }
    if (rows === null || incognito || handledTopic.current === topic) return;
    handledTopic.current = topic;
    onStartTopicUsed?.();
    const same = rows.find((r) => r.topic.trim().toLowerCase() === topic.toLowerCase());
    if (same) {
      openLesson(same.id);
      return;
    }
    setStartCourse(null);
    setStarting(false);
    setWanted('visual');
    setScreen('lesson');
    setSelected(null); // not the last lesson while this one is made
    setBusy(true);
    setStartError(null);
    api.createLesson({ topic, depth: 'beginner', style: 'clean', course_id: null })
      .then((made) => {
        setDetail(made);
        setSelected(made.id);
        void refresh();
      })
      .catch((e) => {
        setStarting(true);
        setStartError(errorText(e, 'Couldn’t start that lesson.'));
      })
      .finally(() => setBusy(false));
    // Acts on a new topic once the list is in; the rest are setters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startTopic, rows === null]);

  const goToStep = (index: number) => {
    if (!detail) return;
    saveStep(index);
    setJump((n) => n + 1);
  };

  const sendStep = (lessonId: string, to: number): Promise<void> => {
    if (stepSave.current) window.clearTimeout(stepSave.current.timer);
    stepSave.current = null;
    return api.setLessonStep(lessonId, to)
      .then((d) => {
        setRows((r) => r?.map((x) => (x.id === lessonId ? { ...x, current_step: d.current_step } : x)) ?? r);
        setStepsSaved((n) => n + 1);
      })
      .catch(() => undefined);
  };

  const saveStep = (index: number) => {
    if (!detail) return;
    const id = detail.id;
    const waiting = stepSave.current;
    if (waiting) {
      window.clearTimeout(waiting.timer);
      // Another lesson's step, opened from within the wait: it is still sent.
      if (waiting.id !== id) void sendStep(waiting.id, waiting.index);
    }
    stepSave.current = { id, index, timer: window.setTimeout(() => void sendStep(id, index), STEP_SAVE_MS) };
    if (detail.current_step !== index) setSelection([]);
    setDetail((d) => (d && d.id === id ? { ...d, current_step: index } : d));
  };

  /* A round of review. A step still waiting to be saved goes first: it may be
     the one that finishes the lesson the round is about. */
  const openReview = async (scope: ReviewScope, title: string | null = null) => {
    const waiting = stepSave.current;
    if (waiting) await sendStep(waiting.id, waiting.index);
    const from = screenNow.current === 'review' || screenNow.current === 'exam' ? 'home' : screenNow.current;
    setRound({ scope, title, from });
    setScreen('review');
  };
  const closeReview = () => {
    const from = round?.from ?? 'home';
    if (from === 'home') goHome();
    else { setScreen(from); void refresh(); }
  };
  // From Home's tile. The parent clears it after its next render, as with a topic.
  useEffect(() => {
    if (!startReview || incognito) return;
    onStartReviewUsed?.();
    void openReview({});
    // Acts on the ask alone.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startReview]);

  const answer = (beat: number, choice: number) => {
    if (!detail) return;
    const id = detail.id;
    api.answerPrediction(id, beat, choice)
      .then((r) => setDetail((d) => (d && d.id === id
        ? { ...d, attempts: [...d.attempts, { step: beat, choice, correct: r.correct, created_at: Date.now() }] }
        : d)))
      .catch(failed('Your answer could not be saved.'));
  };

  const ask = async (question: string) => {
    if (!detail) return;
    const id = detail.id;
    const branch = await api.askLesson(id, { question, selected: selection, step });
    // The model takes seconds; the answer belongs to the lesson it was asked in.
    setDetail((d) => (d?.id === id ? { ...d, branches: [...d.branches, branch] } : d));
    if (aloud.on && openId.current === id) setAnswerRead(branch);
  };

  const removeBranch = (branchId: string) => {
    if (!detail) return;
    const before = detail;
    setAnswerRead((b) => (b?.id === branchId ? null : b));
    setDetail((d) => (d ? { ...d, branches: d.branches.filter((b) => b.id !== branchId) } : d));
    api.deleteLessonBranch(detail.id, branchId).catch((e) => {
      setDetail((d) => (d?.id === before.id ? before : d));
      failed('Could not remove that branch.')(e);
    });
  };

  const tryValue = async (value: string) => {
    if (!detail) return;
    const id = detail.id;
    const next = await api.tryLessonValue(id, value);
    if (openId.current === id) {
      setDetail((d) => (d?.id === id ? { ...refreshed(d, next), current_step: next.current_step } : d));
      setJump((n) => n + 1);
    }
    void refresh();
  };

  const saveNote = (note: LessonCanvasObject) => {
    if (!detail) return;
    setDetail((d) => (d ? { ...d, objects: d.objects.map((o) => (o.id === note.id ? note : o)) } : d));
    notesSaver.current?.queue({ ...note, lessonId: detail.id });
  };

  const addNote = () => {
    if (!detail) return;
    const c = canvas.current?.viewCenter() ?? { x: COL.note.x, y: COL.note.y };
    const free = notes.length === 0 && (canvas.current?.shows(COL.note.x, COL.note.y, COL.note.w, COL.note.h) ?? true);
    const note: LessonCanvasObject = {
      id: `co_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`,
      kind: 'note',
      // The first note goes where the board keeps it, if that's on screen;
      // otherwise, and for later ones, where you are looking.
      x: free ? COL.note.x : c.x - COL.note.w / 2,
      y: free ? COL.note.y : c.y - COL.note.h / 2,
      w: COL.note.w,
      h: COL.note.h,
      data: { text: '' },
      created_by: 'user',
    };
    setDetail((d) => (d ? { ...d, objects: [...d.objects, note] } : d));
    notesSaver.current?.queue({ ...note, lessonId: detail.id });
  };

  const deleteNote = (noteId: string) => {
    if (!detail) return;
    const id = detail.id;
    const note = detail.objects.find((o) => o.id === noteId);
    setDetail((d) => (d?.id === id ? { ...d, objects: d.objects.filter((o) => o.id !== noteId) } : d));
    // Nothing may save it again after it is gone.
    const dropped = notesSaver.current?.drop(noteId) ?? Promise.resolve();
    dropped.then(() => api.deleteLessonObject(id, noteId)).catch((e) => {
      // Deleted before it was ever saved: there is nothing to delete there.
      if (e instanceof ApiError && e.status === 404) return;
      if (note) {
        setDetail((d) => (d?.id === id ? { ...d, objects: [...d.objects, note] } : d));
        notesSaver.current?.queue({ ...note, lessonId: id });
      }
      failed('Could not delete that note.')(e);
    });
  };

  /* Selecting on the drawing; in connect mode, the pick ends a connector. */
  const onDrawingSelect = (ids: string[]) => {
    if (tool === 'connect') {
      const picked = ids.find((id) => !selection.includes(id)) ?? null;
      const note = notes.find((n) => n.id === connectFrom);
      if (picked && note) {
        const links = Array.from(new Set([...(note.data.links ?? []), picked]));
        saveNote({ ...note, data: { ...note.data, links } });
        setConnectFrom(null);
        setTool('select');
      }
      return;
    }
    setSelection(ids);
  };

  const removeLesson = async () => {
    if (!detail) return;
    const gone = await api.deleteLesson(detail.id).then(() => true, (e) => (failed('Could not delete that lesson.')(e), false));
    if (!gone) return;
    setSelected(null);
    setStarting(true);
    void refresh();
  };

  /* What the lesson can be tried out on. An algorithm is its own engine; a
     topic a science model covers is better served by it than by moving the
     lesson's formula or taking a part out of its diagram. */
  const engineRuns = detail?.simulate ?? null;
  const model = engineRuns && !['maths', 'diagram'].includes(engineRuns) ? null : modelFor(detail?.title, detail?.topic);
  const simulator = !detail || !playable ? null
    : model ? <ModelSimulator key={detail.id} lessonId={detail.id} model={model} />
      : engineRuns ? <EngineSimulator key={detail.id} lessonId={detail.id} engine={engineRuns} /> : null;
  // Known only once the lesson is here: until then nothing is said to be missing.
  const missing: Partial<Record<LessonFormat, string>> = playable ? {
    ...(snippetFor(playable) ? {} : { code: 'This lesson has no code to show' }),
    ...(simulator ? {} : { simulate: 'This lesson has nothing to try out' }),
  } : {};
  // The way last picked, or the drawing where this lesson doesn't have it.
  const format = missing[wanted] ? 'visual' : wanted;

  // ── connectors ────────────────────────────────────────────────────────────
  const lessonCard = '[data-canvas-part="lesson"]';
  const connectors: ConnectorSpec[] = [];
  if (cited.length && format === 'visual') {
    connectors.push({ id: 'source', from: { selector: '[data-source-card]', side: 'right', at: 0.4 }, to: { selector: lessonCard, side: 'left', at: 0.55 }, tone: 'source', endDot: true });
  }
  const newest = hereBranches[hereBranches.length - 1];
  const newestAnchor = newest ? anchorOf(newest) : null;
  if (newest && newestAnchor && format === 'visual') {
    connectors.push({
      id: 'branch',
      from: { selector: `${lessonCard} [data-object-id="${CSS.escape(newestAnchor)}"]`, side: 'right' },
      to: { selector: `[data-branch="${newest.id}"]`, side: 'left', at: 0.15 },
      tone: 'branch',
      endDot: true,
    });
  }
  if (related && playable) {
    connectors.push({ id: 'concepts', from: { selector: lessonCard, side: 'right', at: 0.75 }, to: { selector: '[data-concepts]', side: 'left', at: 0.15 }, tone: 'muted' });
  }
  if (format === 'visual') {
    for (const n of notes) {
      for (const target of n.data.links ?? []) {
        if (!objectsHere.has(target)) continue;
        connectors.push({
          id: `note:${n.id}:${target}`,
          from: { selector: `[data-note="${n.id}"]`, side: 'left', at: 0.5 },
          to: { selector: `${lessonCard} [data-object-id="${CSS.escape(target)}"]`, side: 'right' },
          tone: 'branch',
        });
      }
    }
  }

  // ── the middle of the canvas ──────────────────────────────────────────────
  // What the course has after this lesson. Its own last step may not be saved
  // yet, in which case the map still says "carry on" with this one.
  const nextTopic = detail && map
    ? map.topics.find((t) => t.key === map.next && t.lesson_id !== detail.id)
      ?? map.topics.find((t) => !t.extra && t.lesson_id !== detail.id && !['done', 'known', 'skipped'].includes(t.state)) ?? null
    : null;
  let middle: ReactNode;
  if (!starting && (busy || (selected && !detail))) {
    middle = <StatusCard busy title={busy ? 'Starting this lesson' : 'Opening this lesson'} body="It opens here in a moment." />;
  } else if (starting || !detail) {
    middle = (
      <StartLessonCard
        courses={courses}
        courseId={startCourse}
        onCourse={setStartCourse}
        builtIn={builtIn}
        busy={busy}
        error={startError}
        onStart={(b) => void start(b)}
        onCancel={detail ? () => setStarting(false) : undefined}
      />
    );
  } else if (playable && beats.length > 0) {
    if (format === 'simulate') middle = simulator;
    else if (format === 'text') middle = <TextLesson lesson={playable} step={step} onStep={goToStep} />;
    else if (format === 'code') middle = <CodeLesson lesson={playable} step={step} onStep={goToStep} />;
    else if (format === 'story') middle = <StudyStory lessonId={detail.id} lesson={playable} step={step} answers={initialAnswers} onStep={goToStep} onAnswer={answer} voice={voice} />;
    else {
      middle = (
        <StudyStage
          key={`${detail.id}:${jump}`}
          lesson={playable}
          style="clean"
          initialBeat={detail.current_step}
          onBeatChange={saveStep}
          initialAnswers={initialAnswers}
          onAnswer={answer}
          // Only when there are steps to come: the last one is the end of a
          // lesson that is only having its wording finished.
          pending={generating && (detail.unwritten?.missing ?? 1) > 0}
          selected={selection}
          onSelect={onDrawingSelect}
          pins={pins}
          voice={voice}
          tryLabel={detail.try_value}
          onTryValue={tryValue}
          ending={(
            <>
              That’s the whole lesson. Its questions come back in Review before you’d forget them.{' '}
              <button type="button" className={s.quiz} onClick={() => void openReview({ lesson_id: detail.id, ahead: true }, detail.title)}>Quiz me on it now</button>
              {nextTopic && detail.course_id && (
                <>
                  {' '}or go on to{' '}
                  <button type="button" className={s.quiz} disabled={busy} onClick={() => openTopic(detail.course_id!, nextTopic)}>{nextTopic.title}</button>
                </>
              )}
            </>
          )}
        />
      );
    }
  } else if (generating) {
    middle = (
      <StatusCard
        busy
        title="Planning this lesson"
        body={`Usually a minute or two; steps appear here as they're written.${elapsed !== null ? ` ${elapsed} so far.` : ''}`}
        secondary={{ label: 'Stop', run: () => void removeLesson() }}
      />
    );
  } else {
    middle = (
      <StatusCard
        title="This lesson couldn’t be written"
        body={detail.reason ?? 'The model didn’t produce a lesson.'}
        action={detail.limit_reached ? undefined : { label: 'Try again', run: () => goOn() }}
        extra={detail.limit_reached && <AllowMore onAllowed={() => goOn()} />}
      />
    );
  }

  const selectionChips = selection.map((id) => ({ id, label: label(id) }));

  const form = (
    <StudyCourseForm
      open={courseForm.open}
      course={courseForm.course}
      subjects={subjects}
      onSave={saveCourse}
      onClose={() => setCourseForm((f) => ({ ...f, open: false }))}
    />
  );

  const openedCourse = courseOf(courseId);
  // Lessons are saved, so Study is not offered in an incognito chat: the page
  // says so rather than showing lessons or a way to start one.
  if (incognito) {
    return (
      <div className={s.page} style={vars}>
        <StatusCard
          title="Study is off in incognito"
          body="Lessons are kept on this PC, and an incognito chat keeps nothing. Leave incognito to study."
        />
      </div>
    );
  }
  if (screen === 'review' && round) {
    return (
      <div className={s.page} style={vars}>
        <StudyReview scope={round.scope} title={round.title} onDone={closeReview} onOpenLesson={openLesson} />
      </div>
    );
  }
  if (screen === 'exam' && openedCourse) {
    return (
      <div className={s.page} style={vars}>
        <StudyExam
          key={examId}
          examId={examId}
          courseName={openedCourse.code || openedCourse.name}
          onDone={() => openCourse(openedCourse.id)}
          onLearn={(t) => openTopic(openedCourse.id, { ...t, state: t.lesson_id ? 'done' : 'new' })}
          onOpenPage={(id, name) => setPreview({ id, name })}
          onAnother={(e) => {
            api.createExam(openedCourse.id, e.planned, e.scope)
              .then((made) => setExamId(made.id)).catch(failed('The exam could not be started.'));
          }}
        />
        <FilePreviewDialog target={preview} onClose={() => setPreview(null)} />
      </div>
    );
  }
  if (screen === 'course' && openedCourse) {
    return (
      <div className={s.page} style={vars}>
        <StudyCoursePage
          course={openedCourse}
          rows={(rows ?? []).filter((r) => r.course_id === openedCourse.id)}
          onOpen={openLesson}
          onNewLesson={() => newLesson(openedCourse.id)}
          onEdit={() => setCourseForm({ course: openedCourse, open: true })}
          onDelete={() => void removeCourse(openedCourse.id)}
          material={material}
          onAddMaterial={() => setPicking(true)}
          onRemoveMaterial={removeMaterial}
          ready={due?.courses.find((c) => c.course_id === openedCourse.id && c.cards > 0) ?? null}
          onReview={(ahead) => void openReview({ course_id: openedCourse.id, ahead }, openedCourse.name)}
          map={map}
          busy={busy}
          onTopic={(t) => openTopic(openedCourse.id, t)}
          onMark={markTopics}
          onExam={(id) => { setExamId(id); setScreen('exam'); }}
        />
        <StudyMaterialPicker
          open={picking}
          attached={(material ?? []).map((m) => m.asset_id)}
          load={() => api.assets().then((r) => r.assets)}
          onAdd={addMaterial}
          onUpload={uploadMaterial}
          onClose={() => setPicking(false)}
        />
        {form}
      </div>
    );
  }

  if (screen !== 'lesson') {
    return (
      <div className={s.page} style={vars}>
        {rows ? (
          <StudyHome
            rows={rows}
            recentAnswers={recentAnswers}
            continueDetail={contId && contId === detail?.id ? detail : contDetail}
            onOpen={openLesson}
            onNew={() => newLesson()}
            courses={courses}
            onOpenCourse={openCourse}
            onNewCourse={() => setCourseForm({ course: null, open: true })}
            review={due}
            onReview={(ahead) => void openReview({ ahead })}
            onTopic={openTopic}
            busy={busy}
          />
        ) : loadError ? (
          <div className={s.loading}>
            <StatusCard title="Your lessons couldn’t be loaded" body={loadError} action={{ label: 'Try again', run: () => void refresh() }} />
          </div>
        ) : (
          <div className={s.loading} role="status">
            <SkeletonRows rows={3} label="Loading your lessons…" />
          </div>
        )}
        {form}
      </div>
    );
  }

  return (
    <div className={s.page} style={vars}>
      <StudyCanvas
        tool={tool}
        apiRef={canvas}
        connectors={connectors}
        layoutKey={[detail?.id, detail?.updated_at, step, format, branches.length, notes.map((n) => `${n.id}${n.x},${n.y}`).join('|'), jump].join(':')}
        onBackgroundClick={() => { setSelection([]); setConnectFrom(null); }}
        overlays={
          <>
            <CanvasToolbar
              tool={tool}
              onTool={(t) => { setTool(t); setConnectFrom(null); }}
              format={format}
              onFormat={setWanted}
              onAddNote={addNote}
              onBranch={() => askInput.current?.focus()}
              missing={missing}
            />
            {tool === 'connect' && (
              <div className={s.hint} role="status">
                {connectFrom ? 'Now click something on the drawing to connect the note to it.' : 'Click a note, then something on the drawing.'}
              </div>
            )}
            <AskBar
              ref={askInput}
              selection={selectionChips}
              onRemove={(id) => setSelection(selection.filter((x) => x !== id))}
              onAsk={ask}
              disabled={!playable || starting}
              returnTo={returnTarget}
              onReturn={() => { if (returnTarget) goToStep(returnTarget.step); }}
              lessonId={detail?.id}
              onHear={detail ? (wav) => api.hearQuestion(detail.id, wav) : undefined}
              onTalking={setTalking}
            />
          </>
        }
      >
        <div className={s.column} style={at(COL.left.x, COL.left.y, COL.left.w)}>
          <div data-canvas-item="path">
            <LessonPathCard
              lessons={(rows ?? []).filter((r) => !detail?.course_id || r.course_id === detail.course_id)}
              title={courseOf(detail?.course_id)?.name ?? 'Your lessons'}
              currentId={detail?.id ?? null}
              step={step}
              beats={beats.length}
              predictions={{ total: predictionBeats.length, answered: predictionBeats.filter((b) => answeredSteps.has(b.index)).length }}
              onOpen={(id) => openLesson(id)}
              onNew={() => newLesson(detail?.course_id ?? null)}
              onDelete={() => void removeLesson()}
              onCheckpoint={() => {
                const open = predictionBeats.find((b) => !answeredSteps.has(b.index)) ?? predictionBeats[0];
                if (open) { setWanted('visual'); goToStep(open.index); }
              }}
            />
          </div>
          {detail?.reason && !generating && detail.status !== 'failed' && (
            <div data-canvas-item="info">
              <StatusCard
                title="About this lesson"
                body={detail.reason}
                action={detail.limit_reached ? undefined
                  : detail.unwritten ? { label: detail.unwritten.missing ? 'Write the rest' : detail.unwritten.steps === 1 ? 'Try that step again' : 'Try those steps again', run: () => goOn() }
                    : detail.status === 'fallback' ? { label: 'Ask the model again', run: again }
                      : detail.status === 'partial' ? { label: 'Write it again', run: again } : undefined}
                extra={detail.limit_reached && <AllowMore onAllowed={() => (detail.unwritten ? goOn() : again())} />}
              />
            </div>
          )}
          {generating && beats.length > 0 && !!detail?.unwritten?.steps && (
            <div data-canvas-item="info">
              <StatusCard
                title={detail.unwritten.missing ? 'Writing the rest of this lesson' : 'Finishing this lesson'}
                busy
                body={`${detail.unwritten.steps} ${detail.unwritten.steps === 1 ? 'step' : 'steps'} to go${elapsed !== null ? `, ${elapsed} so far` : ''}. ${
                  detail.unwritten.missing ? 'You can start on the ones that are here.' : 'You can read on; its wording changes as it’s written.'}`}
              />
            </div>
          )}
          {keeping && (
            <div data-canvas-item="keeping">
              <StudyKeeping
                state={keeping}
                onEdit={(key, text) => changeKeeping((id) => api.editLessonState(id, key, text))}
                onRemove={(key) => changeKeeping((id) => api.removeLessonState(id, key))}
                onRestore={(key) => changeKeeping((id) => api.restoreLessonState(id, key))}
              />
            </div>
          )}
          {cited.map((src, i) => (
            <div key={`${src.asset_id}:${src.page}:${i}`} data-canvas-item="source" data-source-card={i === 0 ? '' : undefined}>
              <SourceExcerpt quote={src.quote} {...citationOf(lesson?.material, src)}
                onOpen={(assetId, name) => setPreview({ id: assetId, name })} />
            </div>
          ))}
        </div>

        <div className={s.column} style={at(COL.lesson.x, COL.lesson.y, COL.lesson.w)} data-canvas-item="lesson">
          {middle}
        </div>

        {detail && !starting && (
          <div className={s.column} style={at(COL.right.x, COL.right.y, COL.right.w)}>
            {[...hereBranches].reverse().map((b: LessonBranch) => (
              <div key={b.id} data-canvas-item="branch">
                <BranchCard
                  branch={b}
                  number={numbered ? hereBranches.indexOf(b) + 1 : null}
                  fromLabel={anchorOf(b) ? label(anchorOf(b) as string) : null}
                  refLabels={b.refers_to.map((id) => ({ id, label: label(id) }))}
                  onRemove={() => removeBranch(b.id)}
                  onSelectRef={(id) => setSelection([id])}
                  reading={answerRead?.id === b.id}
                  onRead={aloud.available ? () => setAnswerRead(answerRead?.id === b.id ? null : b) : undefined}
                />
              </div>
            ))}
            {related && playable && (
              <div data-canvas-item="concepts" data-concepts="">
                <ConceptsCard buildsOn={conceptLines(related.builds, 'builds')} leadsTo={conceptLines(related.next, 'next')} />
              </div>
            )}
            {outside.length > 0 && (
              <div data-canvas-item="outside"><OutsideCard branches={outside} onRemove={removeBranch} /></div>
            )}
          </div>
        )}

        {detail && !starting && notes.map((n) => (
          <StickyNote
            key={n.id}
            note={n}
            getZoom={() => canvas.current?.zoom() ?? 1}
            connectMode={tool === 'connect'}
            onSave={saveNote}
            onDelete={() => deleteNote(n.id)}
            onPick={() => setConnectFrom(n.id)}
          />
        ))}
      </StudyCanvas>
      <FilePreviewDialog target={preview} onClose={() => setPreview(null)} />
    </div>
  );
}

