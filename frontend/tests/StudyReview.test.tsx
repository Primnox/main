/* A round of Review: asking, answering, what a miss does, and how it ends. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider, sampleAvlLesson } from '@primnox/ui';
import { StudyReview, inDays } from '../src/app/views/study/StudyReview';

type Any = Record<string, any>;
const ok = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
const frame = sampleAvlLesson.beats[1].frames[0];

const ask = (over: Any = {}): Any => ({
  card_id: 'c1', kind: 'practice', seed: 7, new: true, about: 'AVL rotations', lesson_id: 'ls_a', lesson_title: 'AVL rotations', step: null,
  question: '30 is out of balance. Which move fixes it?', choices: ['Rotate right at 30', 'Rotate left at 30'], frame, ...over,
});
const recall = (over: Any = {}): Any => ask({
  card_id: 'r1', kind: 'recall', about: 'Photosynthesis', lesson_id: 'ls_p', step: 1, question: 'Why do leaves look green?', choices: null, frame: null, ...over,
});
const result = (over: Any = {}): Any => ({
  review_id: 'rv1', correct: true, answer: 0, answer_text: 'Rotate right at 30', why: '20 moves up.', after: frame,
  next: { days: 3, due_at: 1, for_exam: false }, again: null, ...over,
});

let session: Any = {};
let calls: { method: string; path: string; body: Any | null }[] = [];
let hook: (method: string, path: string, body: Any | null) => Response | Promise<Response> | undefined = () => undefined;

beforeEach(() => {
  calls = [];
  hook = () => undefined;
  session = { questions: [ask()], left: 0, writing: 0 };
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url);
    const path = u.pathname + u.search;
    const method = init?.method ?? 'GET';
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    calls.push({ method, path, body });
    return (await hook(method, path, body)) ?? (u.pathname === '/review/session' ? ok(session) : ok({}));
  }));
});
afterEach(() => { vi.unstubAllGlobals(); });

const show = (props: Any = {}) => {
  const onDone = vi.fn();
  const onOpenLesson = vi.fn();
  render(<PrimnoxFluentProvider><StudyReview scope={{}} onDone={onDone} onOpenLesson={onOpenLesson} {...props} /></PrimnoxFluentProvider>);
  return { onDone, onOpenLesson };
};
const press = (key: string, over: Any = {}) => fireEvent.keyDown(window, { key, ...over });
const sent = (path: string) => calls.filter((c) => c.path === path);

describe('a round of review', () => {
  it('a number answers, and the drawing, the reason and the next date follow', async () => {
    hook = (m) => (m === 'POST' ? ok(result()) : undefined);
    const { onDone } = show();
    await screen.findByRole('heading', { name: /30 is out of balance/ });
    expect(screen.getByRole('img', { name: /The drawing the question is about/ })).toBeInTheDocument();
    press('1');
    expect(await screen.findByText('Right')).toBeInTheDocument();
    expect(sent('/review/cards/c1/answer')[0].body).toEqual({ seed: 7, choice: 0 });
    expect(screen.getByText('20 moves up.')).toBeInTheDocument();
    expect(screen.getByText('You’ll be asked again in 3 days.')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'What happens: 20 moves up.' })).toBeInTheDocument();
    // Enter goes on: the focus is there already.
    expect(screen.getByRole('button', { name: 'Continue' })).toHaveFocus();
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByRole('heading', { name: 'Every one right' })).toHaveFocus();
    expect(screen.getByRole('listitem')).toHaveTextContent('AVL rotationsRight · back in 3 days');
    fireEvent.click(screen.getByRole('button', { name: 'Back to Study' }));
    expect(onDone).toHaveBeenCalled();
  });

  it('a miss comes back later in the round with a new example, and still counts as missed', async () => {
    session = { questions: [ask(), recall()], left: 0, writing: 0 };
    let answers = 0;
    hook = (m, p) => {
      if (p === '/review/cards/c1/answer') {
        answers += 1;
        return ok(answers === 1
          ? result({ correct: false, next: { days: 1, due_at: 1, for_exam: false }, again: ask({ seed: 8, question: '50 is out of balance. Which move fixes it?' }) })
          : result({ next: { days: 1, due_at: 1, for_exam: false } }));
      }
      if (p.endsWith('/reveal')) return ok({ answer_text: 'It reflects green light', why: 'Chlorophyll does.', after: null, matches: false });
      if (p.endsWith('/grade')) return ok(result());
      return undefined;
    };
    show();
    await screen.findByText('New example each time');
    press('2');
    expect(await screen.findByText('Not quite. The answer is “Rotate right at 30”')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'I guessed' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    // The other question first, then the missed one, made anew.
    fireEvent.click(await screen.findByRole('button', { name: 'Show the answer' }));
    fireEvent.click(await screen.findByRole('button', { name: /I knew it/ }));
    expect(await screen.findByRole('heading', { name: /50 is out of balance/ })).toBeInTheDocument();
    expect(screen.getByText('Again, with a new example')).toBeInTheDocument();
    press('1');
    await screen.findByText('Right');
    expect(sent('/review/cards/c1/answer')[1].body).toEqual({ seed: 8, choice: 0 });
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByRole('heading', { name: '1 of 2 right first time' })).toBeInTheDocument();
    const rows = screen.getAllByRole('listitem').map((r) => r.textContent);
    expect(rows).toEqual(['AVL rotationsMissed · back tomorrow', 'Why do leaves look green?Right · back in 3 days']);
  });

  it('one that keeps being missed is let go after three tries', async () => {
    let seed = 7;
    hook = (m, p) => (p.endsWith('/answer')
      ? ok(result({ correct: false, next: { days: 1, due_at: 1, for_exam: false }, again: ask({ seed: (seed += 1) }) })) : undefined);
    show();
    for (let i = 0; i < 3; i++) {
      await screen.findByRole('button', { name: 'I don’t know' });
      press('2');
      fireEvent.click(await screen.findByRole('button', { name: 'Continue' }));
    }
    expect(await screen.findByRole('heading', { name: '0 of 1 right first time' })).toBeInTheDocument();
    expect(sent('/review/cards/c1/answer')).toHaveLength(3);
  });

  it('"I don’t know" is an answer, and "I guessed" takes a lucky one back', async () => {
    hook = (m, p, b) => {
      if (p.endsWith('/guessed')) return ok(result({ correct: false, next: { days: 1, due_at: 1, for_exam: true } }));
      return p.endsWith('/answer') ? ok(result({ correct: b!.choice === 0 })) : undefined;
    };
    session.questions = [ask(), ask({ card_id: 'c2' })];
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'I don’t know' }));
    expect(await screen.findByText('The answer is “Rotate right at 30”')).toBeInTheDocument();
    expect(sent('/review/cards/c1/answer')[0].body.choice).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    await screen.findByRole('button', { name: 'I don’t know' });
    press('1');
    fireEvent.click(await screen.findByRole('button', { name: 'I guessed' }));
    expect(await screen.findByText('Counted as a guess')).toBeInTheDocument();
    expect(sent('/review/answers/rv1/guessed')).toHaveLength(1);
    expect(screen.getByText('You’ll be asked again tomorrow, in time for the exam.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByRole('heading', { name: '0 of 2 right first time' })).toBeInTheDocument();
  });

  it('from memory: the model says how close it was, and the learner decides', async () => {
    session.questions = [recall()];
    hook = (m, p) => {
      if (p.endsWith('/reveal')) return ok({ answer_text: 'It reflects green light', why: 'Chlorophyll reflects it.', after: null, matches: false });
      if (p.endsWith('/judge')) return ok({ verdict: 'partly', missing: 'You left out that it is reflected.' });
      return p.endsWith('/grade') ? ok(result({ correct: false })) : undefined;
    };
    show();
    const box = await screen.findByRole('textbox', { name: 'Your answer' });
    expect(box).toHaveFocus();
    expect(screen.queryByRole('img')).toBeNull();       // nothing drawn, so no empty box
    fireEvent.change(box, { target: { value: 'chlorophyll 1' } });
    fireEvent.keyDown(box, { key: '1' });               // typed, not a verdict
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(await screen.findByText('It reflects green light')).toBeInTheDocument();
    expect(await screen.findByText(/Your model says: partly right\. You left out/)).toBeInTheDocument();
    expect(sent('/review/cards/r1/grade')).toHaveLength(0);
    press('2');
    await waitFor(() => expect(sent('/review/cards/r1/grade')[0]?.body).toEqual({ knew: false }));
  });

  it('the same words need no model to compare them', async () => {
    session.questions = [recall()];
    hook = (m, p) => (p.endsWith('/reveal') ? ok({ answer_text: 'Water', why: 'It is split.', after: null, matches: true }) : undefined);
    show();
    fireEvent.change(await screen.findByRole('textbox', { name: 'Your answer' }), { target: { value: 'water' } });
    fireEvent.click(screen.getByRole('button', { name: 'Check' }));
    expect(await screen.findByText('That’s what you said.')).toBeInTheDocument();
    expect(calls.some((c) => c.path.endsWith('/judge'))).toBe(false);
  });

  it('a question put away can be brought back, or never comes up again', async () => {
    session.questions = [ask(), ask({ seed: 9 }), recall()];
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Never ask this again' }));
    expect(await screen.findByText('You won’t be asked this again.')).toBeInTheDocument();
    expect(calls.some((c) => c.method === 'DELETE' && c.path === '/review/cards/c1')).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Undo' }));
    await screen.findByRole('button', { name: 'I don’t know' });
    expect(sent('/review/cards/c1/restore')).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Never ask this again' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Continue' }));
    expect(await screen.findByRole('heading', { name: 'Why do leaves look green?' })).toBeInTheDocument();
  });

  it('an answer that could not be checked can be given again', async () => {
    let down = true;
    hook = (m, p) => (p.endsWith('/answer') ? (down ? ok({ detail: 'The service is starting. Try again in a moment.' }, 503) : ok(result())) : undefined);
    show();
    await screen.findByRole('button', { name: 'I don’t know' });
    press('1');
    expect(await screen.findByRole('alert')).toHaveTextContent('The service is starting.');
    down = false;
    press('1');
    expect(await screen.findByText('Right')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('a held key does not answer the next question as well', async () => {
    session.questions = [ask(), ask({ card_id: 'c2' })];
    hook = (m) => (m === 'POST' ? ok(result()) : undefined);
    show();
    await screen.findByRole('button', { name: 'I don’t know' });
    press('1');
    fireEvent.click(await screen.findByRole('button', { name: 'Continue' }));
    await screen.findByRole('button', { name: 'I don’t know' });
    press('1', { repeat: true });
    await act(async () => { await Promise.resolve(); });
    expect(sent('/review/cards/c2/answer')).toHaveLength(0);
  });

  it('"See the lesson" opens it at the step the question is from', async () => {
    session.questions = [recall()];
    const { onOpenLesson } = show();
    fireEvent.click(await screen.findByRole('button', { name: 'See the lesson' }));
    expect(onOpenLesson).toHaveBeenCalledWith('ls_p', 1);
  });

  it('waits for the model’s questions, and shows them when they are written', async () => {
    session = { questions: [], left: 0, writing: 1 };
    show({ scope: { lesson_id: 'ls_p', ahead: true }, title: 'Photosynthesis' });
    expect(await screen.findByRole('heading', { name: 'Writing your questions' })).toBeInTheDocument();
    expect(calls[0].path).toBe('/review/session?lesson_id=ls_p&ahead=true');
    session = { questions: [recall()], left: 0, writing: 0 };
    expect(await screen.findByRole('heading', { name: 'Why do leaves look green?' }, { timeout: 4000 })).toBeInTheDocument();
    expect(screen.getByText('Photosynthesis', { selector: 'div' })).toBeInTheDocument();
  });

  it('with nothing due it offers to practise anyway, and a long day comes in rounds', async () => {
    session = { questions: [], left: 0, writing: 0 };
    show();
    expect(await screen.findByRole('heading', { name: 'Nothing is due today' })).toBeInTheDocument();
    session = { questions: [ask()], left: 12, writing: 0 };
    hook = (m) => (m === 'POST' ? ok(result()) : undefined);
    fireEvent.click(screen.getByRole('button', { name: 'Practise anyway' }));
    await screen.findByRole('button', { name: 'I don’t know' });
    expect(calls.at(-1)!.path).toBe('/review/session?ahead=true');
    press('1');
    fireEvent.click(await screen.findByRole('button', { name: 'Continue' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Do 12 more' }));
    expect(await screen.findByRole('button', { name: 'I don’t know' })).toBeInTheDocument();
  });

  it('questions that could not be loaded say so and can be asked for again', async () => {
    hook = () => ok({ detail: 'The service is starting. Try again in a moment.' }, 503);
    show();
    const heading = await screen.findByRole('heading', { name: 'Your questions couldn’t be loaded' });
    expect(within(heading.closest('section')!).getByText(/The service is starting/)).toBeInTheDocument();
    hook = () => undefined;
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('button', { name: 'I don’t know' })).toBeInTheDocument();
  });

  it('says when in words', () => {
    expect([0, 1, 3, 13, 14, 45, 90, 400].map(inDays)).toEqual([
      'later today', 'tomorrow', 'in 3 days', 'in 13 days', 'in 2 weeks', 'in 6 weeks', 'in 3 months', 'in a year']);
  });
});
