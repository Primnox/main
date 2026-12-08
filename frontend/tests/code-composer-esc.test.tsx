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

describe("the project's own commands in /", () => {
  afterEach(cleanup);

  it('lists them after the built-in ones and sends the filled-in prompt', async () => {
    const { api } = await import('../src/lib/crs');
    vi.spyOn(api, 'codeCommands').mockResolvedValue({
      commands: [
        { name: 'fix-issue', description: 'Fix a GitHub issue', argument_hint: '[number]', body: 'Fix issue $ARGUMENTS and add a test.', source: '.claude/commands/fix-issue.md', kind: 'command' },
        { name: 'review', description: 'Shadowed by the built-in', argument_hint: null, body: 'nope', source: '.claude/commands/review.md', kind: 'command' },
      ],
    });
    vi.spyOn(api, 'codeFiles' as never).mockResolvedValue({ files: [] } as never);
    const onSend = vi.fn(() => true);
    render(
      <FluentProvider theme={webLightTheme}>
        <CodeComposer sessionId="s1" value="/fi" onChange={() => {}} onSend={onSend} mode={'ask' as never} onMode={() => {}} placeholder="Ask" />
      </FluentProvider>,
    );
    const box = screen.getByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement;
    box.setSelectionRange(3, 3);
    fireEvent.select(box);
    const option = await screen.findByRole('option', { name: /\/fix-issue/ });
    expect(option).toHaveTextContent('Fix a GitHub issue [number]');
    fireEvent.click(option);
    await vi.waitFor(() => expect(onSend).toHaveBeenCalledWith('Fix issue  and add a test.', []));
    cleanup();
    // Typed out with its argument and sent with Enter: filled in the same way.
    render(
      <FluentProvider theme={webLightTheme}>
        <CodeComposer sessionId="s1" value="/fix-issue 42" onChange={() => {}} onSend={onSend} mode={'ask' as never} onMode={() => {}} placeholder="Ask" />
      </FluentProvider>,
    );
    await vi.waitFor(() => expect(api.codeCommands).toHaveBeenCalledTimes(2));
    await new Promise((r) => setTimeout(r, 0));
    fireEvent.keyDown(screen.getByRole('textbox', { name: 'Message' }), { key: 'Enter' });
    await vi.waitFor(() => expect(onSend).toHaveBeenLastCalledWith('Fix issue 42 and add a test.', []));
  });
});
