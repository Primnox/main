/* The lesson stage, played against a real lesson from the backend pipeline
 * (engine, skeleton captions, layout and timing, no model): the AVL inserts
 * 30, 20, 10, 40, 50, 35. If the backend's frame format drifts, regenerate
 * the fixture with scripts/study_suite/sample_lesson.py and these fail first.
 */
import { describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider } from '../src/components/PrimnoxFluentProvider';
import {
  StudyStage,
  engineTitle,
  ellipsePath,
  linePath,
  rectPath,
  sampleAvlLesson,
  seedFrom,
  wrapText,
  type StudyLesson,
} from '../src';

import diagramFixture from './fixtures/sample-diagram.json';
import mathsFixture from './fixtures/sample-maths.json';
import sequenceFixture from './fixtures/sample-sequence.json';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);
const diagramLesson = diagramFixture as unknown as StudyLesson;
const mathsLesson = mathsFixture as unknown as StudyLesson;
const sequenceLesson = sequenceFixture as unknown as StudyLesson;
const objectIds = (container: HTMLElement) =>
  [...container.querySelectorAll('[data-object-id]')].map((el) => el.getAttribute('data-object-id'));
const node = (container: HTMLElement, id: string) =>
  container.querySelector(`[data-object-id="${id}"]`) as SVGGElement | null;
const next = () => fireEvent.click(screen.getByRole('button', { name: 'Next step' }));
const caption = () => document.querySelector('p[aria-live="polite"]')?.textContent?.replace(/\s+/g, ' ').trim();

