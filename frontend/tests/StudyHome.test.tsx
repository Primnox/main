/* The Study home: what it offers to resume, what's next, and where the
 * learner's predictions went wrong, all from the lesson list. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider, sampleAvlLesson } from '@primnox/ui';
import { StudyHome, lessonToContinue } from '../src/app/views/study/StudyHome';
import type { LessonDetail, LessonSummary } from '../src/lib/crs';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

const lesson = (over: Partial<LessonSummary>): LessonSummary => ({
  id: 'ls_1', title: 'AVL rotations', topic: 'AVL rotations', depth: 'beginner', style: 'clean', status: 'ready',
  current_step: 0, beats: 9, reason: null, engine: 'avl', minutes_left: 3, predictions: 3, answered: 0, right: 0,
  missed_steps: [], waiting_at_prediction: false, created_at: 1, updated_at: 1, ...over,
});

const props = { recentAnswers: [], continueDetail: null, onOpen: vi.fn(), onNew: vi.fn() };

describe('study home', () => {
  it('offers the latest unfinished lesson, where it stopped', () => {
    const rows = [
      lesson({ id: 'done', title: 'Binary search', engine: 'search', current_step: 6, beats: 7 }),
      lesson({ id: 'avl', current_step: 3, waiting_at_prediction: true }),
    ];
    expect(lessonToContinue(rows)?.id).toBe('avl');
    const onOpen = vi.fn();
    wrap(<StudyHome {...props} rows={rows} onOpen={onOpen} />);
    const card = screen.getByRole('region', { name: 'Continue' });
    expect(within(card).getByText('Lesson · AVL tree')).toBeInTheDocument();
    expect(within(card).getByText(/You stopped at step 4 of 9, just before a prediction\./)).toBeInTheDocument();
    fireEvent.click(within(card).getByRole('button', { name: 'Resume lesson' }));
    expect(onOpen).toHaveBeenCalledWith('avl');
  });

  it('lists what is left in each unfinished lesson, and every lesson with its progress', () => {
    const rows = [
      lesson({ id: 'a', current_step: 3, minutes_left: 4 }),
      lesson({ id: 'b', title: 'Stacks', engine: 'linear', current_step: 0, beats: 5, minutes_left: 2, predictions: 1 }),
      lesson({ id: 'c', title: 'Merge sort', engine: 'sorting', current_step: 7, beats: 8, predictions: 2, answered: 2, right: 1, missed_steps: [4] }),
    ];
    wrap(<StudyHome {...props} rows={rows} />);
    const next = screen.getByRole('region', { name: 'Up next' });
    expect(within(next).getByText('6 min · from your unfinished lessons')).toBeInTheDocument();
    expect(within(next).getByText('Finish AVL rotations')).toBeInTheDocument();
    expect(within(next).getByText('Lesson, 6 steps left')).toBeInTheDocument();
    expect(within(next).getByText('Lesson, 5 steps left')).toBeInTheDocument();
    expect(within(next).queryByText('Finish Merge sort')).not.toBeInTheDocument();
    const grid = screen.getByRole('region', { name: 'Your lessons' });
    expect(within(grid).getByText('100% through')).toBeInTheDocument();
    expect(within(grid).getByText('1/2 predictions right')).toBeInTheDocument();
  });

  it('a missed prediction is a weak spot whose Fix opens that step', () => {
    const onOpen = vi.fn();
    const rows = [lesson({ id: 'c', title: 'Merge sort', engine: 'sorting', current_step: 7, beats: 8, predictions: 3, answered: 2, right: 1, missed_steps: [4] })];
    wrap(<StudyHome {...props} rows={rows} onOpen={onOpen} />);
    const spots = screen.getByRole('region', { name: 'Weak spots' });
    expect(within(spots).getByText('1 of 2 predictions right')).toBeInTheDocument();
    fireEvent.click(within(spots).getByRole('button', { name: 'Fix Merge sort' }));
    expect(onOpen).toHaveBeenCalledWith('c', 4);
    expect(screen.getByRole('img', { name: '33 percent of predictions right' })).toBeInTheDocument();
    expect(screen.getByText(/1 of 3 predictions right first time/)).toBeInTheDocument();
  });

  it('with no lessons it asks what to learn instead of inventing progress', () => {
    const onNew = vi.fn();
    wrap(<StudyHome {...props} rows={[]} onNew={onNew} />);
    expect(screen.getByRole('heading', { name: 'What do you want to learn?' })).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Up next' })).not.toBeInTheDocument();
    expect(screen.getByText(/Nothing yet\. A prediction you get wrong shows up here/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Start a lesson' }));
    expect(onNew).toHaveBeenCalled();
  });

  it('counts this week’s answers by local day, today last', () => {
    const now = Date.now();
    const day = 24 * 3600 * 1000;
    wrap(<StudyHome {...props} rows={[lesson({})]} recentAnswers={[now - 3 * day, now - 1000, now - 500]} />);
    expect(screen.getByText('3 answers')).toBeInTheDocument();
  });

  it('draws the continue lesson where it stopped', () => {
    const detail = { ...lesson({ current_step: 2 }), lesson: sampleAvlLesson, attempts: [], branches: [], objects: [], try_value: null } as LessonDetail;
    const { container } = wrap(<StudyHome {...props} rows={[lesson({ current_step: 2 })]} continueDetail={detail} />);
    expect(container.querySelectorAll('[data-study-home] svg [data-object-id]').length).toBeGreaterThan(0);
  });
});
