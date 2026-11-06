/* "Keeping in mind" for a lesson: what the tutor is working from, each item
 * with where it came from, and the learner's changes (edit, remove, put back). */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { StudyKeeping, originLabel } from '../src/app/views/study/StudyKeeping';
import type { LessonState, LessonStateItem } from '../src/lib/crs';

const item = (over: Partial<LessonStateItem>): LessonStateItem =>
  ({ key: 'goal', kind: 'goal', text: 'AVL rotations', origin: 'user', status: 'open', ...over });

const state = (over: Partial<LessonState> = {}): LessonState => ({
  items: [
    item({}),
    item({ key: 'focus', kind: 'focus', text: 'Step 4 of 9: Node 30 is out of balance.', origin: 'lesson' }),
    item({ key: 'level', kind: 'level', text: 'Beginner level', origin: 'user' }),
    item({ key: 'predict:3', kind: 'question', text: 'Which rotation fixes it?', origin: 'lesson:step 4' }),
    item({ key: 'question:sb_1', kind: 'question', text: 'Why +2 and not −2?', origin: 'user', status: 'answered' }),
    item({ key: 'fact:n30', kind: 'fact', text: 'node 30: balance +2, left child 20', origin: 'engine:avl' }),
  ],
  removed: [],
  step: 3,
  ...over,
});

const wrap = (ui: React.ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);
const handlers = () => ({ onEdit: vi.fn(), onRemove: vi.fn(), onRestore: vi.fn() });

describe('Keeping in mind', () => {
  it('groups what the lesson is working from and says where each item came from', () => {
    wrap(<StudyKeeping state={state()} {...handlers()} />);
    for (const heading of ['Goal', 'Focus', 'Level', 'Questions', 'Facts on the drawing']) {
      expect(screen.getByText(heading)).toBeInTheDocument();
    }
    const fact = screen.getByText('node 30: balance +2, left child 20').closest('[data-keeping-item]') as HTMLElement;
    expect(within(fact).getByText('Engine · avl')).toBeInTheDocument();
    const goal = screen.getByText('AVL rotations').closest('[data-keeping-item]') as HTMLElement;
    expect(within(goal).getByText('You')).toBeInTheDocument();
    const predict = screen.getByText('Which rotation fixes it?').closest('[data-keeping-item]') as HTMLElement;
    expect(within(predict).getByText('Lesson, step 4')).toBeInTheDocument();
  });

  it('shows a question the learner asked as answered', () => {
    wrap(<StudyKeeping state={state()} {...handlers()} />);
    const q = screen.getByText('Why +2 and not −2?').closest('[data-keeping-item]') as HTMLElement;
    expect(within(q).getByText('answered')).toBeInTheDocument();
  });

  it('removes an item through the handler it was given', () => {
    const h = handlers();
    wrap(<StudyKeeping state={state()} {...h} />);
    const level = screen.getByText('Beginner level').closest('[data-keeping-item]') as HTMLElement;
    fireEvent.click(within(level).getByRole('button', { name: 'Remove' }));
    expect(h.onRemove).toHaveBeenCalledWith('level');
  });

  it('edits the wording and saves it under the same key, but not a fact the engine gave', () => {
    const h = handlers();
    wrap(<StudyKeeping state={state()} {...h} />);
    const goal = screen.getByText('AVL rotations').closest('[data-keeping-item]') as HTMLElement;
    fireEvent.click(within(goal).getByRole('button', { name: 'Edit' }));
    const input = screen.getByLabelText('Wording for AVL rotations') as HTMLInputElement;
    fireEvent.change(input, { target: { value: 'Understand AVL rotations for the exam' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(h.onEdit).toHaveBeenCalledWith('goal', 'Understand AVL rotations for the exam');

    const fact = screen.getByText('node 30: balance +2, left child 20').closest('[data-keeping-item]') as HTMLElement;
    expect(within(fact).queryByRole('button', { name: 'Edit' })).toBeNull();
  });

  it('will not save an empty wording', () => {
    wrap(<StudyKeeping state={state()} {...handlers()} />);
    const goal = screen.getByText('AVL rotations').closest('[data-keeping-item]') as HTMLElement;
    fireEvent.click(within(goal).getByRole('button', { name: 'Edit' }));
    fireEvent.change(screen.getByLabelText('Wording for AVL rotations'), { target: { value: '   ' } });
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  it('keeps removed items out of the list and lets the learner put them back', () => {
    const h = handlers();
    const removed = [item({ key: 'level', kind: 'level', text: 'Beginner level', origin: 'user' })];
    wrap(<StudyKeeping state={state({ items: state().items.filter((i) => i.key !== 'level'), removed })} {...h} />);
    expect(screen.queryByText('Beginner level', { selector: '[data-keeping-item] *' })).toBeNull();
    const row = screen.getByText('Beginner level').closest('[data-keeping-removed]') as HTMLElement;
    fireEvent.click(within(row).getByRole('button', { name: 'Put back' }));
    expect(h.onRestore).toHaveBeenCalledWith('level');
  });

  it('shows the wording Primnox first read beside an edited item', () => {
    wrap(<StudyKeeping state={state({ items: [item({ status: 'edited', text: 'Learn AVL', replaces: 'AVL rotations' })] })} {...handlers()} />);
    expect(screen.getByText('AVL rotations')).toBeInTheDocument();
    expect(screen.getByText('your wording')).toBeInTheDocument();
  });

  it('says so when there is nothing yet', () => {
    wrap(<StudyKeeping state={state({ items: [], removed: [] })} {...handlers()} />);
    expect(screen.getByText('Nothing yet. It fills in as you go.')).toBeInTheDocument();
  });

  it('names origins in words the learner reads', () => {
    expect(originLabel('user')).toBe('You');
    expect(originLabel('lesson')).toBe('Lesson');
    expect(originLabel('lesson:step 12')).toBe('Lesson, step 12');
    expect(originLabel('engine:binary_search')).toBe('Engine · binary search');
  });
});
