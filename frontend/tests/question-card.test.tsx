import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { QuestionPrompt } from '@primnox/ui';

const q = (extra: object = {}) => ({
  id: 'job1',
  question: 'Which database should I migrate?',
  options: [
    { id: 'opt0', label: 'Production', description: 'Live data.' },
    { id: 'opt1', label: 'Development' },
    { id: '__unclear__', label: 'None of these' },
  ],
  answered: null,
  ...extra,
});

const card = (question = q(), onAnswer = vi.fn(async () => undefined)) => {
  render(
    <FluentProvider theme={webLightTheme}>
      <QuestionPrompt question={question} onAnswer={onAnswer} />
    </FluentProvider>,
  );
  return onAnswer;
};

describe('a question the model asks', () => {
  it('shows each option as a numbered row with its description, and None of these once', () => {
    card();
    const prod = screen.getByRole('button', { name: /Production\s*Live data/ });
    expect(prod).toHaveAttribute('aria-keyshortcuts', '1');
    expect(prod).toHaveTextContent(/^1/);
    expect(screen.getByRole('button', { name: /Development/ })).toHaveAttribute('aria-keyshortcuts', '2');
    expect(screen.getAllByRole('button', { name: 'None of these' })).toHaveLength(1);
  });

  it('answers with a number key while the card has focus', () => {
    const onAnswer = card();
    const first = screen.getByRole('button', { name: /Production/ });
    first.focus();
    fireEvent.keyDown(first, { key: '2' });
    expect(onAnswer).toHaveBeenCalledWith('job1', 'opt1');
  });

  it('takes an answer in the person’s own words', () => {
    const onAnswer = card();
    const box = screen.getByLabelText('Answer in your own words');
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled();
    fireEvent.change(box, { target: { value: '  the staging one ' } });
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(onAnswer).toHaveBeenCalledWith('job1', '__text__', 'the staging one');
  });

  it('typing a digit in the box is text, not a choice', () => {
    const onAnswer = card();
    fireEvent.keyDown(screen.getByLabelText('Answer in your own words'), { key: '1' });
    expect(onAnswer).not.toHaveBeenCalled();
  });

  it('says what was answered afterwards', () => {
    card(q({ answered: '__text__', answeredText: 'the staging one' }));
    expect(screen.getByText(/You said · “the staging one”/)).toBeInTheDocument();
  });

  it('says an unanswered question plainly', () => {
    card(q({ answered: '__timeout__' }));
    expect(screen.getByText('No answer in time')).toBeInTheDocument();
  });
});
