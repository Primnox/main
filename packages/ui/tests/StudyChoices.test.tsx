/* The answers and the drawing a question is asked with, shared by a lesson's
 * predictions and Review. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import type { ReactElement } from 'react';
import { PrimnoxFluentProvider } from '../src/components/PrimnoxFluentProvider';
import { StudyChoices, StudyFigure, figureHeight, fitFrame, sampleAvlLesson, type StudyFrame } from '../src';

const wrap = (ui: ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);
const press = (key: string, over = {}) => fireEvent.keyDown(window, { key, ...over });
const frame = (i: number) => sampleAvlLesson.beats[i].frames[0];

describe('StudyChoices', () => {
  it('a click or its number picks an answer', () => {
    const onPick = vi.fn();
    wrap(<StudyChoices choices={['a', 'b', 'c']} onPick={onPick} />);
    fireEvent.click(screen.getByRole('button', { name: 'b' }));
    press('3');
    press('4');                         // there is no fourth
    press('1', { ctrlKey: true });      // the app's own shortcut
    press('1', { repeat: true });       // still held from the question before
    expect(onPick.mock.calls).toEqual([[1], [2]]);
  });

  it('leaves the numbers alone while something is being typed', () => {
    const onPick = vi.fn();
    wrap(<><input aria-label="note" /><StudyChoices choices={['a', 'b']} onPick={onPick} /></>);
    fireEvent.keyDown(screen.getByRole('textbox'), { key: '1' });
    expect(onPick).not.toHaveBeenCalled();
  });

  it('once locked, nothing can be picked', () => {
    const onPick = vi.fn();
    wrap(<StudyChoices choices={['a', 'b']} picked={1} answer={0} locked onPick={onPick} />);
    press('1');
    expect(screen.getByRole('button', { name: 'a' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'b' })).toHaveAttribute('aria-pressed', 'true');
    expect(onPick).not.toHaveBeenCalled();
  });
});

describe('StudyFigure', () => {
  it('draws a frame, and moves what is in both when it changes', () => {
    const { container, rerender } = wrap(<StudyFigure frame={frame(0)} label="Before" />);
    const node = (id: string) => container.querySelector(`[data-object-id="${id}"]`);
    expect(screen.getByRole('img', { name: 'Before' })).toBeInTheDocument();
    const root = node('n30');
    expect(root).toHaveAttribute('data-animate', 'false');
    rerender(<PrimnoxFluentProvider><StudyFigure frame={frame(1)} label="After" /></PrimnoxFluentProvider>);
    expect(node('n30')).toBe(root);     // the same shape, moved, not drawn again
    expect(node('n20')).toHaveAttribute('data-animate', 'true');
  });

  it('says which part was clicked, and shows one that was taken out as faint', () => {
    const picked: string[] = [];
    const off = frame(1);
    const { container } = wrap(<StudyFigure frame={{ ...off, objects: off.objects.map((o) => (o.id === 'n20' ? { ...o, tone: 'off' as const } : o)) }}
      label="Pick one" onPick={(id) => picked.push(id)} />);
    // A picture's contents aren't read out, so one with things to press is a group.
    expect(screen.getByRole('group', { name: 'Pick one' })).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: 'Pick one' })).toBeNull();
    fireEvent.click(container.querySelector('[data-object-id="n20"]')!);
    expect(picked).toEqual(['n20']);
    expect(container.querySelectorAll('[opacity="0.3"], [style*="opacity: 0.3"]').length).toBeGreaterThan(0);
  });

  it('is as tall as its drawing needs, within reason, and nothing with nothing to draw', () => {
    const at = (h: number, shape = 'array_cell'): StudyFrame =>
      ({ objects: [{ ...frame(0).objects[0], shape, x: 0, y: 0, w: 60, h }], links: [], highlight: [] }) as unknown as StudyFrame;
    expect(figureHeight({ ...at(10), objects: [] })).toBe(0);
    expect(figureHeight(at(60))).toBe(228);
    expect(figureHeight(at(260))).toBe(296);
    expect(figureHeight(at(900))).toBe(340);
    // Room for the queue drawn under a graph once the answer is shown.
    expect(figureHeight(at(200, 'graph_node'))).toBeGreaterThan(figureHeight(at(200)));
    // Fitted to its height, all of a tall drawing is inside the card.
    const { k, ty } = fitFrame(at(900).objects, 520, 340);
    expect(ty).toBeGreaterThanOrEqual(0);
    expect(ty + 900 * k).toBeLessThanOrEqual(340);
  });
});
