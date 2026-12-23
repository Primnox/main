import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { StudyExam, StudyExamCard, clock } from '../src/app/views/study/StudyExam';

/* A practice exam: chosen on the course page, taken against the clock, marked
 * at the end (backend/primnox2/study/exam.py is what writes and marks it). */

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = Record<string, any>;
const ok = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const asked = [
  { kind: 'page', question: 'What do plants store energy as?', choices: ['Glucose', 'Starch', 'Oxygen'], frame: null },
  { kind: 'page', question: 'Where is glucose broken down?', choices: ['The nucleus', 'The mitochondria'], frame: null },
];
const told = [
  { answer: 0, why: 'Plants store the energy as glucose.', topic: 'photosynthesi', title: 'Photosynthesis', group: 'Plants', ask: 'Photosynthesis', lesson_id: 'ls_1', where: { asset_id: 'a1', name: 'bio.pdf', unit: 'page', page: 12 } },
  { answer: 1, why: 'Glucose is broken down in the mitochondria.', topic: 'respir', title: 'Respiration', group: 'Cells', ask: 'Respiration (Cells)', lesson_id: null, where: { asset_id: 'a1', name: 'bio.pdf', unit: 'page', page: 40 } },
];
const row = (over: Any = {}) => ({ id: 'ex_1', course_id: 'crs_1', status: 'ready', scope: 'all', planned: 5, total: 2, answered: 0, seconds: 0, minutes: 3,
  reason: null, right: null, created_at: 1, finished_at: null, ...over });

let exam: Any;
let overview: Any;
let calls: { method: string; path: string; body: Any | null }[];
let hook: ((method: string, path: string, body: Any | null) => Response | undefined) | null;

beforeEach(() => {
  exam = { ...row(), questions: asked, answers: {}, before: null };
  overview = { covered: 5, all: 9, lengths: [5, 10, 20, 30], minutes_each: 1.5, exams: [] };
  calls = [];
  hook = null;
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const path = input.replace(/^https?:\/\/[^/]+/, '');
    const method = init?.method ?? 'GET';
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    calls.push({ method, path, body });
    const special = hook?.(method, path, body);
    if (special) return special;
    if (path.endsWith('/exams')) return ok(method === 'POST' ? { ...exam, status: 'writing', total: 0 } : overview);
    if (path.endsWith('/answers')) {
      if (body!.choice === null) delete exam.answers[body!.question]; else exam.answers[body!.question] = body!.choice;
      return ok({ answered: Object.keys(exam.answers).length, total: 2 });
    }
    if (path.endsWith('/start')) return ok(exam = { ...exam, status: 'ready' });
    if (path.endsWith('/finish')) {
      const questions = asked.map((q, i) => ({ ...q, ...told[i] }));
      const right = questions.filter((q, i) => exam.answers[i] === q.answer).length;
      return ok(exam = { ...exam, status: 'finished', questions, right, seconds: body!.seconds, finished_at: 9 });
    }
    return ok(exam);
  }));
});
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

const does = () => ({ onDone: vi.fn(), onLearn: vi.fn(), onOpenPage: vi.fn(), onAnother: vi.fn() });
const show = (fns = does()) => {
  render(<PrimnoxFluentProvider><StudyExam examId="ex_1" courseName="BIO 101" {...fns} /></PrimnoxFluentProvider>);
  return fns;
};
const posted = (end: string) => calls.filter((c) => c.method === 'POST' && c.path.endsWith(end)).map((c) => c.body);

