/* Freehand sketches: the cleaner (the same gate as the backend's sketch.py),
 * the stroke-by-stroke drawing, and the hand-written sample lesson playing in
 * the stage. The sample was built by scripts/study_suite/sample_sketch.py.
 */
import { describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider } from '../src/components/PrimnoxFluentProvider';
import {
  StudySketchShape, StudyStage, cleanSketch, cleanStroke, cleanText, planStrokes, sampleSketchLesson,
  strokePath, type StudyObject,
} from '../src';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);
const next = () => fireEvent.click(screen.getByRole('button', { name: 'Next step' }));
const prev = () => fireEvent.click(screen.getByRole('button', { name: 'Previous step' }));

const sketchObj = (over: Partial<StudyObject> = {}): StudyObject => ({
  id: 's1', shape: 'sketch', x: 0, y: 0, w: 160, h: 160, text: 'a house', kind: 'library',
  sketch: { strokes: ['M 10 90 L 10 40 L 50 10 L 90 40 L 90 90 Z', 'M 40 90 L 40 60 L 60 60 L 60 90'],
    words: [{ text: 'HOME', x: 50, y: 98, size: 'small' }] },
  ...over,
});
const svgOf = (o: StudyObject, props: Partial<Parameters<typeof StudySketchShape>[0]> = {}) =>
  render(<svg><StudySketchShape obj={o} style="whiteboard" highlighted={false} appearing={false} reduced={false} {...props} /></svg>);

describe('cleanStroke', () => {
  it('writes canonical absolute path data', () => {
    expect(cleanStroke('M20,80 L50,20 L80,80')).toBe('M 20 80 L 50 20 L 80 80');
    expect(cleanStroke('m 10 10 l 20 0 l 0 20 z')).toBe('M 10 10 L 30 10 L 30 30 Z');
    expect(cleanStroke('M 10 10 20 20 30 10')).toBe('M 10 10 L 20 20 L 30 10');
    expect(cleanStroke('M 10 10 Q 50 0 90 10 C 90 40 60 60 50 90 Z')).toBe('M 10 10 Q 50 0 90 10 C 90 40 60 60 50 90 Z');
  });

  it('clamps to the box, huge numbers included', () => {
    expect(cleanStroke('M -50 20 L 500 20')).toBe('M 0 20 L 100 20');
    expect(cleanStroke('M 10 10 L 99999999 10')).toBe('M 10 10 L 100 10');
    expect(cleanStroke('M 50 50 l 400 -400')).toBe('M 50 50 L 100 0');
  });

  it.each([
    '', '   ', 'M 10 10', 'L 1 1 L 2 2', 'M 10 10 L 20', 'M 10 10 A 5 5 0 0 1 30 30', 'M 10 10 H 50 V 50',
    'M 10 10 L 1e999 5', 'M 10 10 L NaN 5', 'M 10 10 L Infinity 5', '<script>alert(1)</script>',
    'M 10 10 L 20 20 </path><script>x</script>', 'M 10 10 L 20 20 url(javascript:alert(1))',
    'M 10 10 L 20 20 Z 5 5', 'Z', 'M 10 10 M', `M 10 10 L ${'9'.repeat(40)} 10`,
    `M 0 0 ${'L 1 1 '.repeat(200)}`,
  ])('drops %j', (bad) => {
    expect(cleanStroke(bad)).toBeNull();
  });

  it.each([null, undefined, 7, {}, [], ['M 1 1 L 2 2']])('drops a non-string %j', (bad) => {
    expect(cleanStroke(bad)).toBeNull();
  });

  it('is idempotent and uses only path characters', () => {
    const once = cleanStroke('m 10 10 q 20 -30 40 0 c 5 5 10 10 20 20 z')!;
    expect(cleanStroke(once)).toBe(once);
    expect(once).toMatch(/^[MLQCZ 0-9.]+$/);
  });

  it('caps points in one stroke', () => {
    const lines = (n: number) => `M 0 0 ${Array.from({ length: n }, (_, i) => `L ${i} ${i}`).join(' ')}`;
    expect(cleanStroke(lines(58))).not.toBeNull();
    expect(cleanStroke(lines(65))).toBeNull();
  });
});

