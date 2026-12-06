import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { EFFORTS, EffortPicker } from '../src/app/code/CodeComposer';

/* Tracker 9.16: the Code session's effort. */

const show = (effort: string, onChange = vi.fn()) => {
  render(
    <FluentProvider theme={webLightTheme}>
      <EffortPicker effort={effort as never} onChange={onChange} />
    </FluentProvider>,
  );
  return onChange;
};

describe('effort picker', () => {
  afterEach(cleanup);

  it('auto shows only the icon, a level shows its name', () => {
    show('auto');
    expect(screen.getByRole('button', { name: 'Effort: Auto' })).toHaveTextContent('');
    cleanup();
    show('high');
    expect(screen.getByRole('button', { name: 'Effort: High' })).toHaveTextContent('High');
  });

  it('offers the four levels with what each costs, the current one checked; picking one says so', async () => {
    const onChange = show('low');
    fireEvent.click(screen.getByRole('button', { name: 'Effort: Low' }));
    const items = await screen.findAllByRole('menuitemradio');
    expect(items.map((i) => i.textContent?.split(/[A-Z][a-z]+\./)[0])).toHaveLength(4);
    expect(items[1]).toHaveAttribute('aria-checked', 'true');
    expect(items[3]).toHaveTextContent(/uses more tokens/);
    fireEvent.click(items[3]);
    expect(onChange).toHaveBeenCalledWith('high');
  });

  it('an unknown value from an older backend reads as auto', () => {
    show('turbo');
    expect(screen.getByRole('button', { name: 'Effort: Auto' })).toBeInTheDocument();
  });

  it("the levels are the backend's, in order", () => {
    expect(EFFORTS.map((e) => e.value)).toEqual(['auto', 'low', 'medium', 'high']);
  });
});
