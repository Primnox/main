import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { toChosen } from '../src/app/Dialog';

/* /mcp opens Project setup at its second tab, and the first had the focus ring: two tabs looked chosen. */
it('the focus goes from the first tab or choice to the chosen one, and stays where it is otherwise', () => {
  render(
    <>
      <div role="tablist"><button role="tab" aria-selected="false">Rules</button><button role="tab" aria-selected="true">MCP servers</button></div>
      <div role="radiogroup"><button role="radio" aria-checked="false">7 days</button><button role="radio" aria-checked="true">30 days</button></div>
      <button>Done</button>
    </>,
  );
  const after = (role: string, name: string) => {
    screen.getByRole(role, { name }).focus();
    toChosen();
    return document.activeElement?.textContent;
  };
  expect(after('tab', 'Rules')).toBe('MCP servers');
  expect(after('radio', '7 days')).toBe('30 days');
  expect(after('radio', '30 days')).toBe('30 days');
  expect(after('button', 'Done')).toBe('Done');
});