describe('cleanSketch', () => {
  it('caps ten thousand strokes at forty', () => {
    const c = cleanSketch({ strokes: Array(10_000).fill('M 10 10 L 20 20'), words: [] });
    expect(c.strokes).toHaveLength(40);
  });

  it('caps total characters', () => {
    const long = `M 0 0 ${'L 5 5 '.repeat(90)}`;
    expect(cleanSketch({ strokes: Array(40).fill(long), words: [] }).strokes.length).toBeLessThan(40);
  });

  it('keeps the good strokes beside bad ones', () => {
    const c = cleanSketch({ strokes: ['M 10 10 L 20 20', '<script>', null, 5, 'M 30 30 L 40 40'], words: [] });
    expect(c.strokes).toHaveLength(2);
  });

  it.each([null, undefined, 5, 'M 1 1 L 2 2', { strokes: 'M 1 1 L 2 2', words: 'x' }, { strokes: {}, words: {} }])(
    'gives an empty sketch for %j', (junk) => {
      expect(cleanSketch(junk)).toEqual({ strokes: [], words: [] });
    });

  it('limits and tidies words: count, length, position, unicode, invisible characters', () => {
    const words = [
      ...Array.from({ length: 100 }, () => ({ text: 'x'.repeat(500), x: 1, y: 1 })),
    ];
    const many = cleanSketch({ strokes: [], words });
    expect(many.words).toHaveLength(8);
    expect(many.words.every((w) => w.text.length === 24)).toBe(true);

    const c = cleanSketch({ strokes: [], words: [
      { text: 'AH! ПОЯД 毒 \u{1F9EA}', x: 1e308, y: -9e9 },
      { text: 'a‮b​c\u0000d', x: NaN, y: Infinity },
      { text: '​​', x: 1, y: 1 },
      { text: '  two   words\n\tin  a line ', x: '7', y: true },
      { x: 1, y: 1 }, 'hi', null,
    ] });
    expect(c.words.map((w) => w.text)).toEqual(['AH! ПОЯД 毒 \u{1F9EA}', 'abcd', 'two words in a line']);
    expect(c.words.map((w) => [w.x, w.y])).toEqual([[100, 0], [50, 50], [50, 50]]);
  });

  it('cleanText never splits an astral character at the cap', () => {
    expect(cleanText('\u{1F9EA}'.repeat(30), 24)).toBe('\u{1F9EA}'.repeat(24));
  });
});

describe('stroke geometry and timing', () => {
  const clean = cleanSketch(sketchObj().sketch);

  it('clean strokes are exact; whiteboard strokes wobble, the same way every time', () => {
    const exact = planStrokes('s1', clean, 'clean');
    expect(exact.strokes[0].d).toBe('M 10 90 L 10 40 L 50 10 L 90 40 L 90 90 Z');
    const a = planStrokes('s1', clean, 'whiteboard');
    const b = planStrokes('s1', clean, 'whiteboard');
    expect(a).toEqual(b);
    expect(a.strokes[0].d).not.toBe(exact.strokes[0].d);
    expect(planStrokes('other', clean, 'whiteboard').strokes[0].d).not.toBe(a.strokes[0].d);
  });

  it('a wobbled stroke stays in the box and keeps its commands', () => {
    const d = strokePath(cleanSketch({ strokes: ['M 0 0 L 100 100 Q 0 100 100 0 Z'] }).strokes[0], 'whiteboard', 7);
    expect(d.replace(/[\d. ]/g, '')).toBe('MLQZ');
    for (const n of d.match(/[\d.]+/g)!) expect(Number(n)).toBeLessThanOrEqual(100);
  });

  it('strokes are drawn one after another, in order', () => {
    const { strokes, endMs } = planStrokes('s1', clean, 'whiteboard');
    expect(strokes[0].delayMs).toBe(0);
    expect(strokes[1].delayMs).toBeGreaterThanOrEqual(strokes[0].delayMs + strokes[0].durationMs);
    expect(endMs).toBeGreaterThan(strokes[1].delayMs);
  });

  it('is squeezed into the beat when there is little time, and never runs past seven seconds', () => {
    const many = cleanSketch({ strokes: Array(40).fill('M 0 0 L 100 100') });
    expect(planStrokes('s', many, 'clean', 1500).endMs).toBeLessThanOrEqual(1700);
    expect(planStrokes('s', many, 'clean', 60_000).endMs).toBeLessThanOrEqual(7200);
    expect(planStrokes('s', clean, 'clean', 60_000).endMs).toBeLessThan(3000);
  });
});

