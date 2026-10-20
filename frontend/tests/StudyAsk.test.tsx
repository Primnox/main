/* The ask panel under the lesson drawing: selection chips, the question box,
 * numbered answers for this step, and off-topic answers folded away. The
 * backend that answers is spied on; what is under test is what the learner
 * sees and what is sent. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider, type StudyObject } from '@primnox/ui';
import { StudyAsk, answersAt } from '../src/app/views/StudyAsk';
import { api, type LessonBranch } from '../src/lib/crs';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

const objects = new Map<string, StudyObject>([
  ['n30', { id: 'n30', shape: 'tree_node', x: 0, y: 0, w: 52, h: 52, text: '30', kind: 'engine' }],
  ['n20', { id: 'n20', shape: 'tree_node', x: 0, y: 0, w: 52, h: 52, text: '20', kind: 'engine' }],
]);

const branch = (over: Partial<LessonBranch> = {}): LessonBranch => ({
  id: 'sb_1', step: 2, question: 'why +2?', selected: ['n30'], answer: 'Its left side is two levels taller.',
  refers_to: ['n30'], on_topic: true, checked: true, created_at: 1, ...over,
});

function panel(props: Partial<Parameters<typeof StudyAsk>[0]> = {}) {
  const base = {
    lessonId: 'ls_1', step: 2, objects, selection: [] as string[], onSelectionChange: vi.fn(),
    branches: [] as LessonBranch[], onBranchAdded: vi.fn(), onBranchRemoved: vi.fn(), onGoToStep: vi.fn(),
  };
  const all = { ...base, ...props };
  wrap(<StudyAsk {...all} />);
  return all;
}

describe('StudyAsk', () => {
  it('with nothing selected it says how to pick something', () => {
    panel();
    expect(screen.getByText(/Click anything on the drawing/)).toBeInTheDocument();
  });

  it('shows the selection as removable chips named like the drawing', () => {
    const p = panel({ selection: ['n30', 'n20'] });
    expect(screen.getByText('Node 30')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Remove Node 30' }));
    expect(p.onSelectionChange).toHaveBeenCalledWith(['n20']);
  });

  it('sends the question with the selection and the step, and adds the answer', async () => {
    const made = branch({ id: 'sb_9' });
    const ask = vi.spyOn(api, 'askLesson').mockResolvedValue(made);
    const p = panel({ selection: ['n30'] });
    fireEvent.change(screen.getByRole('textbox', { name: 'Your question' }), { target: { value: 'why +2?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }));
    await waitFor(() => expect(p.onBranchAdded).toHaveBeenCalledWith(made));
    expect(ask).toHaveBeenCalledWith('ls_1', { question: 'why +2?', selected: ['n30'], step: 2 });
  });

  it('a refused question shows the backend’s reason', async () => {
    vi.spyOn(api, 'askLesson').mockRejectedValue(new Error('Select objects that are on the drawing at this step.'));
    panel();
    fireEvent.change(screen.getByRole('textbox', { name: 'Your question' }), { target: { value: 'why?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Select objects that are on the drawing');
  });

  it('numbers this step’s answers, folds the off-topic ones, and links answers on other steps', () => {
    const p = panel({
      branches: [branch(), branch({ id: 'sb_2', on_topic: false, question: 'pizza?', answer: 'Outside this lesson.' }),
        branch({ id: 'sb_3', step: 0, question: 'what is a root?' })],
    });
    const cards = screen.getByRole('list', { name: 'Answers for this step' });
    expect(cards.querySelectorAll('li')).toHaveLength(1);
    expect(screen.getByText('Outside this lesson (1)')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Go to step 1' }));
    expect(p.onGoToStep).toHaveBeenCalledWith(0);
  });

  it('says plainly when an answer is the board’s facts instead of the model’s', () => {
    panel({ branches: [branch({ checked: false, answer: 'I couldn’t give a checked answer to that. …' })] });
    expect(screen.getByText(/didn’t pass the checks/)).toBeInTheDocument();
  });

  it('the pins on the drawing follow the same numbering as the cards', () => {
    const list = [branch({ id: 'a' }), branch({ id: 'b', on_topic: false }), branch({ id: 'c', refers_to: ['n20'] })];
    expect(answersAt(list, 2).map((b) => b.id)).toEqual(['a', 'c']);
  });
});
