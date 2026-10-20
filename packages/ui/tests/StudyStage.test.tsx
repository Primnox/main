/* The lesson stage, played against a real lesson from the backend pipeline
 * (engine, skeleton captions, layout and timing, no model): the AVL inserts
 * 30, 20, 10, 40, 50, 35. If the backend's frame format drifts, regenerate
 * the fixture with scripts/study_suite/sample_lesson.py and these fail first.
 */
import { describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider } from '../src/components/PrimnoxFluentProvider';
import {
  StudyStage,
  ellipsePath,
  linePath,
  rectPath,
  sampleAvlLesson,
  seedFrom,
  wrapText,
  type StudyLesson,
} from '../src';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);
const objectIds = (container: HTMLElement) =>
  [...container.querySelectorAll('[data-object-id]')].map((el) => el.getAttribute('data-object-id'));
const node = (container: HTMLElement, id: string) =>
  container.querySelector(`[data-object-id="${id}"]`) as SVGGElement | null;
const next = () => fireEvent.click(screen.getByRole('button', { name: 'Next step' }));

describe('StudyStage', () => {
  it('opens on the first beat with its caption and drawing', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} />);
    expect(screen.getByText('Insert 30. It becomes the root.')).toBeInTheDocument();
    expect(objectIds(container)).toEqual(['n30']);
    expect(screen.getByText('Step 1 of 9')).toBeInTheDocument();
    expect(screen.getByText('Computed by the AVL engine')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Previous step' })).toBeDisabled();
  });

  it('Next moves to the following beat and draws what it adds', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} />);
    next();
    expect(screen.getByText('Insert 20. Walk 30, then place it.')).toBeInTheDocument();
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
    expect(screen.getByText(/^Rotate right at 30\./)).toBeInTheDocument();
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

  it('centres each frame in the board so a growing tree grows from the middle', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} />);
    const offset = () => Number(container.querySelector('[data-frame-offset]')?.getAttribute('data-frame-offset'));
    const alone = offset();
    next();
    next();
    expect(alone).toBeGreaterThan(0);
    expect(offset()).toBeLessThan(alone);
  });

  it('switching style redraws the strokes but keeps every position', () => {
    const { container } = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={3} />);
    const paths = () => [...container.querySelectorAll('[data-object-id] path')].map((p) => p.getAttribute('d'));
    const transforms = () => [...container.querySelectorAll<SVGGElement>('[data-object-id]')].map((g) => g.style.transform);
    const boardPaths = paths();
    const boardTransforms = transforms();

    fireEvent.click(screen.getByRole('button', { name: 'Clean' }));
    expect(paths()).not.toEqual(boardPaths);
    expect(transforms()).toEqual(boardTransforms);
    expect(screen.getByRole('button', { name: 'Clean' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('draws the same lesson identically every time', () => {
    const first = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={8} />).container.querySelector('svg')?.outerHTML;
    const second = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={8} />).container.querySelectorAll('svg');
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
    expect(screen.getByText('Insert 20. Walk 30, then place it.')).toBeInTheDocument();
    fireEvent.keyDown(stage, { key: 'ArrowLeft' });
    expect(screen.getByText('Insert 30. It becomes the root.')).toBeInTheDocument();
  });

  it('the step dots jump straight to a beat', () => {
    wrap(<StudyStage lesson={sampleAvlLesson} />);
    fireEvent.click(screen.getByRole('button', { name: 'Go to step 5' }));
    expect(screen.getByText(/^Insert 40\./)).toBeInTheDocument();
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

  it('objects are only buttons when the learner can ask about them', () => {
    const { container, unmount } = wrap(<StudyStage lesson={sampleAvlLesson} />);
    expect(node(container, 'n30')?.getAttribute('role')).toBeNull();
    unmount();
    wrap(<StudyStage lesson={sampleAvlLesson} onSelect={() => {}} />);
    expect(screen.getByRole('button', { name: 'Node 30' })).toHaveAttribute('aria-pressed', 'false');
  });

  it('clicking or pressing Enter on an object toggles it in the selection', () => {
    const onSelect = vi.fn();
    const { rerender } = wrap(<StudyStage lesson={sampleAvlLesson} initialBeat={2} onSelect={onSelect} />);
    fireEvent.click(screen.getByRole('button', { name: 'Node 30' }));
    expect(onSelect).toHaveBeenLastCalledWith(['n30']);
    rerender(
      <PrimnoxFluentProvider>
        <StudyStage lesson={sampleAvlLesson} initialBeat={2} onSelect={onSelect} selected={['n30']} />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getByRole('button', { name: 'Node 30' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.keyDown(screen.getByRole('button', { name: 'Node 20' }), { key: 'Enter' });
    expect(onSelect).toHaveBeenLastCalledWith(['n30', 'n20']);
    fireEvent.click(screen.getByRole('button', { name: 'Node 30' }));
    expect(onSelect).toHaveBeenLastCalledWith([]);
  });

  it('Esc on the drawing clears the selection, and Enter on an object does not step the lesson', () => {
    const onSelect = vi.fn();
    wrap(<StudyStage lesson={sampleAvlLesson} onSelect={onSelect} selected={['n30']} />);
    fireEvent.keyDown(screen.getByRole('button', { name: 'Node 30' }), { key: 'Escape' });
    expect(onSelect).toHaveBeenLastCalledWith([]);
    expect(screen.getByText('Insert 30. It becomes the root.')).toBeInTheDocument();
  });

  it('answers attached to an object show as numbered pins on it', () => {
    const { container } = wrap(
      <StudyStage lesson={sampleAvlLesson} initialBeat={2} pins={[{ id: 'n30', label: '1' }, { id: 'n30', label: '2' }]} />,
    );
    expect(container.querySelector('[data-object-id="n30"] [data-pin]')?.getAttribute('data-pin')).toBe('1,2');
    expect(container.querySelector('[data-object-id="n20"] [data-pin]')).toBeNull();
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
});
