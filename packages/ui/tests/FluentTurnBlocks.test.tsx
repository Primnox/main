import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '../src/components/PrimnoxFluentProvider';
import { PermissionPrompt, PrivacyMirror, QuestionPrompt } from '../src/components/FluentTurnBlocks';
import type { PermissionRequest, ScrubItem, UserQuestion } from '../src/types';

const wrap = (ui: React.ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

const SCRUBBED: ScrubItem[] = [
  { original: 'aniketh@example.com', placeholder: '<EMAIL_1>', label: 'Email' },
  { original: '+91 98765 43210', placeholder: '<PHONE_1>', label: 'Phone' },
];

const PERMISSION: PermissionRequest = {
  id: 'p1',
  action: 'Control a window',
  detail: 'Primnox wants to take control of Reliability Monitor.',
  options: [
    { id: 'allow', label: 'Allow' },
    { id: 'deny', label: 'Deny' },
  ],
  auto: false,
  resolved: null,
};

const QUESTION: UserQuestion = {
  id: 'q1',
  question: 'Which quarter should I compare against?',
  options: [
    { id: 'q3', label: 'Q3' },
    { id: 'q4', label: 'Q4' },
  ],
  answered: null,
};

describe('PrivacyMirror', () => {
  it('reports how many values were replaced', () => {
    wrap(<PrivacyMirror items={SCRUBBED} />);
    expect(screen.getByText(/2 scrubbed/)).toBeInTheDocument();
  });

  /* The values are the sensitive thing this block exists to show; showing them
     unprompted defeats the point for anyone reading over a shoulder. */
  it('keeps the real values hidden until asked', () => {
    wrap(<PrivacyMirror items={SCRUBBED} />);
    expect(screen.queryByText('aniketh@example.com')).not.toBeInTheDocument();
  });

  it('reveals the original and its placeholder on expand', async () => {
    wrap(<PrivacyMirror items={SCRUBBED} />);
    await userEvent.click(screen.getByText(/2 scrubbed/));
    await waitFor(() => expect(screen.getByText('aniketh@example.com')).toBeInTheDocument());
    expect(screen.getByText('<EMAIL_1>')).toBeInTheDocument();
    expect(screen.getByText('+91 98765 43210')).toBeInTheDocument();
  });

  /* "Nothing was replaced" and "the mirror was off" are different statements.
     Rendering a 0-count badge would assert the first while meaning neither. */
  it('renders nothing when no value was replaced', () => {
    wrap(<PrivacyMirror items={[]} />);
    expect(screen.queryByText(/scrubbed/)).not.toBeInTheDocument();
  });
});

describe('PermissionPrompt', () => {
  it('shows the action and detail so the choice is informed', () => {
    wrap(<PermissionPrompt request={PERMISSION} onResolve={vi.fn().mockResolvedValue({})} />);
    expect(screen.getByText('Control a window')).toBeInTheDocument();
    expect(screen.getByText(/Reliability Monitor/)).toBeInTheDocument();
  });

  it('sends the chosen option id, not its label', async () => {
    const onResolve = vi.fn().mockResolvedValue({});
    wrap(<PermissionPrompt request={PERMISSION} onResolve={onResolve} />);
    await userEvent.click(screen.getByRole('button', { name: 'Allow' }));
    await waitFor(() => expect(onResolve).toHaveBeenCalledWith('p1', 'allow'));
  });

  /* A choice that failed silently leaves the turn waiting with no sign that
     anything went wrong — the failure has to be visible. */
  it('surfaces a failure to send rather than swallowing it', async () => {
    const onResolve = vi.fn().mockRejectedValue(new Error('offline'));
    wrap(<PermissionPrompt request={PERMISSION} onResolve={onResolve} />);
    await userEvent.click(screen.getByRole('button', { name: 'Deny' }));
    await waitFor(() => expect(screen.getByText('offline')).toBeInTheDocument());
  });

  it('shows the outcome instead of the buttons once resolved', () => {
    wrap(<PermissionPrompt request={{ ...PERMISSION, resolved: 'allow' }} onResolve={vi.fn()} />);
    expect(screen.queryByRole('button', { name: 'Allow' })).not.toBeInTheDocument();
    expect(screen.getByText(/You chose/)).toBeInTheDocument();
  });

  /* A policy decision needs nothing from the user, so no card. But the
     execution row shows output, not the program: the code that was allowed
     to run is shown here or nowhere. */
  it('shows the code a policy decision let run, without the card around it', () => {
    const code = 'import os\nprint(os.listdir("."))';
    const { container } = wrap(
      <PermissionPrompt request={{ ...PERMISSION, code, auto: true, resolved: 'allow_auto' }} onResolve={vi.fn()} />,
    );
    expect(container.querySelector('pre')?.textContent).toBe(code);
    expect(screen.getByText('Allowed automatically')).toBeInTheDocument();
    expect(screen.queryByText(/Reliability Monitor/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(container.textContent).not.toContain('allow_auto');
  });

  it('renders nothing for a policy decision with no code to show', () => {
    const { container } = wrap(
      <PermissionPrompt request={{ ...PERMISSION, auto: true, resolved: 'allow' }} onResolve={vi.fn()} />,
    );
    expect(container.textContent).toBe('');
  });
});

describe('QuestionPrompt', () => {
  it('asks the question the model actually asked', () => {
    wrap(<QuestionPrompt question={QUESTION} onAnswer={vi.fn()} />);
    expect(screen.getByText('Which quarter should I compare against?')).toBeInTheDocument();
  });

  /* The choice answers the parked question itself (question id + option id).
     Sending the label as a new message queued behind the very turn that was
     waiting, and the question timed out unanswered. */
  it('answers the question it was asked, by option id', async () => {
    const onAnswer = vi.fn().mockResolvedValue(undefined);
    wrap(<QuestionPrompt question={QUESTION} onAnswer={onAnswer} />);
    await userEvent.click(screen.getByRole('button', { name: 'Q4' }));
    expect(onAnswer).toHaveBeenCalledWith('q1', 'q4');
  });

  it('says so when an answer could not be sent, and offers the options again', async () => {
    const onAnswer = vi.fn().mockRejectedValue(new Error('The question has expired.'));
    wrap(<QuestionPrompt question={QUESTION} onAnswer={onAnswer} />);
    await userEvent.click(screen.getByRole('button', { name: 'Q4' }));
    expect(await screen.findByText('The question has expired.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Q3' })).toBeEnabled();
  });

  it('stops offering options once answered', () => {
    wrap(<QuestionPrompt question={{ ...QUESTION, answered: 'q3' }} onAnswer={vi.fn()} />);
    expect(screen.queryByRole('button', { name: 'Q3' })).not.toBeInTheDocument();
    expect(screen.getByText(/You chose/)).toBeInTheDocument();
  });
});
