/* The Study screen whole, against a small backend in memory: what happens when
 * an answer lands late, a load fails, or a lesson is written again. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { useState, type ReactNode } from 'react';
import { PrimnoxFluentProvider, sampleAvlLesson } from '@primnox/ui';
import { StudyView } from '../src/app/views/StudyView';
import { NOTICE } from '../src/lib/notice';

type Any = Record<string, any>;
const ok = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const make = (id: string, title: string, over: Any = {}): Any => ({
  id, title, topic: title, depth: 'beginner', style: 'clean', status: 'ready', current_step: 0,
  beats: sampleAvlLesson.beats.length, reason: null, limit_reached: false, engine: 'avl', minutes_left: 3, predictions: 1,
  answered: 0, right: 0, missed_steps: [], waiting_at_prediction: false, course_id: null, created_at: 1, updated_at: 1,
  lesson: { ...sampleAvlLesson, title }, attempts: [], branches: [], objects: [], try_value: 'Insert', ...over,
});

let lessons: Any[] = [];
let calls: { method: string; path: string; body: Any | null }[] = [];
/* Answers a request itself, or passes (undefined). */
let hook: (method: string, path: string, body: Any | null) => Response | Promise<Response> | undefined = () => undefined;

beforeEach(() => {
  window.localStorage.clear();
  calls = [];
  hook = () => undefined;
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    const method = init?.method ?? 'GET';
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    calls.push({ method, path, body });
    const own = await hook(method, path, body);
    if (own) return own;
    if (path === '/lessons' && method === 'GET') return ok({ lessons, built_in: [], recent_answers: [] });
    if (path === '/lessons') {
      const made = make(`ls_new${lessons.length}`, body!.topic, { course_id: body!.course_id });
      lessons = [made, ...lessons];
      return ok(made);
    }
    if (path === '/courses') return ok({ courses: [], subjects: [] });
    if (path === '/models') return ok({ profiles: [], active: null });
    const [, , id, rest] = path.split('/');
    const lesson = lessons.find((l) => l.id === id);
    if (!path.startsWith('/lessons/')) return ok({});
    if (!lesson) return ok({ detail: 'That lesson doesn\'t exist any more.' }, 404);
    if (rest === 'state') return ok({ items: [], removed: [], step: lesson.current_step });
    if (rest === 'step') { lesson.current_step = body!.step; return ok(lesson); }
    if (method === 'DELETE') { lessons = lessons.filter((l) => l.id !== id); return ok({ deleted: true }); }
    return ok(lesson);
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

const show = (props: Any = {}) => render(<PrimnoxFluentProvider><StudyView {...props} /></PrimnoxFluentProvider>);
/* With the app's title bar, which is where the way back to Study is. */
function WithBar() {
  const [bar, setBar] = useState<ReactNode>(null);
  return <PrimnoxFluentProvider>{bar}<StudyView onTitle={setBar} /></PrimnoxFluentProvider>;
}
const openFromHome = async (title: string) => {
  const list = await screen.findByRole('region', { name: 'Your lessons' });
  fireEvent.click(within(list).getByRole('button', { name: new RegExp(title) }));
};
const stage = (title: string) => screen.findByRole('region', { name: `${title}, as text` });

describe('the Study screen', () => {
  it('a list that could not be read says so and tries again, rather than showing no lessons', async () => {
    lessons = [make('ls_a', 'First')];
    let down = true;
    hook = (m, p) => (down && m === 'GET' && p === '/lessons' ? ok({ detail: 'The service is starting.' }, 503) : undefined);
    show();
    expect(await screen.findByText('Your lessons couldn’t be loaded')).toBeInTheDocument();
    down = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('region', { name: 'Your lessons' })).toHaveTextContent('First');
  });

  it('a lesson still being written does not take the place of the one opened since', async () => {
    lessons = [make('ls_a', 'Being written', { status: 'generating' }), make('ls_b', 'Other')];
    show();
    await openFromHome('Being written');
    fireEvent.click(await screen.findByRole('radio', { name: 'Text' }));
    await stage('Being written');
    // The next poll is held; the other lesson is opened; then the poll answers.
    let answer: (r: Response) => void = () => undefined;
    hook = (m, p) => (m === 'GET' && p === '/lessons/ls_a' ? new Promise((r) => { answer = r; }) : undefined);
    calls = [];
    await waitFor(() => expect(calls.some((c) => c.path === '/lessons/ls_a')).toBe(true), { timeout: 3000 });
    fireEvent.click(within(screen.getByRole('region', { name: 'Lesson path' })).getByRole('button', { name: /Other/ }));
    fireEvent.click(await screen.findByRole('radio', { name: 'Text' }));
    await stage('Other');
    await act(async () => { answer(ok(make('ls_a', 'Being written', { status: 'ready', updated_at: 9 }))); });
    await stage('Other');
  });

  it('a lesson is read aloud with a voice of this computer, and stops when it is left', async () => {
    const spoken: string[] = [];
    const cancel = vi.fn();
    vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(public text: string) {} });
    (window as any).speechSynthesis = {
      getVoices: () => [{ name: 'Zira', lang: 'en-US', localService: true }], speak: (u: any) => spoken.push(u.text), cancel,
      addEventListener: () => {}, removeEventListener: () => {},
    };
    try {
      lessons = [make('ls_a', 'Spoken')];
      const { unmount } = show();
      await openFromHome('Spoken');
      fireEvent.click(await screen.findByRole('button', { name: 'Read aloud' }));
      expect(spoken).toEqual(['Insert 30. It becomes the root.']);
      expect(screen.getByRole('button', { name: 'Read aloud' })).toHaveAttribute('aria-pressed', 'true');
      cancel.mockReset();
      unmount();
      expect(cancel).toHaveBeenCalled();
    } finally {
      delete (window as any).speechSynthesis;
    }
  });

  it('with the voice on, an answer is read out while the lesson waits, and the lesson goes on after', async () => {
    const said: { text: string; onend?: () => void }[] = [];
    vi.stubGlobal('SpeechSynthesisUtterance', class { constructor(public text: string) {} });
    (window as any).speechSynthesis = {
      getVoices: () => [{ name: 'Zira', lang: 'en-US', localService: true }], speak: (u: any) => said.push(u), cancel: () => {},
      addEventListener: () => {}, removeEventListener: () => {},
    };
    try {
      lessons = [make('ls_a', 'Spoken')];
      let reply: (r: Response) => void = () => undefined;
      hook = (m, p) => (p.endsWith('/ask') ? new Promise((r) => { reply = r; }) : undefined);
      show();
      await openFromHome('Spoken');
      fireEvent.click(await screen.findByRole('button', { name: 'Read aloud' }));
      fireEvent.change(screen.getByRole('textbox', { name: 'Ask about what’s selected' }), { target: { value: 'Why the root?' } });
      fireEvent.click(screen.getByRole('button', { name: 'Send' }));
      await waitFor(() => expect(calls.some((c) => c.path.endsWith('/ask'))).toBe(true));
      act(() => said[0].onend?.());                       // stopped: it counts for nothing
      expect(said).toHaveLength(1);
      await act(async () => { reply(ok({ id: 'br_1', step: 0, question: 'Why the root?', answer: 'Nothing was there yet.', refers_to: [], selected: [], checked: true, on_topic: true, created_at: 2 })); });
      await waitFor(() => expect(said.map((u) => u.text)).toEqual(['Insert 30. It becomes the root.', 'Nothing was there yet.']));
      const button = screen.getByRole('button', { name: 'Read the answer to “Why the root?” aloud' });
      expect(button).toHaveAttribute('aria-pressed', 'true');
      act(() => said[1].onend?.());
      expect(button).toHaveAttribute('aria-pressed', 'false');
      expect(said.map((u) => u.text).slice(2)).toEqual(['Insert 30. It becomes the root.']);   // cut off before, so said again
      fireEvent.click(button);
      expect(said.at(-1)?.text).toBe('Nothing was there yet.');
    } finally {
      delete (window as any).speechSynthesis;
    }
  });

  it('Try again writes a failed lesson in its own place', async () => {
    lessons = [make('ls_a', 'Photosynthesis', { status: 'failed', lesson: null, beats: 0, course_id: 'crs_1', reason: 'No answer.', unwritten: { steps: 0, missing: 0, auto: false } })];
    hook = (m, p) => (p.endsWith('/continue') ? (lessons[0] = { ...lessons[0], status: 'generating', reason: null, unwritten: null }, ok(lessons[0])) : undefined);
    show();
    await openFromHome('Photosynthesis');
    fireEvent.click(await screen.findByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Planning this lesson')).toBeInTheDocument();
    expect(calls.filter((c) => c.path === '/lessons/ls_a/continue').map((c) => c.body)).toEqual([{ auto: false }]);
    expect(calls.some((c) => c.method === 'DELETE' || (c.method === 'POST' && c.path === '/lessons'))).toBe(false);
  });

  it('a lesson the app was closed on goes on when it is opened, once, and says how far it is', async () => {
    const cut = { status: 'partial', reason: 'Primnox closed while this lesson was being written.', unwritten: { steps: 3, missing: 3, auto: true } };
    lessons = [make('ls_a', 'Cut short', cut)];
    hook = (m, p) => (p.endsWith('/continue')
      ? (lessons[0] = { ...lessons[0], status: 'generating', reason: null, unwritten: { steps: 3, missing: 3, auto: false }, updated_at: 5 }, ok(lessons[0])) : undefined);
    show();
    await screen.findByRole('region', { name: 'Your lessons' });
    expect(calls.some((c) => c.path.endsWith('/continue'))).toBe(false); // not for being on the list
    await openFromHome('Cut short');
    expect(await screen.findByRole('status', { name: 'Writing the rest of this lesson' })).toHaveTextContent('3 steps to go');
    expect(calls.filter((c) => c.path.endsWith('/continue')).map((c) => c.body)).toEqual([{ auto: true }]);
  });

  it('one that stopped a moment ago waits for the button, and a step taken meanwhile stays', async () => {
    lessons = [make('ls_a', 'Stopped', { reason: '2 of 9 steps use simpler wording from Primnox. The model is gone.', unwritten: { steps: 2, missing: 0, auto: false } })];
    hook = (m, p) => (p.endsWith('/continue')
      ? (lessons[0] = { ...lessons[0], status: 'generating', reason: null, unwritten: { steps: 2, missing: 0, auto: false }, updated_at: 5 }, ok({ ...lessons[0], current_step: 0 })) : undefined);
    show();
    await openFromHome('Stopped');
    fireEvent.click(await screen.findByRole('button', { name: 'Next step' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Try those steps again' }));
    expect(await screen.findByRole('status', { name: 'Finishing this lesson' })).toHaveTextContent('2 steps to go');
    expect(calls.filter((c) => c.path.endsWith('/continue')).map((c) => c.body)).toEqual([{ auto: false }]);
  });

  it('with the day’s money allowed, the same lesson goes on rather than a new one', async () => {
    lessons = [make('ls_a', 'Out of money', { reason: 'Today\'s limit of $1.00 for paid models is used up.', limit_reached: true, unwritten: { steps: 2, missing: 0, auto: false } })];
    show();
    await openFromHome('Out of money');
    fireEvent.click(await screen.findByRole('button', { name: /^Allow/ }));
    await waitFor(() => expect(calls.some((c) => c.path === '/lessons/ls_a/continue')).toBe(true));
    expect(calls.some((c) => c.method === 'POST' && c.path === '/lessons')).toBe(false);
  });

  it('a built-in lesson that stood in for the model’s can be asked for again', async () => {
    lessons = [make('ls_a', 'Binary search', { status: 'fallback', reason: 'The model couldn’t write this lesson, so this is the built-in one.', course_id: 'crs_1' })];
    show();
    await openFromHome('Binary search');
    fireEvent.click(await screen.findByRole('button', { name: 'Ask the model again' }));
    await waitFor(() => expect(calls.find((c) => c.method === 'POST' && c.path === '/lessons')?.body?.course_id).toBe('crs_1'));
  });

  it('a note deleted before it was saved is gone, with no complaint and no save after', async () => {
    lessons = [make('ls_a', 'First')];
    hook = (m, p) => (m === 'DELETE' && p.includes('/objects/') ? ok({ detail: 'That note doesn\'t exist any more.' }, 404) : undefined);
    const notices: string[] = [];
    const hear = (e: Event) => notices.push((e as CustomEvent<string>).detail);
    window.addEventListener(NOTICE, hear);
    show();
    await openFromHome('First');
    fireEvent.click(await screen.findByRole('button', { name: 'Add note' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Note text' }), { target: { value: 'half a thought' } });
    fireEvent.click(screen.getByRole('button', { name: 'Delete note' }));
    await act(async () => { await new Promise((r) => setTimeout(r, 1500)); });
    window.removeEventListener(NOTICE, hear);
    expect(screen.queryByRole('textbox', { name: 'Note text' })).toBeNull();
    expect(calls.some((c) => c.path.endsWith('/objects'))).toBe(false);
    expect(notices).toEqual([]);
  });

  it('"Keeping in mind" is read again once a step is saved', async () => {
    lessons = [make('ls_a', 'First')];
    show();
    await openFromHome('First');
    fireEvent.click(await screen.findByRole('button', { name: 'Next step' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Next step' }));
    await waitFor(() => {
      const saved = calls.map((c) => c.path).lastIndexOf('/lessons/ls_a/step');
      expect(saved).toBeGreaterThan(-1);
      expect(calls.map((c) => c.path).lastIndexOf('/lessons/ls_a/state')).toBeGreaterThan(saved);
    }, { timeout: 3000 });
  });

  it('a lesson resumed after reading on opens where it was left, not at a step picked earlier', async () => {
    lessons = [make('ls_a', 'First', { beats: 9 })];
    render(<WithBar />);
    await openFromHome('First');
    fireEvent.click(await screen.findByRole('radio', { name: 'Text' }));
    const text = await stage('First');
    // Picked from the text, then read on by one in the lesson.
    fireEvent.click(within(text).getAllByRole('button')[1]);
    fireEvent.click(await screen.findByRole('radio', { name: 'Visual' }));
    const at = async () => (await screen.findByText(/^step \d+ \/ 9$/)).textContent;
    const before = await at();
    fireEvent.click(screen.getByRole('button', { name: 'Next step' }));
    fireEvent.click(screen.getByRole('button', { name: 'Next step' }));
    const left = await at();
    expect(left).not.toBe(before);
    fireEvent.click(screen.getByRole('button', { name: 'Study' }));
    await openFromHome('First');
    await waitFor(async () => expect(await at()).toBe(left));
  });

  it('a prediction answered in this visit is still answered when the lesson is opened again', async () => {
    lessons = [make('ls_a', 'First', { current_step: 2 })];
    hook = (m, p, b) => {
      if (m !== 'POST' || !p.endsWith('/predictions')) return undefined;
      lessons[0].attempts = [{ step: b!.step, choice: b!.choice, correct: true, created_at: 5 }];
      return ok({ correct: true, answer: 0, attempts: lessons[0].attempts });
    };
    render(<WithBar />);
    await openFromHome('First');
    fireEvent.click(await screen.findByRole('button', { name: 'Next step' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Rotate right at 30' }));
    await screen.findByText(/Right\. Watch it happen next\./);
    fireEvent.click(screen.getByRole('button', { name: 'Study' }));
    await openFromHome('First');
    fireEvent.click(await screen.findByRole('button', { name: 'Next step' }));
    expect(await screen.findByRole('button', { name: 'Rotate right at 30' })).toBeDisabled();
  });

  it('"Quiz me on it now" saves the last step first, asks about that lesson, and goes back to it', async () => {
    lessons = [make('ls_quiz', 'First', { lesson: { ...sampleAvlLesson, title: 'First', beats: sampleAvlLesson.beats.slice(0, 2) }, beats: 2 })];
    hook = (m, p) => (p === '/review/session' ? ok({ questions: [], left: 0, writing: 0 }) : undefined);
    show();
    await openFromHome('First');
    fireEvent.click(await screen.findByRole('button', { name: 'Next step' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Quiz me on it now' }));
    expect(await screen.findByRole('heading', { name: 'Nothing to ask yet' })).toBeInTheDocument();
    const paths = calls.map((c) => c.path);
    expect(calls.find((c) => c.path === '/lessons/ls_quiz/step')?.body).toEqual({ step: 1 });
    expect(paths.indexOf('/lessons/ls_quiz/step')).toBeLessThan(paths.indexOf('/review/session'));
    fireEvent.click(screen.getByRole('button', { name: 'Back to Study' }));
    expect(await screen.findByRole('button', { name: 'Quiz me on it now' })).toBeInTheDocument();
  });

  it('what is due shows on the home, opens as a round, and is counted again after it', async () => {
    lessons = [make('ls_a', 'First')];
    let waiting = 2;
    hook = (m, p) => {
      if (p === '/review/session') return ok({ questions: [], left: 0, writing: 0 });
      if (p !== '/review') return undefined;
      return ok({ due: waiting, new: 0, total: 2, about: ['First'], session: 20, next_day: null, next_days: 1, answered_today: 2, right_today: 2, writing: 0, courses: [], lessons: [] });
    };
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Start review' }));
    await screen.findByRole('heading', { name: 'Nothing is due today' });
    waiting = 0;
    fireEvent.click(screen.getByRole('button', { name: 'Back to Study' }));
    expect(await screen.findByText('Nothing left to review today')).toBeInTheDocument();
  });

  it('opened from Home’s tile, it starts in the round, once', async () => {
    lessons = [make('ls_a', 'First')];
    hook = (m, p) => (p === '/review/session' ? ok({ questions: [], left: 0, writing: 0 }) : undefined);
    const used = vi.fn();
    const { rerender } = show({ startReview: true, onStartReviewUsed: used });
    await screen.findByRole('heading', { name: 'Nothing is due today' });
    expect(used).toHaveBeenCalledTimes(1);
    rerender(<PrimnoxFluentProvider><StudyView startReview={false} onStartReviewUsed={used} /></PrimnoxFluentProvider>);
    fireEvent.click(screen.getByRole('button', { name: 'Back to Study' }));
    expect(await screen.findByRole('region', { name: 'Your lessons' })).toBeInTheDocument();
  });

  it('a lesson its engine can run is tried in Simulate, one on a science topic gets its model, and any other says so', async () => {
    lessons = [
      make('ls_sim1', 'Growing trees', { simulate: 'avl' }),
      make('ls_sim2', 'Projectile motion', { engine: null }),
      make('ls_sim3', 'The French Revolution', { engine: null }),
    ];
    hook = (m, p) => (p.endsWith('/simulate') ? ok({
      engine: 'avl', inputs: { ops: [['insert', 30]], balanced: true }, counts: [], table: [], note: '', goals: [],
      frames: [{ frame: sampleAvlLesson.beats[2].frames[0], event: 'Insert 30.' }],
    }) : undefined);
    show();
    await openFromHome('Growing trees');
    fireEvent.click(await screen.findByRole('radio', { name: 'Simulate' }));
    expect(await screen.findByText('Grow the tree yourself')).toBeInTheDocument();
    const path = () => within(screen.getByRole('region', { name: 'Lesson path' }));
    fireEvent.click(path().getByRole('button', { name: /Projectile motion/ }));
    await waitFor(() => expect(screen.getByRole('radio', { name: 'Visual' })).toHaveAttribute('aria-checked', 'true'));
    fireEvent.click(screen.getByRole('radio', { name: 'Simulate' }));
    expect(await screen.findByRole('region', { name: 'Throw something, a simulation' })).toBeInTheDocument();
    expect(calls.filter((c) => c.path.endsWith('/simulate'))).toHaveLength(1);   // the model asks nobody
    fireEvent.click(path().getByRole('button', { name: /French Revolution/ }));
    await waitFor(() => expect(screen.getByRole('radio', { name: 'Simulate' })).toBeDisabled());
    expect(screen.getByRole('radio', { name: 'Visual' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.queryByRole('region', { name: /a simulation/ })).toBeNull();
  });

  it('an older lesson that asks nothing gets questions when it is opened, while it can be read', async () => {
    const plain = make('ls_old', 'Photosynthesis');
    const lesson = plain.lesson as NonNullable<LessonDetail['lesson']>;
    const none = { ...lesson, engine: null, beats: lesson.beats.map((b) => ({ ...b, beat: { ...b.beat, predict: null } })) };
    const ask = { question: 'What gas leaves the leaf?', answer: 1, choices: ['Nitrogen', 'Oxygen', 'Hydrogen'].map((text) => ({ text, expect: null })) };
    lessons = [{ ...plain, lesson: none, questions: 'wanted' }];
    let polls = 0;
    hook = (_m, p) => {
      if (p.endsWith('/continue')) return ok(lessons[0] = { ...lessons[0], questions: 'writing' });
      if (p === '/lessons/ls_old' && lessons[0].questions === 'writing' && ++polls > 1) {
        lessons[0] = { ...lessons[0], questions: null, updated_at: 9, lesson: { ...none, beats: none.beats.map((b, i) => (i === 0 ? { ...b, beat: { ...b.beat, predict: ask } } : b)) } };
      }
      return undefined;
    };
    show();
    await openFromHome('Photosynthesis');
    expect(await screen.findByRole('button', { name: /^Next step/ })).toBeTruthy(); // there to read meanwhile
    expect(await screen.findByText('What gas leaves the leaf?', {}, { timeout: 8000 })).toBeTruthy();
    expect(calls.filter((c) => c.path.endsWith('/continue')).map((c) => c.body)).toEqual([{ auto: true }]);
    fireEvent.click(screen.getByRole('button', { name: /Oxygen/ }));
    await waitFor(() => expect(calls.find((c) => c.path === '/lessons/ls_old/predict')?.body).toMatchObject({ step: 0, choice: 1 }));
  }, 15000);

  it('a finished lesson goes on to what its course has next, and a topic of the map is written for that course', async () => {
    const last = sampleAvlLesson.beats.length - 1;
    lessons = [make('ls_a', 'AVL trees', { course_id: 'crs_1', current_step: last, attempts: [{ step: 3, choice: 0, correct: true }] })];
    const topic = (title: string, over: Any = {}) => ({
      key: title.toLowerCase(), title, group: 'Trees', ask: `${title} (Trees)`, extra: false, state: 'new', lesson_id: null, missed: 0,
      places: [{ asset_id: 'a', name: 'book.pdf', unit: 'page', first: 4, last: 9 }], ...over,
    });
    // The map still says to carry on with this one: its last step isn't saved yet.
    const map = { topics: [topic('AVL trees', { state: 'started', lesson_id: 'ls_a' }), topic('Heaps')], next: 'avl trees', total: 2, done: 0,
      other_lessons: [], reading: 0, asks_model: false, pace: null };
    const course = { id: 'crs_1', name: 'Structures', code: 'CS 201', subject: 'maths', subject_label: 'Maths', exam_at: null, documents: 1, map: null, created_at: 1, updated_at: 1 };
    hook = (_m, p) => (p === '/courses/crs_1/map' ? ok(map) : p === '/review' ? ok({ due: 0, total: 0, courses: [] }) : p === '/courses' ? ok({ courses: [course], subjects: [] })
      : p === '/courses/crs_1/sources' ? ok({ sources: [{ asset_id: 'a', name: 'book.pdf', kind: 'pdf', unit: 'page', state: 'ready', pages: 90, added_at: 1 }] }) : undefined);
    show();
    await openFromHome('AVL trees');
    // The last step's own drawing has to be seen through first.
    const on = await screen.findByRole('button', { name: /^Next step/ });
    for (let i = 0; i < 9 && !(on as HTMLButtonElement).disabled; i++) fireEvent.click(on);
    fireEvent.click(await screen.findByRole('button', { name: 'Heaps' }));
    await waitFor(() => expect(calls.find((c) => c.method === 'POST' && c.path === '/lessons')?.body)
      .toMatchObject({ topic: 'Heaps (Trees)', course_id: 'crs_1', depth: 'beginner' }));
  });

  it('a lesson written ahead opens from the map without being written again, and joins the list', async () => {
    const course = { id: 'crs_1', name: 'Structures', code: 'CS 201', subject: 'maths', subject_label: 'Maths', exam_at: null, documents: 1, created_at: 1, updated_at: 1 };
    const next = { key: 'heaps', title: 'Heaps', group: 'Trees', ask: 'Heaps (Trees)', extra: false, state: 'new', lesson_id: 'ls_ahead', ahead: 'ready', missed: 0,
      places: [{ asset_id: 'a', name: 'book.pdf', unit: 'page', first: 4, last: 9 }] };
    lessons = [make('ls_1', 'Trees')];
    const written = make('ls_ahead', 'Heaps', { course_id: 'crs_1' });
    hook = (m, p) => {
      if (p === '/courses' && m === 'GET') return ok({ courses: [{ ...course, map: { total: 1, done: 0, pace: null, next } }], subjects: [] });
      if (p === '/courses/crs_1/map') return ok({ topics: [next], next: 'heaps', total: 1, done: 0, other_lessons: [], reading: 0, asks_model: false, pace: null });
      if (p === '/courses/crs_1/sources') return ok({ sources: [{ asset_id: 'a', name: 'book.pdf', kind: 'pdf', unit: 'page', state: 'ready', pages: 90, added_at: 1 }] });
      if (p === '/review') return ok({ due: 0, total: 0, courses: [] });
      if (p === '/courses/crs_1/exams') return ok({ exams: [], covered: 0, topics: 1 });
      if (p === '/lessons/ls_ahead' && !lessons.includes(written)) lessons = [written, ...lessons];    // opening it makes it theirs
      return undefined;
    };
    show();
    fireEvent.click(within(await screen.findByRole('region', { name: 'Your courses' })).getByRole('button', { name: /Structures/ }));
    expect(await screen.findAllByText(/Ready to read/)).toHaveLength(2);   // up next, and in its chapter
    calls = [];
    fireEvent.click(screen.getByRole('button', { name: 'Start this lesson' }));
    expect(await screen.findByText('Insert 30.')).toBeInTheDocument();
    await waitFor(() => expect(calls.some((c) => c.method === 'GET' && c.path === '/lessons')).toBe(true));
    expect(calls.some((c) => c.method === 'POST' && c.path === '/lessons')).toBe(false);
  });
});
