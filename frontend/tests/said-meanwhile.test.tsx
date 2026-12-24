/* What the person said while a reply was being made comes back with the chat (backend chat/told.py): a reopened chat
   had lost their answer to a question, and the note they sent while it worked. */
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { QuestionPrompt } from '@primnox/ui';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { turnsFromHistory } from '../src/lib/crs';

const row = {
  turn_id: 'turn_1', status: 'completed', user_message: { text: 'help me with a cover letter', created_at: 1 },
  assistant_message: { text: 'Here is a draft.', blocks: [{ type: 'tool_call', name: 'ask_user', status: 'success' }] },
};

describe('what was said while the reply was being made', () => {
  it('a question and its answer are there when the chat is opened again', () => {
    const [turn] = turnsFromHistory([{ ...row, said: [{ question: 'Which job is it?', text: 'the evening one' }, { question: null, text: 'in british english' }] }]);
    expect(turn.userText).toBe('help me with a cover letter');
    expect(turn.questions).toHaveLength(1);
    expect(turn.notes).toEqual([{ id: 'turn_1:n0', text: 'in british english', status: 'delivered' }]);
    render(
      <FluentProvider theme={webDarkTheme}>
        <QuestionPrompt question={turn.questions[0]} onAnswer={async () => undefined} />
      </FluentProvider>,
    );
    expect(screen.getByText('Which job is it?')).toBeTruthy();
    expect(screen.getByText(/You said · “the evening one”/)).toBeTruthy();
  });

  it('and a chat from before has none, without a fuss', () => {
    const [turn] = turnsFromHistory([row]);
    expect(turn.questions).toEqual([]);
    expect(turn.notes ?? []).toEqual([]);
  });
});
