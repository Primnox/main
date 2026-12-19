import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { isComposing } from '../src/lib/keys';

describe('the Enter that confirms an IME word', () => {
  afterEach(cleanup);

  it('is told apart from an Enter that means "done"', () => {
    const seen: boolean[] = [];
    const { getByRole } = render(<input onKeyDown={(e) => seen.push(isComposing(e))} />);
    fireEvent.keyDown(getByRole('textbox'), { key: 'Enter', isComposing: true });
    fireEvent.keyDown(getByRole('textbox'), { key: 'Enter', keyCode: 229 });
    fireEvent.keyDown(getByRole('textbox'), { key: 'Enter' });
    expect(seen).toEqual([true, true, false]);
  });

  it('works on a DOM event too', () => {
    const done = vi.fn();
    const box = document.createElement('input');
    box.addEventListener('keydown', (e) => !isComposing(e) && done());
    box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', isComposing: true }));
    expect(done).not.toHaveBeenCalled();
  });
});
