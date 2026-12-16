import { expect, it, vi } from 'vitest';
import { render } from '@testing-library/react';
import { Frozen } from '../src/lib/Frozen';

it('draws a finished message once, again when something it reads changes, and always while unfinished', () => {
  const draw = vi.fn(() => <p>x</p>);
  const show = (frozen: boolean, ...deps: unknown[]) => <Frozen frozen={frozen} deps={deps} render={() => draw()} />;
  const { rerender } = render(show(true, 'a', 1));
  rerender(show(true, 'a', 1));
  expect(draw).toHaveBeenCalledTimes(1);
  rerender(show(true, 'a', 2));
  expect(draw).toHaveBeenCalledTimes(2);
  rerender(show(false, 'a', 2)); // asked about again: the newest, or being edited
  rerender(show(false, 'a', 2));
  expect(draw).toHaveBeenCalledTimes(4);
  rerender(show(true, 'a', 2)); // finished again: one last drawing
  rerender(show(true, 'a', 2));
  expect(draw).toHaveBeenCalledTimes(5);
});