describe('a practice exam', () => {
  it('says what it is before the clock starts, and nothing about right or wrong while it runs', async () => {
    show();
    expect(await screen.findByText(/2 questions, about 3 minutes/)).toBeInTheDocument();
    expect(screen.queryByRole('timer')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    expect(screen.getByRole('timer')).toHaveTextContent('3:00 left');
    fireEvent.click(screen.getByRole('button', { name: /Starch/ }));
    await waitFor(() => expect(posted('/answers')).toEqual([{ question: 0, choice: 1, seconds: 0 }]));
    expect(screen.getByRole('button', { name: /Starch/ })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByText(/Right|Not quite/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Glucose/ }));
    expect(screen.getByRole('button', { name: /Starch/ })).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByRole('button', { name: 'Question 1, answered' })).toBeInTheDocument();
  });

  it('works from the keyboard', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Start' }));
    fireEvent.keyDown(window, { key: '1' });
    fireEvent.keyDown(window, { key: 'ArrowRight' });
    expect(screen.getByRole('heading', { name: 'Where is glucose broken down?' })).toHaveFocus();
    fireEvent.keyDown(window, { key: '2' });
    await waitFor(() => expect(posted('/answers').map((b) => [b!.question, b!.choice])).toEqual([[0, 0], [1, 1]]));
  });

  it('asks before it is handed in with a gap, then marks it with the page and the lesson for each miss', async () => {
    const fns = show();
    fireEvent.click(await screen.findByRole('button', { name: 'Start' }));
    fireEvent.click(screen.getByRole('button', { name: /Glucose/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    fireEvent.click(screen.getByRole('button', { name: 'Finish' }));
    expect(screen.getByText(/Question 2 has no answer/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Go to the empty one' }));
    expect(screen.getByRole('heading', { name: 'Where is glucose broken down?' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Finish' }));
    fireEvent.click(screen.getByRole('button', { name: 'Hand it in' }));
    expect(await screen.findByRole('heading', { name: '1 of 2' })).toBeInTheDocument();
    expect(within(screen.getByRole('list', { name: 'By chapter' })).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['Plants1 of 1', 'Cells0 of 1']);
    // Only what was missed, until all of it is asked for.
    expect(screen.queryByText('What do plants store energy as?')).toBeNull();
    expect(screen.getByText('You left this empty. The answer is “The mitochondria”.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Page 40 of bio.pdf' }));
    expect(fns.onOpenPage).toHaveBeenCalledWith('a1', 'bio.pdf');
    fireEvent.click(screen.getByRole('button', { name: 'Learn Respiration' }));
    expect(fns.onLearn).toHaveBeenCalledWith({ ask: 'Respiration (Cells)', lesson_id: null });
    fireEvent.click(screen.getByRole('button', { name: 'Show all 2' }));
    expect(screen.getByText('What do plants store energy as?')).toBeInTheDocument();
  });

  it('goes on where it was left, and says how last time went', async () => {
    exam = { ...exam, answers: { 0: 0 }, answered: 1, seconds: 100, before: null };
    show();
    expect(await screen.findByRole('heading', { name: 'Where is glucose broken down?' })).toBeInTheDocument();
    expect(screen.getByRole('timer')).toHaveTextContent('1:20 left');
    fireEvent.click(screen.getByRole('button', { name: /mitochondria/ }));
    exam.before = row({ status: 'finished', total: 4, right: 1 });
    fireEvent.click(screen.getByRole('button', { name: 'Finish' }));
    fireEvent.click(screen.getByRole('button', { name: 'Hand it in' }));
    expect(await screen.findByText(/Every one right\..*Last time you got 1 of 4, so you’re getting better\./)).toBeInTheDocument();
  });

  it('an answer that could not be saved is taken back, with a sentence', async () => {
    hook = (_m, p) => (p.endsWith('/answers') ? ok({ detail: 'This exam is finished, so its answers stay as they are.' }, 400) : undefined);
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Start' }));
    fireEvent.click(screen.getByRole('button', { name: /Glucose/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('This exam is finished');
    expect(screen.getByRole('button', { name: /Glucose/ })).toHaveAttribute('aria-pressed', 'false');
  });

  it('counts past the time without stopping anyone', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    exam = { ...exam, answers: { 0: 0 }, answered: 1, seconds: 179 };
    show();
    expect(await screen.findByRole('timer', { name: 'Time left' })).toHaveTextContent('0:01 left');
    act(() => { vi.advanceTimersByTime(5000); });
    expect(screen.getByRole('timer', { name: 'Time over' })).toHaveTextContent('0:04 over');
  });

  it('can be started before it is whole, and says so when it could not be written', async () => {
    exam = { ...exam, status: 'writing' };
    show();
    expect(await screen.findByText('2 of 5 questions ready')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Start with these 2' }));
    expect(await screen.findByRole('timer')).toBeInTheDocument();
  });

  it('a failed one says why and can be tried again', async () => {
    exam = { ...exam, status: 'failed', reason: 'Ollama isn’t running.', questions: [] };
    const fns = show();
    expect(await screen.findByText('Ollama isn’t running.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(fns.onAnother).toHaveBeenCalled();
  });

  it('tells the time', () => {
    expect([clock(5), clock(65), clock(3725)]).toEqual(['0:05', '1:05', '1:02:05']);
  });
});

describe('the course page’s practice exam', () => {
  const card = (onOpen = vi.fn()) => { render(<PrimnoxFluentProvider><StudyExamCard courseId="crs_1" onOpen={onOpen} /></PrimnoxFluentProvider>); return onOpen; };

  it('is on what was covered unless asked otherwise', async () => {
    const onOpen = card();
    expect(await screen.findByRole('button', { name: 'What I’ve covered' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: '20' }));
    fireEvent.click(screen.getByRole('button', { name: 'The whole course' }));
    fireEvent.click(screen.getByRole('button', { name: 'Write my exam' }));
    await waitFor(() => expect(onOpen).toHaveBeenCalledWith('ex_1'));
    expect(posted('/exams')).toEqual([{ questions: 20, scope: 'all' }]);
  });

  it('is on the whole course when nothing was covered, without asking', async () => {
    overview = { ...overview, covered: 0 };
    card();
    fireEvent.click(await screen.findByRole('button', { name: 'Write my exam' }));
    expect(screen.queryByRole('button', { name: 'What I’ve covered' })).toBeNull();
    await waitFor(() => expect(posted('/exams')).toEqual([{ questions: 10, scope: 'all' }]));
  });

  it('offers the one there is, and lists the marks so far', async () => {
    overview = { ...overview, exams: [row({ answered: 1 }), row({ id: 'ex_0', status: 'finished', right: 7, total: 10, finished_at: 5 })] };
    const onOpen = card();
    expect(await screen.findByText('You’ve answered 1 of 2.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Write my exam' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Carry on' }));
    fireEvent.click(screen.getByRole('button', { name: /See the exam of .*7 of 10/ }));
    expect(onOpen.mock.calls).toEqual([['ex_1'], ['ex_0']]);
  });

  it('isn’t there for a course with nothing in it', async () => {
    overview = { ...overview, all: 0, covered: 0 };
    card();
    await waitFor(() => expect(calls.length).toBe(1));
    expect(screen.queryByRole('region', { name: 'Practice exam' })).toBeNull();
  });
});
