import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { AsideDialog, ContextDialog, GoalBar } from '../src/app/code/Aside';
import { COMMANDS, CodeComposer } from '../src/app/code/CodeComposer';
import { api, type CodeGoal } from '../src/lib/crs';

const show = (el: React.ReactNode) => render(<FluentProvider theme={webLightTheme}>{el}</FluentProvider>);
const goal = (over: Partial<CodeGoal> = {}): CodeGoal => ({ condition: 'all tests pass', state: 'working', rounds: 0, missing: '', set_at: 1, ...over });

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('the goal line', () => {
  it('says where the goal is, and offers to go on only when it waits', () => {
    const onGo = vi.fn();
    const none = () => undefined;
    const r = show(<GoalBar goal={goal({ rounds: 1, missing: 'One test fails.' })} checking={false} onGo={onGo} onClear={none} />);
    expect(screen.getByText('Round 2. One test fails.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Go on' })).not.toBeInTheDocument();
    r.unmount();
    show(<GoalBar goal={goal({ state: 'paused', missing: 'You stopped the reply.' })} checking={false} onGo={onGo} onClear={none} />);
    expect(screen.getByText('You stopped the reply.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Go on' }));
    expect(onGo).toHaveBeenCalled();
  });
});

describe('a question on the side', () => {
  it('asks what it was opened with, and gives a failed question back', async () => {
    const ask = vi.spyOn(api, 'codeAside').mockResolvedValueOnce({ answer: 'It uses pnpm.' });
    show(<AsideDialog sessionId="s" first={{ question: 'npm or pnpm?' }} onClose={() => undefined} />);
    expect(await screen.findByText('It uses pnpm.')).toBeInTheDocument();
    expect(ask).toHaveBeenCalledWith('s', { question: 'npm or pnpm?' });
    ask.mockRejectedValueOnce(new Error('The model sent no answer.'));
    const box = screen.getByRole('textbox', { name: 'Question on the side' });
    fireEvent.change(box, { target: { value: 'and why?' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(box).toHaveValue('and why?');
  });
});

describe('what fills the context', () => {
  it('lists the parts and says when it is too much', async () => {
    vi.spyOn(api, 'codeContext').mockResolvedValue({
      parts: [{ name: 'Tools and how to use them', tokens: 8800 }, { name: 'Conversation', tokens: 1200 }],
      used: 10_000, budget: 8000, free: 0, dropped_turns: 0, summarized_turns: 1,
    });
    show(<ContextDialog sessionId="s" onClose={() => undefined} onCompact={() => undefined} />);
    expect(await screen.findByText('8.8k')).toBeInTheDocument();
    expect(screen.getByText(/more than the model can read at once/)).toBeInTheDocument();
    expect(screen.getByText(/1 older request is sent as a summary/)).toBeInTheDocument();
  });
});

describe('the new commands', () => {
  it('has each name once, and takes what follows /goal', async () => {
    const names = COMMANDS.map((c) => c.name);
    expect(new Set(names).size).toBe(names.length);
    const onCommand = vi.fn();
    show(
      <CodeComposer
        sessionId="s" value="/goal all tests pass" onChange={() => undefined} onSend={vi.fn(() => true)} onCommand={onCommand}
        mode={'ask' as never} onMode={() => undefined} placeholder="Ask"
      />,
    );
    fireEvent.keyDown(screen.getByRole('textbox', { name: 'Message' }), { key: 'Enter' });
    await waitFor(() => expect(onCommand).toHaveBeenCalledWith('goal', 'all tests pass'));
  });
});
