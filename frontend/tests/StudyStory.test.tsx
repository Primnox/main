/* The Story format: written when it is opened, read a scene at a time over the
 * step's own drawing, and the lesson's questions asked where the story stops. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider, sampleAvlLesson } from '@primnox/ui';
import { StudyStory } from '../src/app/views/study/StudyStory';
import type { LessonStory } from '../src/lib/crs';

const n = sampleAvlLesson.beats.length;
const asked = sampleAvlLesson.beats.findIndex((b) => b.beat.predict);
const predict = sampleAvlLesson.beats[asked].beat.predict!;
const ready = (over: object = {}): LessonStory => ({
  status: 'ready', reason: null, limit_reached: false, ...over,
  story: {
    title: 'The seesaw keeper', about: '', cast: [{ in_story: 'the seesaw', in_lesson: 'node 30' }],
    scenes: Array.from({ length: n }, (_, i) => ({ text: `Scene number ${i + 1}.`, plain: i === 1 })),
  },
});
const empty = (status: LessonStory['status'], reason: string | null = null, limit = false): LessonStory => ({ status, story: null, reason, limit_reached: limit });

let replies: LessonStory[] = [];
let calls: { method: string; body: unknown }[] = [];
beforeEach(() => {
  calls = [];
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (!String(url).endsWith('/story')) return new Response('{}');
    calls.push({ method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : null });
    return new Response(JSON.stringify(replies.length > 1 ? replies.shift() : replies[0]), { headers: { 'Content-Type': 'application/json' } });
  }));
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

const show = (step = 0, over: object = {}) => {
  const props = { lessonId: 'ls_1', lesson: sampleAvlLesson, step, answers: {}, onStep: vi.fn(), onAnswer: vi.fn(), ...over };
  const ui = (p: typeof props) => <PrimnoxFluentProvider><StudyStory {...p} /></PrimnoxFluentProvider>;
  const view = render(ui(props));
  return { props, again: (more: object) => view.rerender(ui({ ...props, ...more })) };
};

describe('a lesson as a story', () => {
  it('is written when it is opened, and shown when it is ready', async () => {
    replies = [empty('writing'), empty('writing'), ready()];
    show();
    expect(await screen.findByRole('status', { name: 'Telling this lesson as a story' })).toBeInTheDocument();
    expect(calls).toEqual([{ method: 'POST', body: {} }]);
    await act(() => vi.advanceTimersByTimeAsync(3200));
    expect(await screen.findByText('Scene number 1.')).toBeInTheDocument();
    expect(calls.slice(1).every((c) => c.method === 'GET')).toBe(true);
  });

  it('shows the scene, the drawing, and who stands for what', async () => {
    replies = [ready()];
    const { again, props } = show();
    const card = await screen.findByRole('region', { name: `${sampleAvlLesson.title}, as a story` });
    expect(within(card).getByText(`scene 1 / ${n}`)).toBeInTheDocument();
    expect(within(card).getByRole('img', { name: sampleAvlLesson.beats[0].beat.say })).toBeInTheDocument();
    expect(card).toHaveTextContent('the seesawnode 30');
    expect(screen.queryByText('Told in the lesson’s own words.')).toBeNull();
    fireEvent.click(within(card).getByRole('button', { name: asked === 0 ? 'Skip the question' : 'Next scene' }));
    expect(props.onStep).toHaveBeenCalledWith(1);
    again({ step: 1 });
    expect(screen.getByText('Told in the lesson’s own words.')).toBeInTheDocument();
    expect(calls).toHaveLength(1);
  });

  it('reads itself aloud, a scene after the other, and waits at a question', async () => {
    replies = [ready()];
    const spoken: string[] = [];
    const stopped = vi.fn();
    let done: (() => void) | null = null;
    const finish = async () => { await act(async () => { const d = done; done = null; d?.(); }); await act(() => vi.advanceTimersByTimeAsync(700)); };
    const voice = { on: true, onToggle: vi.fn(), say: (t: string, d: () => void) => { spoken.push(t); done = d; return () => { if (done === d) stopped(); }; } };
    const { props, again } = show(asked - 1, { voice });
    const button = await screen.findByRole('button', { name: 'Read aloud' });
    expect(spoken).toEqual([]);                      // on from another lesson, and quiet until pressed
    expect(button).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(button);
    expect(spoken).toEqual([`Scene number ${asked}.`]);
    await finish();
    expect(props.onStep).toHaveBeenLastCalledWith(asked);
    again({ step: asked });
    await finish();
    expect(spoken.at(-1)).toContain(`${predict.question} 1: `);
    await finish();
    await act(() => vi.advanceTimersByTimeAsync(20_000));
    expect(props.onStep).toHaveBeenCalledTimes(1);   // waiting for the answer
    fireEvent.click(within(screen.getByRole('group', { name: 'What happens next?' })).getAllByRole('button')[predict.answer]);
    expect(spoken.at(-1)).toBe('Right. Read on to see it happen.');
    await finish();
    expect(props.onStep).toHaveBeenLastCalledWith(asked + 1);
    again({ step: asked + 1 });
    expect(spoken.at(-1)).toBe(`Scene number ${asked + 2}.`);
    again({ step: asked + 1, voice: { ...voice, hold: true } });
    expect(stopped).toHaveBeenCalledTimes(1);        // the learner is asking something
    again({ step: n - 1 });
    await finish();
    expect(screen.getByRole('button', { name: 'Read aloud' })).toHaveAttribute('aria-pressed', 'false'); // the end
  });

  it('asks the lesson’s question where the story stops, once', async () => {
    replies = [ready()];
    const { props, again } = show(asked);
    const ask = await screen.findByRole('group', { name: 'What happens next?' });
    expect(ask).toHaveTextContent(predict.question);
    const wrong = predict.choices.findIndex((_, i) => i !== predict.answer);
    fireEvent.click(within(ask).getByRole('button', { name: new RegExp(predict.choices[wrong].text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')) }));
    expect(props.onAnswer).toHaveBeenCalledWith(sampleAvlLesson.beats[asked].index, wrong);
    expect(within(ask).getByRole('status')).toHaveTextContent(`Not quite: ${predict.choices[predict.answer].text}`);
    expect(screen.getByRole('button', { name: 'Next scene' })).toBeEnabled();
    again({ answers: { [sampleAvlLesson.beats[asked].index]: wrong } });
    expect(props.onAnswer).toHaveBeenCalledTimes(1);
  });

  it('can be told again about something the learner likes, with this one still to read', async () => {
    replies = [ready(), { ...ready(), status: 'writing' }, ready({ reason: 'The story couldn’t be written (it is offline). Try again.' })];
    show();
    fireEvent.change(await screen.findByRole('textbox', { name: 'Tell it with something you like' }), { target: { value: ' football ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Tell it again' }));
    expect(await screen.findByText(/You can go on with this one/)).toBeInTheDocument();
    expect(calls[1]).toEqual({ method: 'POST', body: { about: 'football', again: true } });
    expect(screen.getByText('Scene number 1.')).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(1600));
    expect(await screen.findByRole('alert')).toHaveTextContent('it is offline');
  });

  it('says why there is none, and tries again', async () => {
    replies = [empty('failed', 'No model is set up. Pick one in Settings.'), ready()];
    show();
    expect(await screen.findByText('No model is set up. Pick one in Settings.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Scene number 1.')).toBeInTheDocument();
  });

  it('waits for a lesson that is still being written, then asks again', async () => {
    replies = [empty('waiting'), empty('writing'), ready()];
    show();
    expect(await screen.findByRole('status', { name: 'Waiting for the lesson' })).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(1600));
    expect(calls[1].method).toBe('POST');
    await act(() => vi.advanceTimersByTimeAsync(1600));
    expect(await screen.findByText('Scene number 1.')).toBeInTheDocument();
  });
});
