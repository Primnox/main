/* The lesson canvas's parts: lesson path, start card, ask bar, tool bar and
 * the Code format. The canvas page composes these; each is checked here for
 * what the learner sees and what it reports back. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider, sampleAvlLesson } from '@primnox/ui';
import { BranchCard, LessonPathCard, SourceExcerpt, StartLessonCard, StatusCard, citationOf } from '../src/app/views/study/StudyCards';
import { AskBar, CanvasToolbar, CodeLesson } from '../src/app/views/study/StudyBars';
import { BOARD_W, fitView } from '../src/app/views/study/StudyCanvas';
import type { LessonBranch, LessonSummary } from '../src/lib/crs';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

const lesson = (over: Partial<LessonSummary>): LessonSummary => ({
  id: 'ls_1', title: 'AVL rotations', topic: 'AVL rotations', depth: 'beginner', style: 'clean', status: 'ready',
  current_step: 0, beats: 9, reason: null, engine: 'avl', minutes_left: 3, predictions: 3, answered: 0, right: 0,
  missed_steps: [], waiting_at_prediction: false, created_at: 1, updated_at: 1, ...over,
});

describe('lesson path', () => {
  const props = {
    lessons: [lesson({ id: 'a', title: 'AVL rotations' }), lesson({ id: 'b', title: 'Binary search', current_step: 6, beats: 7 })],
    currentId: 'a', step: 3, beats: 9, predictions: { total: 3, answered: 1 },
    onOpen: vi.fn(), onNew: vi.fn(), onDelete: vi.fn(), onCheckpoint: vi.fn(),
  };

  it('marks the open lesson with its step and offers the checkpoint', () => {
    wrap(<LessonPathCard {...props} />);
    expect(screen.getByRole('button', { name: /AVL rotations/ })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByText('4/9')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Checkpoint · 3 questions/ }));
    expect(props.onCheckpoint).toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: /Binary search/ }));
    expect(props.onOpen).toHaveBeenCalledWith('b');
  });

  it('deleting asks first', () => {
    wrap(<LessonPathCard {...props} />);
    fireEvent.click(screen.getByRole('button', { name: 'Delete lesson' }));
    expect(props.onDelete).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(props.onDelete).toHaveBeenCalled();
  });
});

describe('starting a lesson', () => {
  it('sends the topic with the chosen depth, or opens a built-in one', () => {
    const onStart = vi.fn();
    wrap(<StartLessonCard builtIn={[{ key: 'avl', title: 'AVL rotations' }]} busy={false} error={null} onStart={onStart} />);
    fireEvent.click(screen.getByRole('radio', { name: 'Detailed' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'What do you want to learn?' }), { target: { value: 'heaps' } });
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    expect(onStart).toHaveBeenLastCalledWith({ topic: 'heaps', depth: 'detailed' });
    fireEvent.click(screen.getByRole('button', { name: 'AVL rotations' }));
    expect(onStart).toHaveBeenLastCalledWith({ topic: 'AVL rotations', quick: true, depth: 'detailed' });
  });
});

describe('ask bar', () => {
  it('names what is selected, sends the question, and clears when answered', async () => {
    const onAsk = vi.fn().mockResolvedValue(undefined);
    const onRemove = vi.fn();
    wrap(<AskBar selection={[{ id: 'n30', label: 'Node 30' }]} onRemove={onRemove} onAsk={onAsk} disabled={false} />);
    expect(screen.getByText('Asking about')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Remove Node 30' }));
    expect(onRemove).toHaveBeenCalledWith('n30');
    const box = screen.getByRole('textbox', { name: 'Ask about what’s selected' });
    fireEvent.change(box, { target: { value: 'why +2?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    expect(onAsk).toHaveBeenCalledWith('why +2?');
    await waitFor(() => expect(box).toHaveValue(''));
  });

  it('after a question, offers to go back to the step it was asked from', () => {
    const onReturn = vi.fn();
    wrap(<AskBar selection={[]} onRemove={vi.fn()} onAsk={vi.fn()} disabled={false}
      returnTo={{ step: 3, caption: 'Node 30 is out of balance.' }} onReturn={onReturn} />);
    const back = screen.getByRole('button', { name: 'Back to step 4: Node 30 is out of balance.' });
    fireEvent.click(back);
    expect(onReturn).toHaveBeenCalledTimes(1);
  });

  it('offers nothing to return to when there is no step to go back to', () => {
    wrap(<AskBar selection={[]} onRemove={vi.fn()} onAsk={vi.fn()} disabled={false} returnTo={null} onReturn={vi.fn()} />);
    expect(screen.queryByRole('button', { name: /Back to step/ })).toBeNull();
  });

  it('a refused question shows the reason', async () => {
    wrap(<AskBar selection={[]} onRemove={vi.fn()} onAsk={vi.fn().mockRejectedValue(new Error('Select objects that are on the drawing at this step.'))} disabled={false} />);
    fireEvent.change(screen.getByRole('textbox', { name: 'Ask about what’s selected' }), { target: { value: 'why?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('on the drawing');
  });
});

describe('tool bar', () => {
  it('offers the formats this version has and says which are coming', () => {
    const onFormat = vi.fn();
    wrap(<CanvasToolbar tool="select" onTool={vi.fn()} format="visual" onFormat={onFormat} onAddNote={vi.fn()} onBranch={vi.fn()} codeAvailable />);
    expect(screen.getByRole('radio', { name: 'Visual' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByRole('radio', { name: 'Story' })).toBeDisabled();
    expect(screen.getByRole('radio', { name: 'Simulate' })).toBeDisabled();
    fireEvent.click(screen.getByRole('radio', { name: 'Code' }));
    expect(onFormat).toHaveBeenCalledWith('code');
  });

  it('a lesson without code can\'t switch to Code', () => {
    wrap(<CanvasToolbar tool="select" onTool={vi.fn()} format="visual" onFormat={vi.fn()} onAddNote={vi.fn()} onBranch={vi.fn()} codeAvailable={false} />);
    expect(screen.getByRole('radio', { name: 'Code' })).toBeDisabled();
  });
});

describe('Code format', () => {
  it('marks the lines for the step the drawing is on', () => {
    // Beat 3 of the sample is the rotate-right reveal.
    const { container } = wrap(<CodeLesson lesson={sampleAvlLesson} step={3} onStep={vi.fn()} />);
    const marked = [...container.querySelectorAll('[data-marked]')].map((l) => l.textContent ?? '');
    expect(marked.some((l) => l.includes('return rotate_right(node)'))).toBe(true);
    expect(marked.some((l) => l.includes('return rotate_left(node)'))).toBe(false);
  });
});

describe('branch card', () => {
  const branch: LessonBranch = {
    id: 'sb_1', step: 2, question: 'Why doesn’t a rotation break the order?', selected: ['n30'], answer: 'Read the keys left to right.',
    refers_to: ['n30'], on_topic: true, checked: true, created_at: 1,
  };

  it('says what it hangs from, and carries a number only beside other answers', () => {
    const { rerender } = wrap(<BranchCard branch={branch} number={null} fromLabel="Node 30" refLabels={[]} onRemove={vi.fn()} onSelectRef={vi.fn()} />);
    expect(screen.getByText('from node 30')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Branch' })).toBeInTheDocument();
    rerender(<PrimnoxFluentProvider><BranchCard branch={branch} number={2} fromLabel="Node 30" refLabels={[]} onRemove={vi.fn()} onSelectRef={vi.fn()} /></PrimnoxFluentProvider>);
    expect(screen.getByRole('region', { name: 'Branch 2' })).toBeInTheDocument();
  });
});

describe('canvas first view', () => {
  it('shows the whole board, centred, when there is room, never past 100%', () => {
    expect(fitView(1600)).toEqual({ x: Math.round((1600 - BOARD_W) / 2), y: 0, zoom: 1 });
    expect(fitView(1200)).toEqual({ x: Math.round((1200 - BOARD_W * 0.85) / 2), y: 0, zoom: 0.85 });
  });

  it('in a narrow window it stays readable and keeps the lesson card on screen', () => {
    const narrow = fitView(708);
    expect(narrow.zoom).toBe(0.85);
    expect(narrow.x + 836 * narrow.zoom).toBeLessThanOrEqual(708); // the card's right edge
    expect(narrow.x + 20 * narrow.zoom).toBeGreaterThanOrEqual(8); // and the lesson path's left edge
    const tiny = fitView(400);
    expect(tiny.zoom).toBe(0.85);
    expect(Math.round(tiny.x + 576 * tiny.zoom)).toBe(200); // the card centred
  });
});

describe('starting and writing a lesson', () => {
  it('a lesson being written can be stopped', () => {
    const stop = vi.fn();
    wrap(<StatusCard busy title="Your local model is planning this lesson" body="0:42 so far." secondary={{ label: 'Stop', run: stop }} />);
    fireEvent.click(screen.getByRole('button', { name: 'Stop' }));
    expect(stop).toHaveBeenCalled();
  });

  it('the start card says which topics are drawn, and how to fix a cloud model', () => {
    const onManageModels = vi.fn();
    wrap(<StartLessonCard builtIn={[]} busy={false} error={null} onStart={vi.fn()} needsLocalModel onManageModels={onManageModels} />);
    expect(screen.getByText(/Computed step by step, so every state is right: AVL trees/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Choose a local model' }));
    expect(onManageModels).toHaveBeenCalled();
  });
});

describe('source excerpt', () => {
  const material = [{ asset_id: 'as_41', page: 309, unit: 'page', name: 'Algorithms.pdf', text: 'The balance is the left height minus the right height.' }];

  it('keeps the document a quote came from, so the learner can open it', () => {
    const c = citationOf(material as never, { asset_id: 'as_41', page: 309, quote: 'left height minus the right height' } as never);
    expect(c.assetId).toBe('as_41');
    expect(c.name).toBe('Algorithms.pdf');
    expect(c.where).toBe('p.309');
  });

  it('opens the document it quotes, and says which one', () => {
    const onOpen = vi.fn();
    wrap(<SourceExcerpt quote="left height" assetId="as_41" name="Algorithms.pdf" where="p.309" context={null} onOpen={onOpen} />);
    fireEvent.click(screen.getByRole('button', { name: 'Open Algorithms.pdf (p.309)' }));
    expect(onOpen).toHaveBeenCalledWith('as_41', 'Algorithms.pdf');
  });

  it('offers no open action where there is no handler or no document name', () => {
    wrap(<SourceExcerpt quote="x" assetId="as_41" name={null} where="p.1" context={null} onOpen={vi.fn()} />);
    expect(screen.queryByRole('button', { name: /Open/ })).toBeNull();
  });
});
