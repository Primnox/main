import { useEffect, useRef, useState } from 'react';
import { makeStyles, mergeClasses, Tooltip } from '@fluentui/react-components';
import { PnxSpeaker16, STUDY_FONT, STUDY_MONO, StudyChoices, StudyFigure, figureHeight, studyVar as v, type StudyLesson, type StudyVoice } from '@primnox/ui';
import { api, errorText, type LessonStory } from '../../../lib/crs';
import { AllowMore } from '../../settings/SpendSection';
import { StatusCard } from './StudyCards';

/* The Story format: the same steps told as one short story (study/story.py),
 * a scene at a time over the step's own drawing, so what stands for what is on
 * screen while it is read. A question the lesson asks is asked here too, at
 * the moment the story stops, and the answer counts the same.
 *
 * Choosing the format is the ask: the story is written the first time it is
 * opened, and kept. */

const POLL_MS = 1500;
const ABOUT_MAX = 80;

const useStyles = makeStyles({
  card: {
    width: '520px', boxSizing: 'border-box', backgroundColor: v('card'), border: `1px solid ${v('focusBorder')}`,
    borderRadius: '16px', boxShadow: v('cardShadow'), fontFamily: STUDY_FONT, color: v('text'),
  },
  head: { minHeight: '52px', boxSizing: 'border-box', display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: '12px', padding: '8px 16px', borderBottom: `1px solid ${v('rule')}` },
  title: { flex: 1, minWidth: 0, fontWeight: 600, fontSize: '14px', overflowWrap: 'anywhere' },
  count: { fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '12px', color: v('text3'), whiteSpace: 'nowrap' },
  voice: {
    width: '28px', height: '28px', flex: 'none', display: 'grid', placeItems: 'center', borderRadius: '8px', border: 0, padding: 0,
    backgroundColor: 'transparent', color: v('text3'), cursor: 'pointer',
    ':hover': { backgroundColor: v('raised'), color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  voiceOn: { backgroundColor: v('brandChip'), color: v('brandText'), ':hover': { backgroundColor: v('brandChip'), color: v('brandText') } },
  body: { padding: '4px 20px 16px' },
  scene: { margin: '4px 0 0', fontSize: '17px', lineHeight: '28px', overflowWrap: 'anywhere' },
  small: { margin: '4px 0 0', fontSize: '12px', lineHeight: '18px', color: v('text3') },
  bad: { color: v('alert') },
  cast: { margin: '14px 0 0', padding: '10px 14px', borderRadius: '12px', backgroundColor: v('raised'), fontSize: '13px', lineHeight: '20px', display: 'grid', gridTemplateColumns: 'auto 1fr', columnGap: '12px', rowGap: '2px' },
  castHead: { gridColumn: '1 / -1', color: v('text3'), fontSize: '12px' },
  who: { fontWeight: 600 },
  is: { margin: 0, color: v('text2') },
  ask: { marginTop: '16px', paddingTop: '14px', borderTop: `1px solid ${v('rule')}` },
  question: { fontSize: '14px', fontWeight: 600, lineHeight: '20px' },
  nav: { marginTop: '16px', display: 'flex', columnGap: '8px' },
  btn: {
    minHeight: '32px', padding: '0 14px', borderRadius: '8px', border: 0, backgroundColor: v('raised'), color: v('text2'),
    fontFamily: STUDY_FONT, fontSize: '13px', cursor: 'pointer', whiteSpace: 'nowrap',
    ':disabled': { opacity: 0.45, cursor: 'default' },
    ':hover': { color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  main: { backgroundColor: v('brand'), color: v('onBrand'), fontWeight: 600, ':hover': { color: v('onBrand') } },
  retell: { padding: '12px 20px 16px', borderTop: `1px solid ${v('rule')}` },
  retellRow: { marginTop: '6px', display: 'flex', columnGap: '8px' },
  about: {
    flex: 1, minWidth: 0, height: '32px', boxSizing: 'border-box', padding: '0 12px', borderRadius: '8px',
    border: `1px solid ${v('line')}`, backgroundColor: v('input'), color: v('text'), fontFamily: STUDY_FONT, fontSize: '13px',
    '::placeholder': { color: v('text3') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  label: { fontSize: '13px', color: v('text2') },
});

/* Reads the story aloud, a scene after the other, and stops at a question
 * until it is answered (or passed over with Next). Switched on for lessons, it
 * waits here for a press: a story that starts talking by itself is a fright. */
function ReadStory({ voice, at, scene, question, verdict, last, onNext }: {
  voice: StudyVoice;
  at: number;
  scene: string;
  question: string | null;
  /* What came of the answer; null while it is open. */
  verdict: string | null;
  last: boolean;
  onNext: () => void;
}) {
  const s = useStyles();
  const [started, setStarted] = useState(false);
  const [read, setRead] = useState<{ at: number; lines: string[] }>({ at: -1, lines: [] });
  const heard = read.at === at ? read.lines : [];
  const live = started && voice.on;
  const [line, text]: [string, string] = !live || voice.hold ? ['', '']
    : !heard.includes('scene') ? ['scene', scene]
      : question && !verdict ? (heard.includes('question') ? ['', ''] : ['question', question])
        : verdict && heard.includes('question') && !heard.includes('verdict') ? ['verdict', verdict] : ['on', ''];
  const now = useRef({ say: voice.say, onNext });
  now.current = { say: voice.say, onNext };
  useEffect(() => {
    if (!line) return;
    if (line === 'on') {
      // The breath between two scenes.
      const timer = window.setTimeout(() => (last ? setStarted(false) : now.current.onNext()), 600);
      return () => window.clearTimeout(timer);
    }
    return now.current.say(text, () => setRead((r) => ({ at, lines: [...(r.at === at ? r.lines : []), line] })));
  }, [line, text, last, at]);
  return (
    <Tooltip content={live ? 'Stop reading aloud' : 'Read the story aloud, with the voice on this computer'} relationship="description" withArrow>
      <button type="button" className={mergeClasses(s.voice, live && s.voiceOn)} aria-label="Read aloud" aria-pressed={live}
        onClick={() => { voice.onToggle(!live); setStarted(!live); setRead({ at: -1, lines: [] }); }}>
        <PnxSpeaker16 />
      </button>
    </Tooltip>
  );
}

export function StudyStory({ lessonId, lesson, step, answers, onStep, onAnswer, voice }: {
  lessonId: string;
  lesson: StudyLesson;
  step: number;
  /* The predictions answered so far: beat -> choice. */
  answers: Record<number, number>;
  onStep: (step: number) => void;
  onAnswer: (beat: number, choice: number) => void;
  /* Left out where this computer has no voice. */
  voice?: StudyVoice;
}) {
  const s = useStyles();
  const [told, setTold] = useState<LessonStory | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [about, setAbout] = useState('');
  // Picked here a moment before the lesson has it back from the backend.
  const [picked, setPicked] = useState<Record<number, number>>({});
  const beats = lesson.beats;

  /* The lesson's words, near enough: a value of the learner's own adds steps,
     and the story is written again for them. */
  const version = `${lessonId}:${beats.length}`;
  const here = useRef(version);
  here.current = version;
  const load = (get: () => Promise<LessonStory>) => {
    const asked = version;
    get()
      .then((next) => { if (here.current === asked) { setTold(next); setError(null); } })
      .catch((e) => { if (here.current === asked) setError(errorText(e, 'The story couldn’t be opened.')); });
  };
  const tell = (what: { about?: string; again?: boolean } = {}) => load(() => api.tellLessonStory(lessonId, what));
  useEffect(() => {
    setTold(null);
    setPicked({});
    // Writes it only if there is none; a story that is there comes straight back.
    tell();
    // Once per lesson, and per length of it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);

  const waiting = told?.status === 'writing' || told?.status === 'waiting';
  useEffect(() => {
    if (!waiting) return;
    const lessonFirst = told?.status === 'waiting';
    const timer = window.setInterval(() => (lessonFirst ? tell() : load(() => api.lessonStory(lessonId))), POLL_MS);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waiting, told?.status, version]);

  const story = told?.story;
  if (!story) {
    if (error || told?.status === 'failed') {
      return (
        <StatusCard
          title="No story yet"
          body={error ?? told?.reason ?? 'The story couldn’t be written.'}
          action={told?.limit_reached ? undefined : { label: 'Try again', run: () => { setError(null); setTold(null); tell(); } }}
          extra={told?.limit_reached && <AllowMore onAllowed={() => tell()} />}
        />
      );
    }
    return (
      <StatusCard
        busy
        title={told?.status === 'waiting' ? 'Waiting for the lesson' : 'Telling this lesson as a story'}
        body={told?.status === 'waiting' ? 'Its story starts once its steps are written.'
          : 'One scene for each step, checked against what the lesson says. It opens here when it’s written.'}
      />
    );
  }

  const at = Math.min(step, beats.length - 1, story.scenes.length - 1);
  const beat = beats[at];
  const scene = story.scenes[at];
  const frame = beat.frames[beat.frames.length - 1];
  const predict = beat.beat.predict;
  const choice = picked[beat.index] ?? answers[beat.index];
  const verdict = !predict || choice === undefined ? null
    : choice === predict.answer ? 'Right. Read on to see it happen.' : `Not quite: ${predict.choices[predict.answer]?.text}. Read on to see why.`;
  const last = at >= beats.length - 1;
  const retelling = told?.status === 'writing';
  const height = frame ? figureHeight(frame) : 0;
  return (
    <section className={s.card} aria-label={`${lesson.title}, as a story`} data-canvas-part="lesson">
      <div className={s.head}>
        <span className={s.title}>{story.title}</span>
        <span className={s.count}>scene {at + 1} / {beats.length}</span>
        {voice && (
          <ReadStory
            key={version}
            voice={voice}
            at={at}
            scene={scene.text}
            question={predict ? `${predict.question} ${predict.choices.map((c, i) => `${i + 1}: ${c.text}.`).join(' ')}` : null}
            verdict={verdict}
            last={last}
            onNext={() => onStep(at + 1)}
          />
        )}
      </div>
      {height > 0 && <StudyFigure frame={frame} height={height} label={beat.beat.say} />}
      <div className={s.body}>
        <p className={s.scene} aria-live="polite">{scene.text}</p>
        {scene.plain && <p className={s.small}>Told in the lesson’s own words.</p>}
        {story.cast.length > 0 && (
          <dl className={s.cast} aria-label="What stands for what">
            <span className={s.castHead}>What stands for what</span>
            {story.cast.map((c) => [
              <dt key={`${c.in_story}-who`} className={s.who}>{c.in_story}</dt>,
              <dd key={`${c.in_story}-is`} className={s.is}>{c.in_lesson}</dd>,
            ])}
          </dl>
        )}
        {predict && (
          <div className={s.ask} role="group" aria-label="What happens next?">
            <div className={s.question}>{predict.question}</div>
            <StudyChoices
              key={beat.index}
              choices={predict.choices.map((c) => c.text)}
              picked={choice}
              answer={choice === undefined ? undefined : predict.answer}
              locked={choice !== undefined}
              onPick={(i) => { setPicked((p) => ({ ...p, [beat.index]: i })); onAnswer(beat.index, i); }}
            />
            {choice !== undefined && (
              <p className={s.small} role="status">
                {verdict}
              </p>
            )}
          </div>
        )}
        <div className={s.nav}>
          <button type="button" className={s.btn} disabled={at === 0} onClick={() => onStep(at - 1)}>Previous</button>
          <button type="button" className={mergeClasses(s.btn, !(predict && choice === undefined) && s.main)} disabled={last} onClick={() => onStep(at + 1)}>
            {predict && choice === undefined ? 'Skip the question' : 'Next scene'}
          </button>
        </div>
      </div>
      <form className={s.retell} onSubmit={(e) => { e.preventDefault(); if (!retelling) tell({ about: about.trim(), again: true }); }}>
        <label className={s.label} htmlFor="story-about">Tell it with something you like</label>
        <div className={s.retellRow}>
          <input id="story-about" className={s.about} value={about} maxLength={ABOUT_MAX} placeholder={story.about || 'football, cooking, a space station…'}
            onChange={(e) => setAbout(e.target.value)} disabled={retelling} />
          <button type="submit" className={s.btn} disabled={retelling}>{about.trim() ? 'Tell it again' : 'Tell another'}</button>
        </div>
        {retelling && <p className={s.small} role="status">Writing it. You can go on with this one until it’s ready.</p>}
        {!retelling && (error ?? told?.reason) && <p className={mergeClasses(s.small, s.bad)} role="alert">{error ?? told?.reason}</p>}
        {!retelling && told?.limit_reached && <AllowMore onAllowed={() => tell({ about: about.trim(), again: true })} />}
      </form>
    </section>
  );
}