describe('StudyStage', () => {
  it('opens on the first beat with its caption and drawing', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} />);
    expect(caption()).toBe('Insert 30. It becomes the root.');
    expect(objectIds(container)).toEqual(['n30']);
    expect(screen.getByText('step 1 / 9')).toBeInTheDocument();
    expect(screen.getByText('Computed by the AVL engine')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Previous step' })).toBeDisabled();
  });

  it('Next moves to the following beat and draws what it adds', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} />);
    next();
    expect(caption()).toBe('Insert 20. Walk 30, then place it.');
    expect(objectIds(container).sort()).toEqual(['n20', 'n30']);
    // Only the new node draws its stroke in; the root was already on the board.
    expect(node(container, 'n20')?.getAttribute('data-animate')).toBe('true');
    expect(node(container, 'n30')?.getAttribute('data-animate')).toBe('false');
  });

  it('holds at a prediction until the learner answers, then says if they were right', () => {
    wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} />);
    expect(screen.getByText('30 is out of balance. Which move fixes it?')).toBeInTheDocument();
    next(); // to the beat's second step
    expect(screen.getByRole('button', { name: 'Next step' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Play' })).toBeDisabled();

    fireEvent.click(screen.getByRole('button', { name: 'Rotate right at 30' }));
    expect(screen.getByText('Right. Watch it happen next.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Rotate left at 30' })).toBeDisabled();

    next();
    expect(caption()).toMatch(/^Rotate right at 30\./);
  });

  it('a wrong answer names the right one, and skipping reveals it too', () => {
    const { unmount } = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} />);
    fireEvent.click(screen.getByRole('button', { name: 'Rotate left at 30' }));
    expect(screen.getByText(/Not quite\. The answer is Rotate right at 30/)).toBeInTheDocument();
    unmount();

    wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} />);
    fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
    expect(screen.getByText('The answer: Rotate right at 30.')).toBeInTheDocument();
  });

  it('a held Next says why, and a miss can be tried again and graded again', () => {
    const onAnswer = vi.fn();
    wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} onAnswer={onAnswer} />);
    next();
    expect(screen.getByText('Answer the prediction below, or skip it, to go on.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Rotate left at 30' }));
    expect(screen.queryByText('Answer the prediction below, or skip it, to go on.')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(screen.getByRole('button', { name: 'Next step' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Rotate right at 30' }));
    expect(screen.getByText('Right. Watch it happen next.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument();
    expect(onAnswer.mock.calls).toEqual([[2, 1], [2, 0]]);
  });

  it('a rotation keeps each node by id and moves it, rather than redrawing it', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} />);
    next();
    fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
    const before = node(container, 'n20');
    const beforeTransform = before?.style.transform;
    next(); // the rotate-right beat
    const after = node(container, 'n20');
    expect(after).toBe(before);
    expect(after?.style.transform).not.toBe(beforeTransform);
    expect(after?.getAttribute('data-animate')).toBe('false');
    // Edges wait for the glide instead of jumping ahead of the nodes.
    expect(container.querySelector('[data-links-delayed]')?.getAttribute('data-links-delayed')).toBe('true');
  });

  it('keeps a tree\'s root on the card\'s centre line while the tree grows', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} />);
    // Where node 30's centre lands on the card: the group's offset plus the
    // node's own position, both scaled.
    const rootCentre = () => {
      const g = container.querySelector<SVGGElement>('[data-frame-offset]');
      const k = Number(g?.getAttribute('data-frame-scale'));
      const offset = Number(g?.getAttribute('data-frame-offset'));
      const x = Number(node(container, 'n30')?.style.transform.match(/translate\(([-\d.]+)px/)?.[1]);
      return Math.round(offset + (x + 26) * k);
    };
    expect(rootCentre()).toBe(260);
    next();
    expect(rootCentre()).toBe(260);
  });

  it('switching style redraws the strokes but keeps every position', () => {
    const paths = (c: HTMLElement) => [...c.querySelectorAll('[data-object-id] path')].map((p) => p.getAttribute('d'));
    const transforms = (c: HTMLElement) =>
      [...c.querySelectorAll<SVGGElement>('[data-object-id]')].map((g) => g.style.transform);
    const clean = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={3} style="clean" />).container;
    const cleanPaths = paths(clean);
    const cleanTransforms = transforms(clean);
    cleanup();
    const board = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={3} style="whiteboard" />).container;
    expect(paths(board)).not.toEqual(cleanPaths);
    expect(transforms(board)).toEqual(cleanTransforms);
  });

  it('draws the same lesson identically every time', () => {
    const drawing = 'svg[role="img"]';
    const first = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={8} />).container.querySelector(drawing)?.outerHTML;
    const second = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={8} />).container.querySelectorAll(drawing);
    expect(second[second.length - 1]?.outerHTML).toBe(first);
  });

  it('with reduced motion nothing animates or glides', () => {
    const original = window.matchMedia;
    window.matchMedia = vi.fn((query: string) => ({
      matches: query.includes('reduce'),
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    })) as unknown as typeof window.matchMedia;
    try {
      const { container } = wrap(<StudyStage lesson={sampleAvlLesson} />);
      next();
      for (const g of container.querySelectorAll<SVGGElement>('[data-object-id]')) {
        expect(g.getAttribute('data-animate')).toBe('false');
        expect(g.style.transition).toBe('');
      }
      expect(container.querySelector('[data-links-delayed]')?.getAttribute('data-links-delayed')).toBe('false');
    } finally {
      window.matchMedia = original;
    }
  });

  it('the arrow keys step through the lesson', () => {
    wrap(<StudyStage lesson={sampleAvlLesson} />);
    const stage = screen.getByRole('img').parentElement as HTMLElement;
    fireEvent.keyDown(stage, { key: 'ArrowRight' });
    expect(caption()).toBe('Insert 20. Walk 30, then place it.');
    fireEvent.keyDown(stage, { key: 'ArrowLeft' });
    expect(caption()).toBe('Insert 30. It becomes the root.');
  });

  it('the arrow keys still work after a click on Next, and leave the value box alone', () => {
    wrap(<StudyStage lesson={sampleAvlLesson} tryLabel="Insert" onTryValue={async () => {}} />);
    const next = screen.getByRole('button', { name: 'Next step' });
    fireEvent.click(next);
    expect(caption()).toBe('Insert 20. Walk 30, then place it.');
    fireEvent.keyDown(next, { key: 'ArrowLeft' });
    expect(caption()).toBe('Insert 30. It becomes the root.');
    fireEvent.keyDown(screen.getByRole('textbox', { name: 'Insert a value of your own' }), { key: 'ArrowRight' });
    expect(caption()).toBe('Insert 30. It becomes the root.');
  });

  it('the arrow keys work before anything is clicked, and leave a field alone', () => {
    wrap(<><StudyStage lesson={sampleAvlLesson} /><input aria-label="ask" /></>);
    fireEvent.keyDown(document.body, { key: 'ArrowRight' });
    expect(caption()).toBe('Insert 20. Walk 30, then place it.');
    fireEvent.keyDown(screen.getByLabelText('ask'), { key: 'ArrowRight' });
    fireEvent.keyDown(document.body, { key: 'ArrowRight', ctrlKey: true });
    expect(caption()).toBe('Insert 20. Walk 30, then place it.');
    fireEvent.keyDown(document.body, { key: 'ArrowLeft' });
    expect(caption()).toBe('Insert 30. It becomes the root.');
  });

  it('the step dots jump straight to a beat', () => {
    wrap(<StudyStage lesson={sampleAvlLesson} />);
    fireEvent.click(screen.getByRole('button', { name: 'Go to step 5' }));
    expect(caption()).toMatch(/^Insert 40\./);
    expect(screen.getByRole('button', { name: 'Go to step 5' })).toHaveAttribute('aria-current', 'step');
  });

  it('reports the beat the learner is on so progress can be saved', () => {
    const onBeatChange = vi.fn();
    wrap(<StudyStage lesson={sampleAvlLesson} onBeatChange={onBeatChange} />);
    next();
    expect(onBeatChange).toHaveBeenLastCalledWith(1);
  });

  it('resumes with earlier answers, so an answered prediction no longer holds the lesson', () => {
    wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} initialAnswers={{ 2: 0 }} />);
    expect(screen.getByText('Right. Watch it happen next.')).toBeInTheDocument();
    next();
    expect(screen.getByRole('button', { name: 'Next step' })).not.toBeDisabled();
  });

  it('reports an answer so it can be graded and kept, and not a skip', () => {
    const onAnswer = vi.fn();
    const { unmount } = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} onAnswer={onAnswer} />);
    fireEvent.click(screen.getByRole('button', { name: 'Rotate left at 30' }));
    expect(onAnswer).toHaveBeenCalledWith(2, 1);
    unmount();
    const onSkip = vi.fn();
    wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} onAnswer={onSkip} />);
    fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
    expect(onSkip).not.toHaveBeenCalled();
  });

  it('while more beats are being written, the end of what arrived says so', () => {
    const partial = { ...sampleAvlLesson, beats: sampleAvlLesson.beats.slice(0, 2) };
    const { rerender } = wrap(<StudyStage lesson={partial} initialBeat={1} pending />);
    expect(screen.getByText('Writing the next step…')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Next step' })).toBeDisabled();
    rerender(
      <PrimnoxFluentProvider>
        <StudyStage lesson={{ ...sampleAvlLesson, beats: sampleAvlLesson.beats.slice(0, 3) }} initialBeat={1} pending />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getByRole('button', { name: 'Next step' })).not.toBeDisabled();
  });

  it('says what comes after the lesson at its last step, and not before', () => {
    const last = { ...sampleAvlLesson, beats: sampleAvlLesson.beats.slice(0, 2) };
    wrap(<StudyStage lesson={last} ending="That’s the whole lesson." />);
    expect(screen.queryByText('That’s the whole lesson.')).toBeNull();
    next();
    expect(screen.getByText('That’s the whole lesson.')).toBeInTheDocument();
  });

  it('Play steps through the real wire data on its timing and stops at a prediction', () => {
    vi.useFakeTimers();
    try {
      wrap(<StudyStage lesson={sampleAvlLesson} />);
      fireEvent.click(screen.getByRole('button', { name: 'Play' }));
      // In chunks: each step's timer is scheduled after the previous render.
      for (let i = 0; i < 30; i++) act(() => { vi.advanceTimersByTime(2_000); });
      expect(screen.getByText('30 is out of balance. Which move fixes it?')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Play' })).toBeDisabled();
    } finally {
      vi.useRealTimers();
    }
  });

  it('after a stop to ask, playing goes on by itself; a lesson stepped by hand does not', () => {
    vi.useFakeTimers();
    const run = () => { for (let i = 0; i < 30; i++) act(() => { vi.advanceTimersByTime(2_000); }); };
    try {
      wrap(<StudyStage lesson={sampleAvlLesson} />);
      fireEvent.click(screen.getByRole('button', { name: 'Play' }));
      run();
      const asked = screen.getByText(/^step \d+ \/ 9$/).textContent;
      fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
      expect(screen.getByRole('button', { name: 'Pause' })).toBeInTheDocument();
      run();
      expect(screen.getByText(/^step \d+ \/ 9$/).textContent).not.toBe(asked);
      cleanup();
      wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} />);
      next();
      fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
      expect(screen.getByRole('button', { name: 'Play' })).toBeEnabled();
    } finally {
      vi.useRealTimers();
    }
  });

  describe('read aloud', () => {
    /* A voice that says each thing when told to be done with it. */
    const speaker = () => {
      const spoken: string[] = [];
      let done: (() => void) | null = null;
      const stopped = vi.fn();
      return {
        spoken, stopped,
        finish: () => act(() => { const d = done; done = null; d?.(); }),
        busy: () => done !== null,
        say: (text: string, d: () => void) => { spoken.push(text); done = d; return () => { if (done === d) { done = null; stopped(); } }; },
      };
    };
    const stage = (v: ReturnType<typeof speaker>, over: Partial<Parameters<typeof StudyStage>[0]> = {}, on = true, hold = false) => (
      <PrimnoxFluentProvider><StudyStage lesson={sampleAvlLesson} voice={{ on, hold, onToggle: () => {}, say: v.say }} {...over} /></PrimnoxFluentProvider>);
    const tick = (ms = 1_000) => act(() => { vi.advanceTimersByTime(ms); });

    it('a step lasts as long as its words, then its question is read, then what became of the answer', () => {
      vi.useFakeTimers();
      try {
        const v = speaker();
        render(stage(v));
        tick(60_000);
        expect(v.spoken).toEqual([]);              // opened, and quiet
        fireEvent.click(screen.getByRole('button', { name: 'Play' }));
        expect(v.spoken).toEqual(['Insert 30. It becomes the root.']);
        tick(60_000);
        expect(screen.getByText('step 1 / 9')).toBeInTheDocument();
        v.finish(); tick();
        expect(v.spoken).toHaveLength(2);
        v.finish(); tick();                        // to the step that stops to ask
        for (let i = 0; i < 20; i++) tick();       // its drawing gets there
        v.finish(); tick();
        expect(v.spoken.at(-1)).toMatch(/^30 is out of balance\. Which move fixes it\? 1: /);
        v.finish(); tick();
        expect(screen.getByRole('button', { name: 'Play' })).toBeDisabled();
        const before = v.spoken.length;
        fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
        expect(v.spoken.at(-1)).toMatch(/^The answer: /);
        tick(30_000);
        expect(v.spoken).toHaveLength(before + 1); // not on top of itself
        v.finish(); tick();
        expect(screen.getByText('step 4 / 9')).toBeInTheDocument();
        expect(v.spoken).toHaveLength(before + 2);
      } finally {
        vi.useRealTimers();
      }
    });

    it('Pause and moving on both stop the voice, and going back reads it again', () => {
      const v = speaker();
      render(stage(v));
      fireEvent.click(screen.getByRole('button', { name: 'Play' }));
      fireEvent.click(screen.getByRole('button', { name: 'Pause' }));
      expect(v.stopped).toHaveBeenCalledTimes(1);
      expect(v.busy()).toBe(false);
      next();
      expect(v.spoken).toEqual(['Insert 30. It becomes the root.', 'Insert 20. Walk 30, then place it.']);
      fireEvent.click(screen.getByRole('button', { name: 'Previous step' }));
      expect(v.stopped).toHaveBeenCalledTimes(2);
      expect(v.spoken).toHaveLength(3);
    });

    it('answered before the question was read out: goes to the answer, and never back to the rest of it', () => {
      const v = speaker();
      render(stage(v, { initialBeat: 2 }));
      next();
      expect(v.spoken).toHaveLength(1);            // still on the step's own words
      fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
      expect(v.spoken).toHaveLength(2);
      expect(v.spoken[1]).toMatch(/^The answer: /);
      v.finish();
      expect(v.spoken).toHaveLength(2);
      expect(v.busy()).toBe(false);
    });

    it('keeps quiet while the learner talks, and picks the step up again after', () => {
      const v = speaker();
      const { rerender } = render(stage(v));
      fireEvent.click(screen.getByRole('button', { name: 'Play' }));
      rerender(stage(v, {}, true, true));
      expect(v.busy()).toBe(false);
      rerender(stage(v));
      expect(v.spoken).toEqual(['Insert 30. It becomes the root.', 'Insert 30. It becomes the root.']);
    });

    it('is switched on with one press, which plays; without a voice there is no button', () => {
      const v = speaker();
      const onToggle = vi.fn();
      const { unmount } = render(stage(v, { voice: { on: false, onToggle, say: v.say } }));
      fireEvent.click(screen.getByRole('button', { name: 'Read aloud' }));
      expect(onToggle).toHaveBeenCalledWith(true);
      expect(screen.getByRole('button', { name: 'Pause' })).toBeInTheDocument();
      unmount();
      render(stage(v, { voice: undefined }));
      expect(screen.queryByRole('button', { name: 'Read aloud' })).toBeNull();
    });
  });

  it('objects are only buttons when the learner can ask about them', () => {
    const { container, unmount } = wrap(<StudyStage lesson={sampleAvlLesson} />);
    expect(node(container, 'n30')?.getAttribute('role')).toBeNull();
    unmount();
    wrap(<StudyStage lesson={sampleAvlLesson} onSelect={() => {}} />);
    expect(screen.getByRole('button', { name: /^Node 30\b/ })).toHaveAttribute('aria-pressed', 'false');
  });

  it('clicking or pressing Enter on an object toggles it in the selection', () => {
    const onSelect = vi.fn();
    const { rerender } = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} onSelect={onSelect} />);
    fireEvent.click(screen.getByRole('button', { name: /^Node 30\b/ }));
    expect(onSelect).toHaveBeenLastCalledWith(['n30']);
    rerender(
      <PrimnoxFluentProvider>
        <StudyStage lesson={sampleAvlLesson} initialBeat={2} onSelect={onSelect} selected={['n30']} />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getByRole('button', { name: /^Node 30\b/ })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.keyDown(screen.getByRole('button', { name: /^Node 20\b/ }), { key: 'Enter' });
    expect(onSelect).toHaveBeenLastCalledWith(['n30', 'n20']);
    fireEvent.click(screen.getByRole('button', { name: /^Node 30\b/ }));
    expect(onSelect).toHaveBeenLastCalledWith([]);
  });

  it('Esc on the drawing clears the selection, and Enter on an object does not step the lesson', () => {
    const onSelect = vi.fn();
    wrap(<StudyStage lesson={sampleAvlLesson} onSelect={onSelect} selected={['n30']} />);
    fireEvent.keyDown(screen.getByRole('button', { name: /^Node 30\b/ }), { key: 'Escape' });
    expect(onSelect).toHaveBeenLastCalledWith([]);
    expect(caption()).toBe('Insert 30. It becomes the root.');
  });

  it('answers attached to an object show as numbered pins on it', () => {
    const { container } = wrap(
      <StudyStage lesson={sampleAvlLesson} initialBeat={2} pins={[{ id: 'n30', label: '1' }, { id: 'n30', label: '2' }]} />,
    );
    expect(container.querySelector('[data-object-id="n30"] [data-pin]')?.getAttribute('data-pin')).toBe('1,2');
    expect(container.querySelector('[data-object-id="n20"] [data-pin]')).toBeNull();
  });

  it('tree nodes show the balance the engine computed, and the unbalanced one is flagged', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} />);
    next();
    expect(node(container, 'n30')?.getAttribute('data-tone')).toBe('alert');
    expect(node(container, 'n30')?.querySelector('[data-badge]')?.textContent).toBe('+2');
    expect(node(container, 'n20')?.querySelector('[data-badge]')?.textContent).toBe('+1');
  });

  it('the caption leads with its first sentence in bold', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} />);
    expect(container.querySelector('p[aria-live="polite"] b')?.textContent).toBe('Insert 10.');
  });

  it('number keys answer an open prediction, but not while typing', () => {
    const onAnswer = vi.fn();
    wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} onAnswer={onAnswer} tryLabel="Insert" onTryValue={vi.fn()} />);
    fireEvent.keyDown(screen.getByRole('textbox', { name: 'Insert a value of your own' }), { key: '2' });
    expect(onAnswer).not.toHaveBeenCalled();
    fireEvent.keyDown(window, { key: '2' });
    expect(onAnswer).toHaveBeenCalledWith(2, 1);
  });

  it('the value box hands the learner\'s value over and clears when it works', async () => {
    const onTryValue = vi.fn().mockResolvedValue(undefined);
    wrap(<StudyStage lesson={sampleAvlLesson} tryLabel="Insert" onTryValue={onTryValue} />);
    const box = screen.getByRole('textbox', { name: 'Insert a value of your own' });
    fireEvent.change(box, { target: { value: '25' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(onTryValue).toHaveBeenCalledWith('25');
    await screen.findByDisplayValue('');
  });

  it('the value box gets an Add button once something is typed', async () => {
    const onTryValue = vi.fn().mockResolvedValue(undefined);
    wrap(<StudyStage lesson={sampleAvlLesson} tryLabel="Insert" onTryValue={onTryValue} />);
    expect(screen.queryByRole('button', { name: 'Add' })).not.toBeInTheDocument();
    fireEvent.change(screen.getByRole('textbox', { name: 'Insert a value of your own' }), { target: { value: '25' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    expect(onTryValue).toHaveBeenCalledWith('25');
    await screen.findByDisplayValue('');
  });

  it('a refused value shows why', async () => {
    const onTryValue = vi.fn().mockRejectedValue(new Error('30 is already in the tree.'));
    wrap(<StudyStage lesson={sampleAvlLesson} tryLabel="Insert" onTryValue={onTryValue} />);
    const box = screen.getByRole('textbox', { name: 'Insert a value of your own' });
    fireEvent.change(box, { target: { value: '30' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(await screen.findByRole('alert')).toHaveTextContent('30 is already in the tree.');
  });

  it('a lesson whose engine takes no value has no value box', () => {
    wrap(<StudyStage lesson={sampleAvlLesson} />);
    expect(screen.queryByRole('textbox')).toBeNull();
  });

  it('a lesson with no beats says so instead of crashing', () => {
    const empty: StudyLesson = { title: 'Nothing', level: 'intro', engine: null, beats: [] };
    wrap(<StudyStage lesson={empty} />);
    expect(screen.getByText('This lesson has nothing to show yet.')).toBeInTheDocument();
  });
});

describe('strokes', () => {
  it('a whiteboard stroke is the same for the same seed and differs between seeds', () => {
    const a = rectPath(0, 0, 60, 40, 'whiteboard', seedFrom('i3'));
    expect(rectPath(0, 0, 60, 40, 'whiteboard', seedFrom('i3'))).toBe(a);
    expect(rectPath(0, 0, 60, 40, 'whiteboard', seedFrom('i4'))).not.toBe(a);
    expect(ellipsePath(26, 26, 26, 26, 'whiteboard', 7)).toBe(ellipsePath(26, 26, 26, 26, 'whiteboard', 7));
    expect(linePath(0, 0, 100, 50, 'whiteboard', 7)).toBe(linePath(0, 0, 100, 50, 'whiteboard', 7));
  });

  it('a clean stroke is exact', () => {
    expect(rectPath(10, 20, 60, 40, 'clean', 1)).toBe('M10,20h60v40h-60Z');
    expect(linePath(0, 0, 100, 50, 'clean', 1)).toBe('M0,0 L100,50');
  });

  it('a whiteboard stroke stays near its exact shape', () => {
    const numbers = rectPath(0, 0, 60, 40, 'whiteboard', 99).match(/-?\d+(\.\d+)?/g)?.map(Number) ?? [];
    expect(numbers.length).toBeGreaterThan(8);
    for (const n of numbers) {
      expect(n).toBeGreaterThan(-6);
      expect(n).toBeLessThan(66);
    }
  });

  it('wraps a note into lines that fit its box', () => {
    expect(wrapText('Left side is two levels taller', 176, 8.4)).toEqual(['Left side is two', 'levels taller']);
    expect(wrapText('short', 176, 8.4)).toEqual(['short']);
    expect(wrapText('', 176, 8.4)).toEqual([]);
  });

  it('a diagram draws named parts and labelled arrows, the newest in brand, and says the content is the model’s', () => {
    const last = diagramLesson.beats.length - 1;
    const { container } = wrap(<StudyStage lesson={diagramLesson} initialBeat={last} />);
    expect(screen.getByText('From your model, laid out by Primnox')).toBeInTheDocument();
    const parts = [...container.querySelectorAll('[data-shape="part"]')].map((g) => g.textContent);
    expect(parts).toEqual(expect.arrayContaining(['CPU', 'Cache', 'Main memory', 'Disk']));
    const arrows = [...container.querySelectorAll('[data-link]')];
    expect(arrows.map((a) => a.getAttribute('data-directed'))).toEqual(['true', 'true', 'true']);
    expect(arrows.map((a) => a.textContent)).toEqual(['asks first', 'on a miss', 'page fault']);
    expect(arrows.filter((a) => a.getAttribute('data-tone') === 'now')).toHaveLength(1);
  });

  it('a sequence draws actors and lifelines, and only the actors can be asked about', () => {
    const { container } = wrap(<StudyStage lesson={sequenceLesson} initialBeat={2} onSelect={() => undefined} />);
    expect(container.querySelectorAll('[data-shape="lifeline"] line')).toHaveLength(2);
    expect(screen.getByRole('button', { name: 'Client' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Server' })).toBeInTheDocument();
    const anchors = [...container.querySelectorAll('[data-shape="anchor"]')];
    expect(anchors.length).toBe(6);
    expect(anchors.every((a) => !a.hasAttribute('role'))).toBe(true);
    expect([...container.querySelectorAll('[data-link]')].map((a) => a.textContent)).toEqual(['SYN', 'SYN-ACK', 'ACK']);
  });

  /* The maths fixture (scripts/study_suite/sample_maths.py): x² − 4 factored,
     then sketched from −4 to 4. */
  it('a maths lesson typesets each line with KaTeX and says the engine computed it', () => {
    const { container } = wrap(<StudyStage lesson={mathsLesson} initialBeat={1} />);
    expect(screen.getByText('Computed by the maths engine')).toBeInTheDocument();
    expect(screen.getByText('Function plot')).toBeInTheDocument();
    const lines = [...container.querySelectorAll('[data-shape="formula"]')];
    expect(lines.map((g) => g.getAttribute('data-object-id'))).toEqual(['f:0', 'f:1']);
    expect(lines.every((g) => g.querySelector('foreignObject .katex'))).toBe(true);
    // KaTeX's MathML copy carries the maths for a screen reader.
    expect(node(container, 'f:1')?.querySelector('math')?.textContent).toContain('x−2');
    expect(node(container, 'f:1')?.getAttribute('data-highlighted')).toBe('true');
    expect(node(container, 'f:1:move')?.textContent).toBe('factor');
  });

  it('asks the factoring before it is shown, with the engine’s wrong answers', () => {
    wrap(<StudyStage lesson={mathsLesson} />);
    expect(screen.getByText('Factor x² − 4. What do you get?')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '(x + 2)²' }));
    expect(screen.getByText(/Not quite\. The answer is \(x − 2\)\(x \+ 2\)/)).toBeInTheDocument();
  });

  it('a plot draws its axes and marks before the curve, and the curve last', () => {
    const { container } = wrap(<StudyStage lesson={mathsLesson} initialBeat={3} />);
    expect(container.querySelectorAll('[data-shape="axis"]')).toHaveLength(2);
    expect(node(container, 'g:grid')?.querySelector('path')?.getAttribute('d')).toMatch(/^M/);
    expect(node(container, 'g:curve')).toBeNull();
    expect(node(container, 'g:root0')?.getAttribute('data-highlighted')).toBe('true');
    expect(node(container, 'g:root0:label')?.textContent).toBe('(−2, 0)');
    cleanup();

    const last = mathsLesson.beats.length - 1;
    const done = wrap(<StudyStage lesson={mathsLesson} initialBeat={last} />).container;
    const curve = node(done, 'g:curve');
    expect(curve?.querySelector('path')?.getAttribute('d')).toMatch(/^M[\d.]+,[\d.]+( L[\d.]+,[\d.]+)+$/);
    expect(curve?.getAttribute('data-highlighted')).toBe('true');
    expect(node(done, 'g:turn0:label')?.textContent).toBe('(0, −4)');
    const ticks = [...done.querySelectorAll('[data-shape="tick"]')].map((t) => t.textContent);
    expect(ticks).toEqual(expect.arrayContaining(['−4', '−2', '2', '4', 'x', 'y']));
  });

  it('only lines of working and marked points can be asked about', () => {
    const last = mathsLesson.beats.length - 1;
    wrap(<StudyStage lesson={mathsLesson} initialBeat={last} onSelect={() => undefined} />);
    expect(screen.getByRole('button', { name: 'x² − 4' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Point (−2, 0)' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /axis|grid|factor/ })).toBeNull();
  });
});

describe('engineTitle', () => {
  it('names a stack, a queue, and the two side by side', () => {
    const lesson = (kind: string) => ({ ...sampleAvlLesson, engine: { name: 'linear', params: { kind } } }) as StudyLesson;
    expect(engineTitle(lesson('stack'))).toBe('Stack');
    expect(engineTitle(lesson('queue'))).toBe('Queue');
    expect(engineTitle(lesson('both'))).toBe('Stack and queue');
  });
});

