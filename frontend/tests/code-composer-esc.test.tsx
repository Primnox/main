import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { CodeComposer } from '../src/app/code/CodeComposer';

/* Esc twice, as in Claude Code: clears a draft, or offers to rewind. */

const show = (value: string, onChange = vi.fn(), onRewind = vi.fn(), running = false, onStop = vi.fn()) => {
  render(
    <FluentProvider theme={webLightTheme}>
      <CodeComposer
        sessionId={null}
        value={value}
        onChange={onChange}
        onSend={() => true}
        mode={'ask' as never}
        onMode={() => {}}
        placeholder="Ask"
        running={running}
        onStop={onStop}
        onRewind={onRewind}
      />
    </FluentProvider>,
  );
  return { onChange, onRewind, onStop, box: screen.getByRole('textbox', { name: 'Message' }) };
};

describe('Esc twice in the Code box', () => {
  afterEach(cleanup);

  it('in an empty box, offers to undo file changes', () => {
    const { box, onRewind } = show('');
    fireEvent.keyDown(box, { key: 'Escape' });
    expect(onRewind).not.toHaveBeenCalled();
    fireEvent.keyDown(box, { key: 'Escape' });
    expect(onRewind).toHaveBeenCalledTimes(1);
  });

  it('with a draft, clears it instead', () => {
    const { box, onChange, onRewind } = show('half a thought');
    fireEvent.keyDown(box, { key: 'Escape' });
    fireEvent.keyDown(box, { key: 'Escape' });
    expect(onChange).toHaveBeenCalledWith('');
    expect(onRewind).not.toHaveBeenCalled();
  });

  it('while working, Esc stops and never rewinds', () => {
    const { box, onRewind, onStop } = show('', vi.fn(), vi.fn(), true);
    fireEvent.keyDown(box, { key: 'Escape' });
    fireEvent.keyDown(box, { key: 'Escape' });
    expect(onStop).toHaveBeenCalledTimes(2);
    expect(onRewind).not.toHaveBeenCalled();
  });
});
