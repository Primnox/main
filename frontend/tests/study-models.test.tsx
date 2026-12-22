/* The science models: each against values worked out by hand, and its goals,
 * which a learner is told can be reached with the sliders they are given. */
import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ModelSimulator, marks } from '../src/app/views/study/ModelSimulator';
import {
  MODELS, angleAt, bent, bounce, circuitOf, epidemicOf, flight, marketOf, modelFor, num, period, pressure, solve, startOf, stretchAt,
  type Model, type Values,
} from '../src/app/views/study/models/models';

const model = (id: string) => MODELS.find((m) => m.id === id)!;
const at = (id: string, over: Values = {}): Values => ({ ...startOf(model(id)), ...over });

describe('what they work out', () => {
  it('a throw: 20 m/s at 45° lands v²/g away', () => {
    const f = flight(at('projectile', { speed: 20, angle: 45 }));
    expect(f.range).toBeCloseTo(400 / 9.8, 6);
    expect(f.top).toBeCloseTo(200 / (2 * 9.8), 6);
    expect(f.time).toBeCloseTo(2 * Math.sin(Math.PI / 4) * 20 / 9.8, 6);
  });

  it('a pendulum: 1.0732 times the small-swing period from 60°, and back where it began after one', () => {
    const p = at('pendulum', { length: 1, angle: 60 });
    expect(period(p) / (2 * Math.PI * Math.sqrt(1 / 9.8))).toBeCloseTo(1.0732, 4);
    expect(angleAt(p, period(p))).toBeCloseTo(Math.PI / 3, 2);
    expect(angleAt(p, period(p) / 2)).toBeCloseTo(-Math.PI / 3, 2);
  });

  it('a spring: under, exactly and over damped', () => {
    expect(bounce(at('spring', { m: 1, k: 4 * Math.PI ** 2, c: 0 })).takes).toBeCloseTo(1, 6);
    for (const c of [0, 1, 20, 40]) {
      const p = { m: 1, k: 100, c };
      const { w0 } = bounce(p);
      // The same motion, stepped from its equation: x'' = -(k x + c x') / m.
      const run = solve(([x, u]) => [u, -(p.k * x + p.c * u) / p.m], [1, 0], 0.001, 500);
      expect(w0).toBe(10);
      expect(stretchAt(p, 0.5)).toBeCloseTo(run[500][0], 5);
    }
  });

  it('light: 45° into water, and trapped going out of glass', () => {
    expect(bent({ angle: 45, n1: 1, n2: 1.33 })).toBeCloseTo(32.12, 2);
    expect(bent({ angle: 41, n1: 1.5, n2: 1 })).not.toBeNull();
    expect(bent({ angle: 42, n1: 1.5, n2: 1 })).toBeNull();
  });

  it('resistors: 20 and 10 ohms on 9 volts, each way', () => {
    expect(circuitOf(at('circuit'))).toMatchObject({ r: 30, i: 0.3, v1: 6, v2: 3 });
    const side = circuitOf(at('circuit', { wiring: 1 }));
    expect(side.r).toBeCloseTo(6.667, 3);
    expect(side.i).toBeCloseTo(1.35, 6);
  });

  it('a gas: a mole in 24 litres at 300 K', () => {
    expect(pressure(at('gas'))).toBeCloseTo(103.9, 1);
  });

  it('an outbreak: 2.5 leaves about 89% ever ill, peaks at 23%, and vaccines past 60% stop it', () => {
    const free = epidemicOf(at('epidemic'));
    expect(free.ever).toBeCloseTo(0.893, 2);
    // 1 - (1 + ln R0) / R0, the peak with everyone open to it.
    expect(free.peak).toBeCloseTo(1 - (1 + Math.log(2.5)) / 2.5, 2);
    expect(epidemicOf(at('epidemic', { vaccinated: 61 })).peak).toBeLessThan(0.0011);
  });

  it('a market: 100 less the price wanted, the price less 20 offered', () => {
    expect(marketOf(at('market', { price: 60 }))).toEqual({ wanted: 40, offered: 40, at: 60, sold: 40 });
  });

  it('numbers are short, and never exponents', () => {
    expect([num(0), num(3.14159), num(1234567.8), num(0.0471), num(-2.5), num(Infinity)]).toEqual(['0', '3.14', '1,234,568', '0.047', '-2.5', '–']);
  });
});

/* Tries settings the sliders really have, from a fixed seed. */
function reachable(m: Model, goal: Model['goals'][number]): boolean {
  let seed = 7;
  const next = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const stops = m.params.map((q) => ('options' in q ? q.options.map((_, i) => i)
    : Array.from({ length: Math.round((q.max - q.min) / q.step) + 1 }, (_, i) => Number((q.min + i * q.step).toFixed(4)))));
  // One slider at a time from the start, then two, then anywhere.
  const from = startOf(m);
  for (let a = 0; a < stops.length; a += 1) {
    for (const x of stops[a]) {
      const one = { ...from, [m.params[a].key]: x };
      if (goal.done(one)) return true;
    }
  }
  for (let i = 0; i < 60000; i += 1) {
    const p = Object.fromEntries(m.params.map((q, k) => [q.key, next() < 0.4 ? from[q.key] : stops[k][Math.floor(next() * stops[k].length)]]));
    if (goal.done(p)) return true;
  }
  return false;
}