describe('StudySketchShape', () => {
  it('draws every stroke and word, positioned and scaled to its box', () => {
    const { container } = svgOf(sketchObj({ x: 40, y: 20 }));
    const g = container.querySelector('[data-object-id="s1"]') as SVGGElement;
    expect(g.getAttribute('data-shape')).toBe('sketch');
    expect(g.style.transform).toBe('translate(40px, 20px)');
    expect(container.querySelectorAll('path[data-stroke]')).toHaveLength(2);
    expect(container.querySelector('text[data-word="HOME"]')?.textContent).toBe('HOME');
    expect(container.querySelector('g[transform="scale(1.6)"]')).not.toBeNull();
  });

  it('animates each stroke in turn when it appears: dash-in with a delay per stroke', () => {
    const { container } = svgOf(sketchObj(), { appearing: true });
    const paths = [...container.querySelectorAll<SVGPathElement>('path[data-stroke]')];
    expect(paths.every((p) => p.getAttribute('pathLength') === '1')).toBe(true);
    expect(paths[0].style.animationDelay).toBe('0ms');
    expect(parseInt(paths[1].style.animationDelay)).toBeGreaterThan(0);
    expect(paths[0].style.animationDuration).toMatch(/ms$/);
    expect(container.querySelector('[data-object-id]')?.getAttribute('data-animate')).toBe('true');
  });

  it('shows the finished drawing at once when it is not appearing, or with reduced motion', () => {
    for (const props of [{ appearing: false }, { appearing: true, reduced: true }]) {
      const { container } = svgOf(sketchObj(), props);
      expect(container.querySelector('[data-object-id]')?.getAttribute('data-animate')).toBe('false');
      expect(container.querySelectorAll('path[data-stroke]')).toHaveLength(2);
      for (const p of container.querySelectorAll<SVGPathElement>('path[data-stroke]')) expect(p.style.animationDelay).toBe('');
      cleanup();
    }
  });

  it('draws the same picture each time (seeded) and a different style differently', () => {
    const d = (style: 'whiteboard' | 'clean') =>
      render(<svg><StudySketchShape obj={sketchObj()} style={style} highlighted={false} appearing={false} reduced /></svg>)
        .container.querySelector('path[data-stroke="0"]')!.getAttribute('d');
    expect(d('whiteboard')).toBe(d('whiteboard'));
    expect(d('whiteboard')).not.toBe(d('clean'));
    expect(d('clean')).toBe('M 10 90 L 10 40 L 50 10 L 90 40 L 90 90 Z');
  });

  it('puts hostile text in a text node, never in markup, and drops hostile strokes', () => {
    const evil = sketchObj({
      text: '<img src=x onerror=alert(1)>',
      sketch: { strokes: ['<script>alert(1)</script>', 'M 1 1 L 2 2" onload="alert(1)', 'M 10 10 L 90 90'],
        words: [{ text: '<script>alert(1)</script>', x: 50, y: 50 }, { text: '"><svg onload=alert(1)>', x: 50, y: 60 }] },
    });
    const { container } = svgOf(evil);
    expect(container.querySelectorAll('script, img, svg svg')).toHaveLength(0);
    expect(container.querySelectorAll('path[data-stroke]')).toHaveLength(1);
    for (const el of container.querySelectorAll('*')) {
      for (const a of el.getAttributeNames()) expect(a.startsWith('on')).toBe(false);
    }
    expect(container.querySelector('text')?.textContent).toBe('<script>alert(1)</script>'.slice(0, 24));
  });

  it('survives a sketch that is missing or garbage', () => {
    for (const sketch of [undefined, null, 5, 'x', { strokes: 3 }] as unknown[]) {
      const { container } = svgOf(sketchObj({ sketch: sketch as StudyObject['sketch'] }));
      expect(container.querySelectorAll('path[data-stroke]')).toHaveLength(0);
      cleanup();
    }
  });

  it('shrinks a long word to the box and lights up when highlighted', () => {
    const { container } = svgOf(sketchObj({ sketch: { strokes: [], words: [{ text: 'ALCOHOL GO BLOOD', x: 50, y: 50 }] } }),
      { highlighted: true });
    const size = parseFloat((container.querySelector('text') as SVGTextElement).style.fontSize);
    expect(size).toBeLessThan(12);
    expect(container.querySelector('[data-object-id]')?.getAttribute('data-highlighted')).toBe('true');
  });

  it('is pickable to ask about when the stage allows it, and described', () => {
    const onToggle = vi.fn();
    svgOf(sketchObj(), { onToggle });
    const btn = screen.getByRole('button', { name: 'Drawing: a house' });
    fireEvent.click(btn);
    expect(onToggle).toHaveBeenCalledWith('s1');
  });
});

