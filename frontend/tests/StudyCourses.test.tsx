/* Courses in Study: the home's course cards, a course's own page, the form
 * that makes one, and starting a lesson inside a course. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { StudyCoursePage, StudyHome, examLabel } from '../src/app/views/study/StudyHome';
import { StudyCourseForm } from '../src/app/views/study/StudyCourseForm';
import { StartLessonCard } from '../src/app/views/study/StudyCards';
import type { LessonSummary, ReviewCourse, ReviewOverview, StudyCourse } from '../src/lib/crs';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);
const DAY = 86400000;

const lesson = (over: Partial<LessonSummary>): LessonSummary => ({
  id: 'ls_1', title: 'AVL rotations', topic: 'AVL rotations', depth: 'beginner', style: 'clean', status: 'ready',
  current_step: 0, beats: 4, reason: null, engine: 'avl', minutes_left: 3, predictions: 2, answered: 0, right: 0,
  missed_steps: [], waiting_at_prediction: false, course_id: null, created_at: 1, updated_at: 1, ...over,
});
const course = (over: Partial<StudyCourse>): StudyCourse => ({
  id: 'crs_1', name: 'Discrete maths', code: 'MA 204', subject: 'maths', subject_label: 'Maths',
  exam_at: null, created_at: 1, updated_at: 1, ...over,
});
const home = { recentAnswers: [], continueDetail: null, onOpen: vi.fn(), onNew: vi.fn() };
const noMaterial = { material: [], onAddMaterial: vi.fn(), onRemoveMaterial: vi.fn() };

describe('courses', () => {
  it('counts down to the exam in whole days', () => {
    const now = new Date(2026, 9, 21, 15, 0).getTime();
    expect(examLabel(new Date(2026, 10, 2, 9, 0).getTime(), now)).toBe('Exam in 12 days');
    expect(examLabel(new Date(2026, 9, 22, 9, 0).getTime(), now)).toBe('Exam tomorrow');
    expect(examLabel(new Date(2026, 9, 21, 9, 0).getTime(), now)).toBe('Exam today');
    expect(examLabel(new Date(2026, 9, 3).getTime(), now)).toMatch(/^Exam was /);
    expect(examLabel(null, now)).toBe('');
  });

  it('the home invites a first course, then shows each with its lessons and exam', () => {
    const onNewCourse = vi.fn();
    const { rerender } = wrap(<StudyHome {...home} rows={[lesson({})]} courses={[]} onNewCourse={onNewCourse} />);
    fireEvent.click(screen.getByRole('button', { name: /Add a course/ }));
    expect(onNewCourse).toHaveBeenCalled();

    const onOpenCourse = vi.fn();
    const rows = [lesson({ id: 'a', course_id: 'crs_1', current_step: 3 }), lesson({ id: 'b', course_id: 'crs_1' }), lesson({ id: 'c' })];
    rerender(
      <PrimnoxFluentProvider>
        <StudyHome {...home} rows={rows} courses={[course({ exam_at: Date.now() + 5 * DAY })]}
          onNewCourse={onNewCourse} onOpenCourse={onOpenCourse} />
      </PrimnoxFluentProvider>,
    );
    const section = screen.getByRole('region', { name: 'Your courses' });
    const card = within(section).getByRole('button', { name: /Discrete maths/ });
    expect(card).toHaveTextContent('MA 204');
    expect(card).toHaveTextContent('2 lessons · 63% through'); // (100 + 25) / 2
    expect(card).toHaveTextContent(/Exam in [45] days/);
    fireEvent.click(card);
    expect(onOpenCourse).toHaveBeenCalledWith('crs_1');
    // A lesson in a course says so on its own card.
    expect(within(screen.getByRole('region', { name: 'Your lessons' })).getAllByText(/^MA 204 · AVL tree/)).toHaveLength(2);
  });

  it('a course page lists its lessons, starts one in it, and asks before deleting', () => {
    const onNewLesson = vi.fn();
    const onDelete = vi.fn();
    wrap(<StudyCoursePage course={course({})} rows={[lesson({ course_id: 'crs_1' })]} onOpen={vi.fn()}
      onNewLesson={onNewLesson} onEdit={vi.fn()} onDelete={onDelete} {...noMaterial} />);
    expect(screen.getByRole('heading', { name: 'Discrete maths' })).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Lessons in this course' })).getByText('AVL rotations')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Start a lesson in this course' }));
    expect(onNewLesson).toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Delete course' }));
    expect(onDelete).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Delete it; keep the lessons' }));
    expect(onDelete).toHaveBeenCalled();
  });

  it('an empty course says what starting a lesson in it does', () => {
    wrap(<StudyCoursePage course={course({})} rows={[]} onOpen={vi.fn()} onNewLesson={vi.fn()} onEdit={vi.fn()} onDelete={vi.fn()} {...noMaterial} />);
    expect(screen.getByText(/plans it for MA 204, with examples from maths/)).toBeInTheDocument();
  });

  it('the form makes a course with its subject and exam day', async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();
    wrap(<StudyCourseForm open course={null} subjects={[{ key: 'other', label: 'Other' }, { key: 'maths', label: 'Maths' }]}
      onSave={onSave} onClose={onClose} />);
    expect(screen.getByRole('button', { name: 'Create course' })).toBeDisabled();
    fireEvent.change(screen.getByRole('textbox', { name: /Name/ }), { target: { value: 'Discrete maths' } });
    fireEvent.change(screen.getByRole('textbox', { name: /Code/ }), { target: { value: 'MA 204' } });
    fireEvent.change(screen.getByRole('combobox', { name: /Subject/ }), { target: { value: 'maths' } });
    fireEvent.change(screen.getByLabelText(/Exam date/), { target: { value: '2031-11-02' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create course' }));
    await waitFor(() => expect(onSave).toHaveBeenCalledWith({
      name: 'Discrete maths', code: 'MA 204', subject: 'maths', exam_at: new Date(2031, 10, 2).getTime(),
    }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
  });

  it('a lesson can be started in a course from the start card', () => {
    const onCourse = vi.fn();
    wrap(<StartLessonCard builtIn={[]} busy={false} error={null} onStart={vi.fn()} courses={[course({})]} courseId={null} onCourse={onCourse} />);
    fireEvent.change(screen.getByRole('combobox', { name: /Course/ }), { target: { value: 'crs_1' } });
    expect(onCourse).toHaveBeenCalledWith('crs_1');
  });

  it('a diagram or sequence lesson says so above its title, not its title again', () => {
    wrap(<StudyHome {...home} rows={[lesson({ id: 'd', engine: 'diagram', title: 'How photosynthesis works' }),
      lesson({ id: 's', engine: 'sequence', title: 'The TCP handshake' })]} />);
    const grid = screen.getByRole('region', { name: 'Your lessons' });
    expect(within(grid).getByText(/^Diagram · /)).toBeInTheDocument();
    expect(within(grid).getByText(/^Sequence · /)).toBeInTheDocument();
  });

  it('a course card counts the documents its lessons can quote', () => {
    wrap(<StudyHome {...home} rows={[]} courses={[course({ documents: 3 })]} onNewCourse={vi.fn()} />);
    expect(within(screen.getByRole('region', { name: 'Your courses' })).getByText(/No lessons yet · 3 documents/)).toBeInTheDocument();
  });
});

describe('how ready a course is', () => {
  const ready = (over: Partial<ReviewCourse> = {}): ReviewCourse => ({ course_id: 'crs_1', cards: 8, due: 0, asked: 8, exam_days: 12, ready: 0.62, ...over });
  const page = (r: ReviewCourse | null, onReview = vi.fn()) => {
    wrap(<StudyCoursePage course={course({ exam_at: Date.now() + 12 * DAY })} rows={[]} onOpen={vi.fn()} onNewLesson={vi.fn()} onEdit={vi.fn()} onDelete={vi.fn()}
      {...noMaterial} ready={r} onReview={onReview} />);
    return onReview;
  };

  it('with an exam: what would be right on the day, and practice for it', () => {
    const onReview = page(ready());
    const card = screen.getByRole('region', { name: 'Ready for the exam' });
    expect(within(card).getByRole('img', { name: 'You would remember about 62 percent on exam day' })).toBeInTheDocument();
    fireEvent.click(within(card).getByRole('button', { name: 'Practise for the exam' }));
    expect(onReview).toHaveBeenCalledWith(true);
  });

  it('what is due comes first', () => {
    const onReview = page(ready({ due: 3, asked: 5 }));
    expect(screen.getByText(/3 of 8 questions are still to come\./)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Review 3 due' }));
    expect(onReview).toHaveBeenCalledWith(false);
  });

  it('without an exam it is about today, and before any lesson is finished it says what to do', () => {
    page(ready({ exam_days: null }));
    expect(screen.getByRole('region', { name: 'What has stuck' })).toHaveTextContent('About what you’d get right today, from 8 questions.');
    page(null);
    expect(screen.getAllByRole('region', { name: 'What has stuck' })[1]).toHaveTextContent('Finish a lesson in this course');
  });

  it('the course card on the home carries it once something has been asked', () => {
    const show = (r: ReviewCourse) => wrap(<StudyHome {...home} rows={[lesson({})]} courses={[course({ exam_at: Date.now() + 12 * DAY })]} onNewCourse={vi.fn()} onOpenCourse={vi.fn()}
      review={{ courses: [r] } as unknown as ReviewOverview} />);
    const first = show(ready());
    expect(screen.getByRole('button', { name: /Discrete maths/ })).toHaveTextContent('62% ready');
    first.unmount();
    show(ready({ asked: 0, ready: 0 }));
    expect(screen.getByRole('button', { name: /Discrete maths/ })).not.toHaveTextContent('% ready');
  });
});