describe.each(MODELS.map((m) => [m.id, m] as const))('%s', (id, m) => {
  it('starts with none of its goals reached, and all of them within reach', () => {
    expect(m.goals.filter((g) => g.done(startOf(m))).map((g) => g.id)).toEqual([]);
    // Each try of an outbreak is 800 steps; these were solved by hand.
    const known: Record<string, Values> = { stop: { r0: 3, vaccinated: 68 }, flatten: { r0: 1.3 }, escape: { r0: 1.8, days: 4 } };
    expect(m.goals.filter((g) => !(id === 'epidemic' ? g.done(at(id, known[g.id])) : reachable(m, g))).map((g) => g.id)).toEqual([]);
  });

  it('draws at its start, its end and the far ends of its sliders without a broken number', () => {
    for (const edge of ['start', 'min', 'max'] as const) {
      const p = Object.fromEntries(m.params.map((q) => [q.key, 'options' in q ? (edge === 'max' ? q.options.length - 1 : 0) : q[edge]]));
      for (const t of [0, m.run?.lasts(p) ?? 0]) {
        const { container, unmount } = render(<svg>{m.scene(p, t)}</svg>);
        expect(container.innerHTML).not.toMatch(/NaN|Infinity|undefined/);
        expect(m.readouts(p, t).map((r) => r.value).join(' ')).not.toMatch(/NaN|Infinity|undefined/);
        unmount();
      }
    }
  });
});

describe('which lesson gets one', () => {
  it.each([
    ['Projectile motion', 'projectile'], ['How does a pendulum keep time?', 'pendulum'], ['Hooke’s law', 'spring'], ['Destructive interference', 'waves'],
    ['Snell’s law', 'refraction'], ['Total internal reflection', 'refraction'], ['Ohm’s law', 'circuit'], ['Boyle’s law', 'gas'], ['Half-life', 'decay'],
    ['Carbon dating', 'decay'], ['Logistic growth', 'growth'], ['How a virus spreads', 'epidemic'], ['Herd immunity', 'epidemic'],
    ['Supply and demand', 'market'], ['Compound interest', 'interest'],
  ])('%s: %s', (topic, id) => {
    expect(modelFor(topic)?.id).toBe(id);
  });

  it.each(['A wave of immigration', 'Career trajectories', 'The opioid epidemic', 'Growth mindset', 'How interest groups lobby', 'AVL rotations',
    'The gas chambers', 'Queues and stacks', 'Circuit training', 'The French Revolution', 'Spring in Paris'])('%s gets none', (topic) => {
    expect(modelFor(topic, null)).toBeNull();
  });
});

describe('on screen', () => {
  it('a chart is marked in round numbers that hold every value', () => {
    expect(marks(-15.6, 20)).toEqual([-20, 0, 20]);
    expect(marks(0, 99.9)).toEqual([0, 50, 100]);
    expect(marks(0, 7040)).toEqual([0, 2500, 5000, 7500]);
    expect(marks(0, 0)).toEqual([0, 0.5]);
    for (const [low, high] of [[0, 1e-3], [3, 3], [-2, -1], [0, 1.4e6]]) {
      const all = marks(low, high);
      expect(all[0]).toBeLessThanOrEqual(low);
      expect(all[all.length - 1]).toBeGreaterThanOrEqual(high);
      expect(all.length).toBeLessThanOrEqual(6);
    }
  });

  const show = (id: string) => render(<PrimnoxFluentProvider><ModelSimulator lessonId="ls_1" model={model(id)} /></PrimnoxFluentProvider>);

  it('a slider changes what it comes to, and a goal reached stays ticked, also after reopening', () => {
    window.localStorage.clear();
    const view = show('circuit');
    expect(screen.getByText('0.3 A', { selector: 'dd' })).toBeInTheDocument();
    const goals = screen.getByRole('list', { name: 'Can you…' });
    expect(within(goals).queryByRole('img', { name: 'Done' })).toBeNull();
    fireEvent.click(screen.getByRole('radio', { name: 'Side by side' }));
    expect(screen.getByText('1.35 A', { selector: 'dd' })).toBeInTheDocument();
    expect(within(goals).getAllByRole('img', { name: 'Done' })).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Start over' }));
    expect(screen.getByRole('radio', { name: 'Side by side' })).toHaveAttribute('aria-checked', 'false');
    expect(within(goals).getAllByRole('img', { name: 'Done' })).toHaveLength(1);
    view.unmount();
    show('circuit');
    expect(screen.getAllByRole('img', { name: 'Done' })).toHaveLength(1);
  });

  it('time can be moved by hand, and another setting begins again', () => {
    show('decay');
    fireEvent.change(screen.getByRole('slider', { name: 'Time' }), { target: { value: '16' } });
    expect(screen.getByText('25', { selector: 'dd' })).toBeInTheDocument(); // two half-lives of 8 days
    fireEvent.change(screen.getByRole('slider', { name: 'Half-life' }), { target: { value: '5' } });
    expect(screen.getByRole('slider', { name: 'Time' })).toHaveValue('0');
    expect(screen.getByRole('button', { name: 'Start' })).toBeInTheDocument();
  });
});
