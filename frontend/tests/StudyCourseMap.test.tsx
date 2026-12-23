/* A course laid out from its material: what's next, the chapters, and the two
 * things only the student can say about a topic. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { StudyCourseMap, paceLabel, whereLabel } from '../src/app/views/study/StudyCourseMap';
import { StudyCoursePage, StudyHome } from '../src/app/views/study/StudyHome';
import type { CourseMap, CourseTopic, LessonSummary, StudyCourse } from '../src/lib/crs';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

const topic = (title: string, group: string, over: Partial<CourseTopic> = {}): CourseTopic => ({
  key: title.toLowerCase(), title, group, ask: title, extra: false, state: 'new', lesson_id: null, missed: 0,
  places: [{ asset_id: 'a', name: 'book.pdf', unit: 'page', first: 4, last: 9 }], ...over,
});
const map = (over: Partial<CourseMap> = {}): CourseMap => {
  const topics = [
    topic('Arrays', 'Lists', { state: 'done', lesson_id: 'ls_1' }), topic('Linked lists', 'Lists'), topic('Queues', 'Lists', { state: 'skipped' }),
    topic('Heaps', 'Trees'), topic('AVL trees', 'Trees', { state: 'started', lesson_id: 'ls_2', missed: 2 }),
  ];
  return { topics, next: 'linked lists', total: 4, done: 1, other_lessons: [], reading: 0, asks_model: false, pace: null, ...over };
};
const show = (m: CourseMap | null, props = {}) => {
  const on = { onTopic: vi.fn(), onMark: vi.fn() };
  wrap(<StudyCourseMap map={m} courseName="CS 201" {...on} {...props} />);
  return on;
};

describe('the course map', () => {
  it('leads with the next topic, where it is, and one button for it', () => {
    const on = show(map());
    expect(screen.getByText('1 of 4 done')).toBeInTheDocument();
    expect(screen.getByText('Lists · pages 4–9 of book.pdf')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Start this lesson' }));
    expect(on.onTopic).toHaveBeenCalledWith(expect.objectContaining({ title: 'Linked lists' }));
    fireEvent.click(screen.getByRole('button', { name: 'I know this already' }));
    expect(on.onMark).toHaveBeenCalledWith(['linked lists'], 'known');
  });

  it('says when the next lesson is there already, and starts it as any other', () => {
    const m = map();
    const topics = m.topics.map((t) => (t.key === 'linked lists' ? { ...t, ahead: 'ready' as const, lesson_id: 'ls_9' } : t.key === 'heaps' ? { ...t, ahead: 'writing' as const, lesson_id: 'ls_8' } : t));
    const on = show({ ...m, topics });
    expect(screen.getByText('Lists · pages 4–9 of book.pdf · Ready to read')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^Trees/ }));
    expect(screen.getByText('Getting it ready for you · pages 4–9')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Start this lesson' }));
    expect(on.onTopic).toHaveBeenCalledWith(expect.objectContaining({ lesson_id: 'ls_9' }));
  });

  it('opens the chapter that comes next and leaves the others closed until asked', () => {
    show(map());
    const lists = screen.getByRole('button', { name: /^Lists/ });
    const trees = screen.getByRole('button', { name: /^Trees/ });
    expect(lists).toHaveAttribute('aria-expanded', 'true');
    expect(lists).toHaveTextContent('1 of 2');        // the skipped one isn't counted
    expect(trees).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Heaps')).toBeNull();
    fireEvent.click(trees);
    expect(screen.getByText('Started · 2 to put right · pages 4–9')).toBeInTheDocument();
    fireEvent.click(lists);
    expect(screen.queryByText('Arrays')).toBeNull();
  });

  it('a topic opens; one known or not in the course can be said to be, one by one or a chapter at a time, and put back', () => {
    const on = show(map());
    fireEvent.click(screen.getByRole('button', { name: /^Arrays/ }));
    expect(on.onTopic).toHaveBeenLastCalledWith(expect.objectContaining({ lesson_id: 'ls_1' }));
    fireEvent.click(screen.getByRole('button', { name: 'Linked lists is not in my course' }));
    expect(on.onMark).toHaveBeenLastCalledWith(['linked lists'], 'skipped');
    fireEvent.click(screen.getByRole('button', { name: 'Put Queues back' }));
    expect(on.onMark).toHaveBeenLastCalledWith(['queues'], null);
    // One left in it: nothing to say about the whole chapter.
    expect(screen.queryByRole('button', { name: 'I know all of this' })).toBeNull();
  });

  it('a whole chapter at once, but never what has been begun', () => {
    const on = show(map({ topics: [topic('Heaps', 'Trees'), topic('Tries', 'Trees'), topic('AVL', 'Trees', { state: 'started' })], next: 'avl' }));
    expect(screen.getByRole('button', { name: 'Carry on' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'I know all of this' }));
    expect(on.onMark).toHaveBeenLastCalledWith(['heaps', 'tries'], 'known');
  });

  it('what only the textbook has waits behind a button, out of the way', () => {
    show(map({ topics: [...map().topics, topic('Tries', 'Extras', { extra: true })] }));
    expect(screen.queryByText('Tries')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: '1 more topics in the textbook' }));
    expect(screen.getByText('Tries')).toBeInTheDocument();
  });

  it('says when it is reading, when it needs a model, when it is finished, and nothing when there is nothing', () => {
    const empty = { topics: [], next: null, total: 0, done: 0 };
    show(map({ ...empty, reading: 1 }));
    expect(screen.getByRole('status')).toHaveTextContent('Laying out your course');
    show(map({ ...empty, asks_model: true }));
    expect(screen.getByText('No topics found yet')).toBeInTheDocument();
    show(map({ topics: [topic('Arrays', 'Lists', { state: 'done' })], next: null, total: 1, done: 1 }));
    expect(screen.getByText('You’ve been through all of it')).toBeInTheDocument();
    const { container } = wrap(<StudyCourseMap map={map(empty)} courseName="CS 201" onTopic={vi.fn()} onMark={vi.fn()} />);
    expect(container.querySelector('[aria-label="Course map"]')).toBeNull();
  });

  it('says the pace in the unit it is planned in', () => {
    expect(paceLabel({ days: 33, left: 46, a_day: 1.53 })).toBe('about 2 lessons a day until the exam');
    expect(paceLabel({ days: 60, left: 10, a_day: 0.18 })).toBe('about 2 lessons a week until the exam');
    expect(paceLabel({ days: 90, left: 1, a_day: 0.01 })).toBe('about 1 lesson a week until the exam');
    expect(paceLabel({ days: 1, left: 9, a_day: 9 })).toBeNull();
    expect(paceLabel(null)).toBeNull();
    expect(whereLabel(topic('x', 'y', { places: [{ asset_id: 'a', name: 'n', unit: 'slide', first: 7, last: 7 }] }))).toBe('slide 7');
  });
});

const course: StudyCourse = {
  id: 'crs_1', name: 'Data structures', code: 'CS 201', subject: 'computer_science', subject_label: 'Computer science', exam_at: null, documents: 1,
  created_at: 1, updated_at: 1,
};
const lesson = (over: Partial<LessonSummary>): LessonSummary => ({
  id: 'ls_1', title: 'Arrays', topic: 'Arrays', depth: 'beginner', style: 'clean', status: 'ready', current_step: 8, beats: 9, reason: null, engine: null,
  minutes_left: 3, predictions: 0, answered: 0, right: 0, missed_steps: [], waiting_at_prediction: false, course_id: 'crs_1', created_at: 1, updated_at: 1, ...over,
});

describe('where the map shows', () => {
  const page = {
    course, onOpen: vi.fn(), onNewLesson: vi.fn(), onEdit: vi.fn(), onDelete: vi.fn(), onAddMaterial: vi.fn(), onRemoveMaterial: vi.fn(), onTopic: vi.fn(), onMark: vi.fn(),
    material: [{ asset_id: 'a', name: 'book.pdf', kind: 'pdf', unit: 'page' as const, state: 'ready' as const, pages: 90, added_at: 1 }],
  };

  it('on the course page, with only the lessons it doesn’t hold listed below it', () => {
    wrap(<StudyCoursePage {...page} rows={[lesson({}), lesson({ id: 'ls_9', title: 'Something else' })]} map={map({ other_lessons: ['ls_9'] })} />);
    const others = screen.getByRole('region', { name: 'Lessons in this course' });
    expect(within(others).getByRole('heading', { name: 'Other lessons' })).toBeInTheDocument();
    expect(within(others).getByText('Something else')).toBeInTheDocument();
    expect(within(others).queryByText('Arrays')).toBeNull();
  });

  it('not on a course without material, which offers a lesson as before', () => {
    wrap(<StudyCoursePage {...page} rows={[]} material={[]} map={map({ topics: [], next: null })} />);
    expect(screen.queryByRole('region', { name: 'Course map' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Start a lesson in this course' })).toBeInTheDocument();
  });

  it('on the home: the nearest exam’s next lesson first, the other courses’ after it', () => {
    const next = (title: string, days: number | null) => ({
      total: 46, done: 0, next: topic(title, 'Lists'), pace: days === null ? null : { days, left: 46, a_day: 1 },
    });
    const onTopic = vi.fn();
    const home = { recentAnswers: [], continueDetail: null, onOpen: vi.fn(), onNew: vi.fn(), onOpenCourse: vi.fn(), onNewCourse: vi.fn(), onTopic };
    const courses = [
      { ...course, id: 'later', code: 'ML 101', map: next('Linear regression', null) }, { ...course, id: 'soon', map: next('Arrays', 9) },
      { ...course, id: 'begun', code: 'PH 1', map: { ...next('Waves', 2), next: topic('Waves', 'x', { state: 'started' }) } },
    ];
    const view = wrap(<StudyHome {...home} rows={[]} courses={courses} />);
    const lead = screen.getByRole('region', { name: 'Next lesson' });
    expect(lead).toHaveTextContent('Next in CS 201');
    expect(lead).toHaveTextContent('The first of 46.');
    fireEvent.click(within(lead).getByRole('button', { name: 'Start this lesson' }));
    expect(onTopic).toHaveBeenCalledWith('soon', expect.objectContaining({ title: 'Arrays' }));
    const upNext = screen.getByRole('region', { name: 'Up next' });
    expect(within(upNext).getByText('Linear regression')).toBeInTheDocument();
    expect(within(upNext).queryByText('Waves')).toBeNull();     // begun, so it is with the unfinished lessons
    expect(screen.getAllByText('0 of 46 done · 1 document')).toHaveLength(3);
    // With a lesson open, that comes first and the courses follow.
    view.rerender(<PrimnoxFluentProvider><StudyHome {...home} rows={[lesson({ current_step: 2 })]} courses={courses} /></PrimnoxFluentProvider>);
    expect(screen.getByRole('region', { name: 'Continue' })).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Next lesson' })).toBeNull();
  });
});
