import { afterEach, describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ResizeHandle, usePaneWidth } from '../src/app/ResizeHandle';

function Pane({ edge = 'right' as 'left' | 'right' }) {
  const pane = usePaneWidth('test', 264, 200, 420);
  return (
    <aside style={{ width: pane.width }} data-testid="pane">
      <ResizeHandle pane={pane} edge={edge} label="Resize list" />
    </aside>
  );
}

const handle = () => screen.getByRole('separator', { name: 'Resize list' });

afterEach(() => localStorage.clear());

describe('a resizable pane', () => {
  it('moves with the arrow keys, toward the side it opens from', () => {
    render(<Pane />);
    fireEvent.keyDown(handle(), { key: 'ArrowRight' });
    expect(handle()).toHaveAttribute('aria-valuenow', '280');
    fireEvent.keyDown(handle(), { key: 'ArrowLeft', shiftKey: true });
    expect(handle()).toHaveAttribute('aria-valuenow', '216');
  });

  it('a pane on the right grows when its left edge moves left', () => {
    render(<Pane edge="left" />);
    fireEvent.keyDown(handle(), { key: 'ArrowLeft' });
    expect(handle()).toHaveAttribute('aria-valuenow', '280');
  });

  it('stays inside its limits', () => {
    render(<Pane />);
    for (let i = 0; i < 20; i++) fireEvent.keyDown(handle(), { key: 'ArrowRight', shiftKey: true });
    expect(handle()).toHaveAttribute('aria-valuenow', '420');
  });

  it('is remembered, and double-click puts it back and forgets it', () => {
    const { unmount } = render(<Pane />);
    fireEvent.keyDown(handle(), { key: 'ArrowRight' });
    unmount();
    render(<Pane />);
    expect(handle()).toHaveAttribute('aria-valuenow', '280');
    fireEvent.doubleClick(handle());
    expect(handle()).toHaveAttribute('aria-valuenow', '264');
    expect(localStorage.getItem('primnox.paneWidth.test')).toBeNull();
  });

  it('a saved width wider than the limit opens at the limit', () => {
    localStorage.setItem('primnox.paneWidth.test', '9000');
    render(<Pane />);
    expect(handle()).toHaveAttribute('aria-valuenow', '420');
  });
});
