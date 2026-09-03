/* QuestionBlock.
 *
 * A question is not a permission — types.ts says so explicitly, and the
 * component's own comment explains why they must not be rendered alike. The
 * rendering has always kept that promise; the answering did not. It used to
 * reach around the host and issue its own `fetch` to `/permissions/<id>`,
 * which only one of the two apps serves — so on the web build the answer went
 * to the page's own origin, 404'd, and was swallowed silently.
 *
 * `UiHost.answerQuestion` closed that seam. These tests hold it closed.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QuestionBlock } from '../src/components/QuestionBlock';
import { HostContext } from '../src/host';
import { makeHost, makeQuestion, type MockHost } from './fixtures';

function renderQuestion(q = makeQuestion(), host: MockHost = makeHost()) {
  render(
    <HostContext.Provider value={host}>
      <QuestionBlock q={q} />
    </HostContext.Provider>,
  );
  return host;
}

describe('QuestionBlock — rendering', () => {
  it('asks the question and offers every option', () => {
    renderQuestion();
    expect(screen.getByText('Which spreadsheet did you mean?')).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Answer' })).toBeInTheDocument();
    expect(screen.getAllByRole('button')).toHaveLength(2);
  });

  it('does not present itself as a permission prompt', () => {
    /* Rendering the two alike would train the habit of dismissing both, and
       the one that matters would get dismissed too. */
    renderQuestion();
    expect(screen.getByText('Primnox is asking')).toBeInTheDocument();
    expect(screen.queryByText('Permission needed')).not.toBeInTheDocument();
  });

  it('reads back the chosen option once answered', () => {
    renderQuestion(makeQuestion({ answered: 'a' }));
    expect(screen.getByText('You answered: budget.xlsx')).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'Answer' })).not.toBeInTheDocument();
  });

  it('says so plainly when a question went unanswered', () => {
    renderQuestion(makeQuestion({ answered: 'gone' }));
    expect(screen.getByText(/Not answered/)).toBeInTheDocument();
  });
});

describe('QuestionBlock — answering', () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(async () => new Response('{}', { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  it('disables every option once one is chosen, so a question is answered once', async () => {
    renderQuestion();
    await userEvent.click(screen.getByRole('button', { name: 'budget.xlsx' }));
    for (const button of screen.getAllByRole('button')) {
      expect(button).toBeDisabled();
    }
  });

  it('answers through the host, never by its own fetch', async () => {
    /* The host contract exists so a component never has to know which backend
       it is in front of. */
    const host = renderQuestion();
    await userEvent.click(screen.getByRole('button', { name: 'budget.xlsx' }));

    expect(host.answerQuestion).toHaveBeenCalledWith('q1', 'a');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('does not route a question through resolvePermission', async () => {
    /* types.ts: "Separate from PermissionRequest on purpose — see the reducer
       case for why they must not be conflated." A host is free to map both
       onto one transport; the component must not make that choice for it. */
    const host = renderQuestion();
    await userEvent.click(screen.getByRole('button', { name: 'budget.xlsx' }));
    expect(host.resolvePermission).not.toHaveBeenCalled();
  });

  it('tells the user when the answer did not land, and re-enables the options', async () => {
    /* The shape the web build hits: a host that cannot answer questions at
       all. Silence here is the worst outcome — the buttons disable, the answer
       is lost, and nothing on screen says so. */
    const host = makeHost();
    host.answerQuestion.mockRejectedValueOnce(new Error('network down'));
    renderQuestion(makeQuestion(), host);
    await userEvent.click(screen.getByRole('button', { name: 'budget.xlsx' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/network down/);
    expect(screen.getByRole('alert')).toHaveTextContent(/not recorded/i);
    for (const button of screen.getAllByRole('button')) {
      expect(button).toBeEnabled();
    }
  });

});
