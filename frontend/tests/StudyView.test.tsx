/* The Study screen whole, against a small backend in memory: what happens when
 * an answer lands late, a load fails, or a lesson is written again. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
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

  it('Try again writes a failed lesson again in the course it was in', async () => {
    lessons = [make('ls_a', 'Photosynthesis', { status: 'failed', lesson: null, beats: 0, course_id: 'crs_1', reason: 'No answer.' })];
    show();
    await openFromHome('Photosynthesis');
    fireEvent.click(await screen.findByRole('button', { name: 'Try again' }));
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
});
