/* Ready-made slides and artboards. Colours are the theme's words (ink, accent…), so a deck changes
 * its whole look by changing its theme. */
import { newId, readCanvas, svgOf, textBox, touches, writeCanvas, type CanvasFile, type Item } from './canvas';

export const SLIDE: [number, number] = [1280, 720];
/** A board, slides or a design as it is opened. Slides have a size, whether or not whoever wrote them said so. */
export function openCanvas(kind: string, text: string): CanvasFile {
  const f = readCanvas(text);
  if (kind === 'board') return { v: 1, pages: f.pages };
  return kind === 'slides' ? { theme: 'Paper', ...f, size: f.size ?? SLIDE } : { v: 1, theme: f.theme ?? 'Paper', pages: f.pages };
}
type Part = Partial<Item> & Pick<Item, 'k' | 'x' | 'y' | 'w'>;
const part = (p: Part): Item => {
  const it = { id: newId(), h: 40, ...p } as Item;
  return it.k === 'text' && p.h === undefined ? { ...it, h: textBox(it).h } : it;
};
export const LAYOUTS: { name: string; make: () => Item[] }[] = [
  { name: 'Title', make: () => [part({ k: 'rect', x: 96, y: 250, w: 72, h: 8, c: 'accent', s: 'none', rd: 4 }), part({ k: 'text', x: 92, y: 284, w: 1000, t: 'Presentation title', fs: 72, b: 1 }), part({ k: 'text', x: 96, y: 394, w: 900, t: 'A one-line subtitle for the presentation.', fs: 28, ink: 'soft' })] },
  { name: 'Bullets', make: () => [part({ k: 'text', x: 92, y: 72, w: 1090, t: 'Key points', fs: 48, b: 1 }), part({ k: 'text', x: 96, y: 184, w: 1080, t: '• First point\n• Second point\n• Third point', fs: 32 })] },
  { name: 'Image + caption', make: () => [part({ k: 'image', x: 240, y: 72, w: 800, h: 480, rd: 12 }), part({ k: 'text', x: 240, y: 580, w: 800, t: 'Caption for the image', fs: 24, ink: 'soft', a: 'c' })] },
  { name: 'Blank', make: () => [] },
  { name: 'Section', make: () => [part({ k: 'rect', x: 0, y: 0, w: 1280, h: 720, c: 'accent', s: 'none', rd: 0, lock: 1 }), part({ k: 'text', x: 92, y: 300, w: 1090, t: 'Section title', fs: 64, b: 1, ink: 'bg' })] },
  { name: 'Two columns', make: () => [part({ k: 'text', x: 92, y: 72, w: 1090, t: 'Compare two things', fs: 48, b: 1 }), ...[92, 656].flatMap((x, i) => [part({ k: 'text', x, y: 192, w: 530, t: i ? 'After' : 'Before', fs: 28, b: 1, ink: 'accent' }), part({ k: 'text', x, y: 244, w: 530, t: '• One thing\n• Another thing', fs: 26 })])] },
  { name: 'Big number', make: () => [part({ k: 'text', x: 92, y: 196, w: 1090, t: '42%', fs: 200, b: 1, ink: 'accent' }), part({ k: 'text', x: 100, y: 470, w: 900, t: 'What the number means, in one line.', fs: 30, ink: 'soft' })] },
  { name: 'Quote', make: () => [part({ k: 'text', x: 160, y: 230, w: 960, t: '“Something worth repeating.”', fs: 54, font: 'serif', i: 1, a: 'c' }), part({ k: 'text', x: 160, y: 420, w: 960, t: 'Who said it', fs: 24, ink: 'soft', a: 'c' })] },
];
export const blankSlides = () => writeCanvas({ v: 1, size: SLIDE, theme: 'Paper', pages: [{ id: newId(), name: 'Slide 1', items: [] }] });

export const ARTBOARDS: { name: string; w: number; h: number; make: (x: number, y: number) => Item[] }[] = [
  { name: 'Desktop', w: 1440, h: 900, make: (x, y) => [part({ k: 'text', x: x + 120, y: y + 320, w: 900, t: 'Heading', fs: 88, b: 1 }), part({ k: 'text', x: x + 124, y: y + 450, w: 640, t: 'One line that says what this is for.', fs: 26, ink: 'soft' }), part({ k: 'rect', x: x + 124, y: y + 520, w: 190, h: 60, t: 'Start', c: 'ink', s: 'none', rd: 12, fs: 20, b: 1 })] },
  { name: 'Phone', w: 390, h: 844, make: (x, y) => [part({ k: 'text', x: x + 24, y: y + 560, w: 340, t: 'Heading', fs: 44, b: 1 }), part({ k: 'text', x: x + 24, y: y + 626, w: 340, t: 'One line that says what this is for.', fs: 17, ink: 'soft' }), part({ k: 'rect', x: x + 24, y: y + 724, w: 342, h: 56, t: 'Continue', c: 'ink', s: 'none', rd: 14, fs: 17, b: 1 })] },
  { name: 'Square', w: 1080, h: 1080, make: (x, y) => [part({ k: 'text', x: x + 80, y: y + 800, w: 900, t: 'Heading', fs: 110, b: 1 }), part({ k: 'text', x: x + 86, y: y + 950, w: 800, t: 'A line underneath', fs: 34, ink: 'soft' })] },
  { name: 'Letter', w: 816, h: 1056, make: (x, y) => [part({ k: 'text', x: x + 96, y: y + 96, w: 620, t: 'Heading', fs: 44, b: 1 }), part({ k: 'text', x: x + 96, y: y + 176, w: 620, t: 'The first paragraph goes here. Change these words to your own, or delete them and start with something else.', fs: 17 })] },
];
export const artboardItems = (a: (typeof ARTBOARDS)[number], x: number, y: number, name = a.name): Item[] => [{ id: newId(), k: 'frame', x, y, w: a.w, h: a.h, t: name }, ...a.make(x, y)];

/** Each artboard on a page as a page of its own, cut to its size. */
export function artboards(f: CanvasFile, at: number): { name: string; file: CanvasFile }[] {
  const items = f.pages[at]?.items ?? [];
  return items.filter((i) => i.k === 'frame' && !i.hide).map((a) => ({
    name: a.t || 'Artboard',
    file: {
      v: 1, size: [a.w, a.h], theme: f.theme ?? 'Paper',
      pages: [{
        id: a.id, name: a.t ?? '', ...(a.c ? { bg: a.c } : {}),
        items: items.filter((i) => i.k !== 'frame' && (i.k === 'line' || touches(a, { x: i.x + i.w / 2, y: i.y + i.h / 2, w: 0, h: 0 }))).map((i) => ({ ...i, x: i.x - a.x, y: i.y - a.y })),
      }],
    },
  }));
}
/** What is shown one after another when it is presented. */
export function showing(f: CanvasFile, at: number): { name: string; svg: string; notes?: string }[] {
  if (f.size) return f.pages.map((p, i) => ({ name: p.name, svg: svgOf(f, i), notes: p.notes }));
  const boards = artboards(f, at);
  return boards.length ? boards.map((b) => ({ name: b.name, svg: svgOf(b.file, 0) })) : [{ name: '', svg: svgOf(f, at) }];
}
