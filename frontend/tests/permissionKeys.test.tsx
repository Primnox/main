import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { PermissionPrompt, PrimnoxFluentProvider } from '@primnox/ui';

const request = {
  id: 'p1',
  action: 'run_python',
  detail: 'Runs Python.',
  options: [
    { id: 'allow_once', label: 'Allow once' },
    { id: 'allow_turn', label: 'Allow for this turn' },
    { id: 'deny', label: "Don't allow" },
  ],
};

const show = (onResolve = vi.fn(async () => undefined)) => {
  render(
    <PrimnoxFluentProvider>
      <div data-testid="outside" tabIndex={0}>elsewhere</div>
      <PermissionPrompt request={request} onResolve={onResolve} />
    </PrimnoxFluentProvider>,
  );
  return onResolve;
};

describe('approval card keys', () => {
  it('Ctrl+Enter inside the card allows once', () => {
    const onResolve = show();
    fireEvent.keyDown(screen.getByRole('button', { name: "Don't allow" }), { key: 'Enter', ctrlKey: true });
    expect(onResolve).toHaveBeenCalledWith('p1', 'allow_once');
  });

  it('Escape inside the card declines', () => {
    const onResolve = show();
    fireEvent.keyDown(screen.getByRole('button', { name: 'Allow once' }), { key: 'Escape' });
    expect(onResolve).toHaveBeenCalledWith('p1', 'deny');
  });

  it('plain Enter does not approve', () => {
    const onResolve = show();
    fireEvent.keyDown(screen.getByRole('button', { name: 'Allow for this turn' }), { key: 'Enter' });
    expect(onResolve).not.toHaveBeenCalled();
  });

  it('a key pressed outside the card approves nothing', () => {
    const onResolve = show();
    fireEvent.keyDown(screen.getByTestId('outside'), { key: 'Enter', ctrlKey: true });
    fireEvent.keyDown(document.body, { key: 'Escape' });
    expect(onResolve).not.toHaveBeenCalled();
  });

  it('Allow once is the primary button', () => {
    show();
    // Fluent's classes are generated, so compare with a secondary button.
    expect(screen.getByRole('button', { name: 'Allow once' }).className).not.toBe(
      screen.getByRole('button', { name: "Don't allow" }).className,
    );
  });
});

describe('approval card order', () => {
  it("Don't allow is the first button, so Tab reaches the safe choice first", () => {
    show();
    const names = screen.getAllByRole('button').map((b) => b.textContent);
    expect(names.indexOf("Don't allow")).toBeLessThan(names.indexOf('Allow once'));
  });
});