describe('the hand-drawn sample lesson in the stage', () => {
  const sketches = (c: HTMLElement) => [...c.querySelectorAll('[data-shape="sketch"]')].map((e) => e.getAttribute('data-object-id'));
  const picture = (c: HTMLElement) => c.querySelector('svg[role="img"]')!.outerHTML;

  it('adds a picture a beat and keeps the earlier ones', () => {
    const { container } = wrap(<StudyStage lesson={sampleSketchLesson} />);
    expect(sketches(container)).toEqual(['person']);
    next();
    expect(sketches(container)).toEqual(['person', 'blood']);
    next(); next();
    expect(sketches(container)).toEqual(['person', 'blood', 'liver', 'poison', 'smash']);
  });

  it('draws the new sketch stroke by stroke and leaves the old ones still', () => {
    const { container } = wrap(<StudyStage lesson={sampleSketchLesson} />);
    next();
    const blood = container.querySelector('[data-object-id="blood"]')!;
    const person = container.querySelector('[data-object-id="person"]')!;
    expect(blood.getAttribute('data-animate')).toBe('true');
    expect(person.getAttribute('data-animate')).toBe('false');
    const delays = [...blood.querySelectorAll<SVGPathElement>('path[data-stroke]')].map((p) => parseInt(p.style.animationDelay));
    expect(delays).toEqual([...delays].sort((a, b) => a - b));
    expect(new Set(delays).size).toBe(delays.length);
  });

  it('rewinding and playing forward again draws exactly the same picture', () => {
    const { container } = wrap(<StudyStage lesson={sampleSketchLesson} />);
    next(); next();
    const strokes = () => [...container.querySelectorAll('path[data-stroke]')].map((p) => p.getAttribute('d'));
    const before = strokes();
    prev(); prev();
    expect(sketches(container)).toEqual(['person']);
    next(); next();
    expect(strokes()).toEqual(before);
    expect(picture(container).replace(/data-animate="\w+"/g, '')).toContain('HUMAN DRINK');
  });

  it('with reduced motion it is all there at once, with nothing animating', () => {
    const original = window.matchMedia;
    window.matchMedia = vi.fn((query: string) => ({
      matches: query.includes('reduce'), media: query, onchange: null,
      addListener: () => {}, removeListener: () => {}, addEventListener: () => {},
      removeEventListener: () => {}, dispatchEvent: () => false,
    })) as unknown as typeof window.matchMedia;
    try {
      const { container } = wrap(<StudyStage lesson={sampleSketchLesson} />);
      next();
      for (const g of container.querySelectorAll<SVGGElement>('[data-shape="sketch"]')) {
        expect(g.getAttribute('data-animate')).toBe('false');
        for (const p of g.querySelectorAll<SVGPathElement>('path[data-stroke]')) expect(p.style.animationDelay).toBe('');
      }
      expect(container.querySelectorAll('path[data-stroke]').length).toBeGreaterThan(10);
    } finally {
      window.matchMedia = original;
    }
  });

  it('works in the clean style too', () => {
    const { container } = wrap(<StudyStage lesson={sampleSketchLesson} style="clean" />);
    expect(container.querySelectorAll('path[data-stroke]').length).toBe(10);
    expect(container.querySelector('text[data-word="HUMAN DRINK"]')).not.toBeNull();
  });

  it('draws the speech bubble with its tail and its words', () => {
    const { container } = wrap(<StudyStage lesson={sampleSketchLesson} initialBeat={3} />);
    const bubble = container.querySelector('[data-object-id="poison"]')!;
    expect(bubble.querySelectorAll('path[data-stroke]')).toHaveLength(1);
    expect([...bubble.querySelectorAll('text')].map((t) => t.textContent)).toEqual(['AH!', 'POISON']);
  });
});
