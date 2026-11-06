/* A course's material in Study: the documents on a course's page, adding
 * them from the Library, and a lesson's citations saying which document and
 * page each came from. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider, type StudyLesson } from '@primnox/ui';
import { StudyCoursePage } from '../src/app/views/study/StudyHome';
import { StudyMaterialPicker } from '../src/app/views/study/StudyMaterialPicker';
import { SourceExcerpt, citationOf, excerptAround } from '../src/app/views/study/StudyCards';
import { TextLesson } from '../src/app/views/study/StudyBars';
import type { AssetRow, CourseSource, StudyCourse } from '../src/lib/crs';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

const course: StudyCourse = {
  id: 'crs_1', name: 'Data structures', code: 'CS 201', subject: 'computer_science',
  subject_label: 'Computer science', exam_at: null, created_at: 1, updated_at: 1,
};
const source = (over: Partial<CourseSource>): CourseSource => ({
  asset_id: 'asset_1', name: 'Weiss - Data Structures.pdf', kind: 'pdf', unit: 'page', state: 'ready',
  pages: 214, added_at: 1, ...over,
});
const page = { coursePage: { course, rows: [], onOpen: vi.fn(), onNewLesson: vi.fn(), onEdit: vi.fn(), onDelete: vi.fn() } };

describe('course material', () => {
  it('a course page lists its documents with where each one is up to', () => {
    const onRemoveMaterial = vi.fn();
    const onAddMaterial = vi.fn();
    wrap(<StudyCoursePage {...page.coursePage} onAddMaterial={onAddMaterial} onRemoveMaterial={onRemoveMaterial} material={[
      source({}),
      source({ asset_id: 'asset_2', name: 'Week 3.pptx', kind: 'pptx', unit: 'slide', state: 'reading', pages: 0 }),
      source({ asset_id: 'asset_3', name: 'Scanned notes.pdf', state: 'no_text', pages: 12 }),
      source({ asset_id: 'asset_4', name: 'Syllabus.docx', kind: 'docx', unit: 'part', state: 'waiting', pages: 0 }),
    ]} />);
    const card = screen.getByRole('region', { name: 'Course material' });
    expect(within(card).getByText('Weiss - Data Structures.pdf')).toBeInTheDocument();
    expect(within(card).getByText('214 pages')).toBeInTheDocument();
    expect(within(card).getByText(/Reading its slides/)).toBeInTheDocument();
    expect(within(card).getByText(/No text to quote/)).toBeInTheDocument();
    expect(within(card).getByText(/Library is still reading it/)).toBeInTheDocument();
    fireEvent.click(within(card).getByRole('button', { name: 'Remove Week 3.pptx from this course' }));
    expect(onRemoveMaterial).toHaveBeenCalledWith('asset_2');
    fireEvent.click(within(card).getByRole('button', { name: 'Add from Library' }));
    expect(onAddMaterial).toHaveBeenCalled();
  });

  it('a course with no material says what adding some does', () => {
    wrap(<StudyCoursePage {...page.coursePage} material={[]} onAddMaterial={vi.fn()} onRemoveMaterial={vi.fn()} />);
    expect(within(screen.getByRole('region', { name: 'Course material' }))
      .getByText(/Lessons you start in this course quote them/)).toBeInTheDocument();
  });

  it('the picker offers Library documents a lesson can quote, filters them, and adds one', async () => {
    const library: AssetRow[] = [
      { id: 'asset_1', kind: 'pdf', source: 'upload', original_name: 'Weiss - Data Structures.pdf', bytes: 9e6, status: 'ready', created_at: 1 },
      { id: 'asset_2', kind: 'pdf', source: 'upload', original_name: 'Lecture 5 - AVL trees.pdf', bytes: 2e6, status: 'ready', created_at: 2 },
      { id: 'asset_3', kind: 'image', source: 'screenshot', original_name: 'screen.png', bytes: 1e5, status: 'ready', created_at: 3 },
      { id: 'asset_4', kind: 'docx', source: 'upload', original_name: 'Syllabus.docx', bytes: 3e4, status: 'ready', created_at: 4 },
    ];
    const onAdd = vi.fn().mockResolvedValue(undefined);
    wrap(<StudyMaterialPicker open attached={['asset_1']} load={() => Promise.resolve(library)} onAdd={onAdd}
      onUpload={vi.fn()} onClose={vi.fn()} />);
    const list = await screen.findByRole('list', { name: 'Documents in your Library' });
    expect(within(list).getByText('Lecture 5 - AVL trees.pdf')).toBeInTheDocument();
    expect(within(list).getByText('Syllabus.docx')).toBeInTheDocument();
    expect(within(list).queryByText('screen.png')).toBeNull(); // nothing to quote in a picture
    expect(within(list).getByText('Weiss - Data Structures.pdf').closest('li')).toHaveTextContent('In this course');
    fireEvent.change(screen.getByRole('searchbox', { name: 'Find a document' }), { target: { value: 'avl' } });
    expect(within(list).queryByText('Syllabus.docx')).toBeNull();
    fireEvent.click(within(list).getByRole('button', { name: 'Add Lecture 5 - AVL trees.pdf' }));
    await waitFor(() => expect(onAdd).toHaveBeenCalledWith('asset_2'));
  });

  it('the picker uploads a file straight into the course', async () => {
    const onUpload = vi.fn().mockResolvedValue(undefined);
    wrap(<StudyMaterialPicker open attached={[]} load={() => Promise.resolve([])} onAdd={vi.fn()} onUpload={onUpload} onClose={vi.fn()} />);
    expect(await screen.findByText(/no documents yet/)).toBeInTheDocument();
    const file = new File(['%PDF'], 'Textbook.pdf', { type: 'application/pdf' });
    fireEvent.change(screen.getByLabelText('Upload a file'), { target: { files: [file] } });
    await waitFor(() => expect(onUpload).toHaveBeenCalledWith(file));
  });
});

describe('citations on a lesson', () => {
  const material: StudyLesson['material'] = [
    { asset_id: 'asset_1', page: 47, name: 'Weiss - Data Structures.pdf', unit: 'page',
      text: 'AVL trees. Every node stores a balance factor.\nA single rotation restores the balance of an AVL tree after an insert. Left and right rotations move one node up.' },
    { asset_id: 'asset_2', page: 4, name: 'Week 3.pptx', unit: 'slide', text: 'Rotations' },
  ];

  it('says which document and page a citation came from', () => {
    expect(citationOf(material, { asset_id: 'asset_1', page: 47, quote: 'x' })).toMatchObject({ name: 'Weiss - Data Structures.pdf', where: 'p.47' });
    expect(citationOf(material, { asset_id: 'asset_2', page: 4, quote: 'x' })).toMatchObject({ name: 'Week 3.pptx', where: 'slide 4' });
    // A lesson saved before it kept its material still shows the page.
    expect(citationOf(undefined, { asset_id: 'asset_9', page: 3, quote: 'x' })).toMatchObject({ name: null, where: 'p.3' });
  });

  it('marks the quote inside its page, whatever the line breaks and quote marks', () => {
    const [before, match, after] = excerptAround(material[0].text, 'a single rotation restores the balance of an AVL tree', 30) ?? [];
    expect(match).toBe('A single rotation restores the balance of an AVL tree');
    expect(before).toMatch(/^….*balance factor\. $/);
    expect(after).toMatch(/^ after an insert\..*…$/);
    expect(excerptAround('It’s “balanced” now', 'it\'s "balanced"')?.[1]).toBe('It’s “balanced”');
    expect(excerptAround(material[0].text, 'not on this page at all')).toBeNull();
  });

  it('the source card names the document and page, with the quote marked in context', () => {
    const cite = citationOf(material, { asset_id: 'asset_1', page: 47, quote: 'A single rotation restores the balance of an AVL tree' });
    wrap(<SourceExcerpt quote="A single rotation restores the balance of an AVL tree" {...cite} />);
    const card = screen.getByRole('article', { name: 'Source: Weiss - Data Structures.pdf, p.47' });
    expect(card).toHaveTextContent('Weiss - Data Structures.pdf');
    expect(card).toHaveTextContent('p.47');
    expect(card.querySelector('mark')).toHaveTextContent('A single rotation restores the balance of an AVL tree');
    expect(card).toHaveTextContent(/balance factor\./);
  });

  it('the text format cites each step it quotes', () => {
    const lesson: StudyLesson = {
      title: 'AVL rotations', level: 'beginner', engine: null, material,
      beats: [
        { index: 0, frames: [], duration_s: 4, step_offsets: [],
          beat: { say: 'Every node keeps a balance.', steps: null, predict: null, sources: [] } },
        { index: 1, frames: [], duration_s: 4, step_offsets: [],
          beat: { say: 'One rotation fixes it.', steps: null, predict: null,
                  sources: [{ asset_id: 'asset_1', page: 47, quote: 'A single rotation restores the balance' }] } },
      ],
    };
    wrap(<TextLesson lesson={lesson} step={0} onStep={vi.fn()} />);
    const [first, second] = screen.getAllByRole('button');
    expect(first).not.toHaveTextContent('Weiss');
    expect(second).toHaveTextContent('Weiss - Data Structures.pdf, p.47');
  });
});
