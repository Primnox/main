/* Settings › Diagnostics: how each anti-drift check has come out over the days the
 * results are kept. The numbers come from GET /drift/summary; nothing is computed
 * from anything else, so what is tested here is that every figure is shown as
 * counted, the pass rate leaves out what was not judged, and an empty record
 * says so instead of drawing a table of zeros. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, type DriftSummary } from '../src/lib/crs';
import { DiagnosticsTab } from '../src/app/settings/DiagnosticsTab';
import { SETTINGS_TABS, SettingsView } from '../src/app/views/SettingsView';

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const zero = { passed: 0, failed: 0, not_judged: 0 };

const summary = (over: Partial<DriftSummary> = {}): DriftSummary => ({
  days: 30,
  chat_checks: true,
  checks: {
    format: { ...zero }, grounded: { ...zero }, focus: { ...zero }, convention: { ...zero }, citation: { ...zero },
    answers: { passed: 12, failed: 3, not_judged: 1 },
    contradiction: { passed: 4, failed: 0, not_judged: 9 },
  },
  ...over,
});

const empty = (over: Partial<DriftSummary> = {}) =>
  summary({
    checks: {
      format: { ...zero }, grounded: { ...zero }, focus: { ...zero }, convention: { ...zero }, citation: { ...zero },
      answers: { ...zero }, contradiction: { ...zero },
    },
    ...over,
  });

function renderTab(result: DriftSummary | Error) {
  const spy = vi.spyOn(api, 'driftSummary').mockImplementation(() =>
    result instanceof Error ? Promise.reject(result) : Promise.resolve(result));
  render(
    <PrimnoxFluentProvider>
      <DiagnosticsTab />
    </PrimnoxFluentProvider>,
  );
  return spy;
}

/* A row's four figures, as shown: passed, failed, not judged, pass rate. The first cell
   is the check's name and what it means, which the row's own name already holds. */
const figuresOf = (name: RegExp) =>
  within(screen.getByRole('row', { name })).getAllByRole('cell').slice(1).map((c) => c.textContent?.trim());

describe('the Diagnostics tab', () => {
  it('is one of the settings tabs', () => {
    expect(SETTINGS_TABS).toContain('Diagnostics');
  });

  it('shows, for each check, how many passed, failed and were not judged', async () => {
    renderTab(summary());
    await screen.findByRole('table', { name: 'Check results' });
    expect(figuresOf(/Answers the question/)).toEqual(['12', '3', '1', '80%']);
    expect(figuresOf(/Agrees with the facts/)).toEqual(['4', '0', '9', '100%']);
  });

  it('leaves what was not judged out of the pass rate, and gives no rate when nothing was judged', async () => {
    renderTab(summary({
      checks: { ...summary().checks, convention: { passed: 0, failed: 0, not_judged: 5 } },
    }));
    await screen.findByRole('table', { name: 'Check results' });
    // 5 not judged and nothing else: there is no rate to give, and a dash says so.
    expect(figuresOf(/Keeps the board's convention/)).toEqual(['0', '0', '5', '—']);
  });

  it('lists every check, including the ones with nothing recorded yet', async () => {
    renderTab(summary());
    await screen.findByRole('table', { name: 'Check results' });
    for (const label of [
      'Answers the question', 'Agrees with the facts', 'About what was selected',
      "Keeps the board's convention", 'Quotes its sources correctly', 'Right length',
      'Uses only what is on the board',
    ]) {
      expect(screen.getByRole('row', { name: new RegExp(label) })).toBeInTheDocument();
    }
  });

  it('says how many days it covers', async () => {
    renderTab(summary({ days: 7 }));
    expect(await screen.findByText(/last 7 days/i)).toBeInTheDocument();
  });

  it('says "the last day" for a single day', async () => {
    renderTab(summary({ days: 1 }));
    expect(await screen.findByText(/the last day\b/i)).toBeInTheDocument();
  });

  it('asks for the days the results are kept, not a number of its own', async () => {
    const spy = renderTab(summary());
    await screen.findByRole('table', { name: 'Check results' });
    expect(spy).toHaveBeenCalledWith();
  });

  it('says plainly that nothing has been recorded yet, with no table of zeros', async () => {
    renderTab(empty());
    expect(await screen.findByText(/No checks have been recorded in the last 30 days/i)).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('explains an empty record when main-chat replies are not being checked', async () => {
    renderTab(empty({ chat_checks: false }));
    expect(await screen.findByText(/Replies in the main chat are not being checked/i)).toBeInTheDocument();
    expect(screen.getByText(/drift\.chat_checks/)).toBeInTheDocument();
  });

  it('keeps that note under the numbers when lessons have rows but the main chat is off', async () => {
    renderTab(summary({ chat_checks: false }));
    await screen.findByRole('table', { name: 'Check results' });
    expect(screen.getByText(/Replies in the main chat are not being checked/i)).toBeInTheDocument();
  });

  it('does not say it when the main chat is being checked', async () => {
    renderTab(summary({ chat_checks: true }));
    await screen.findByRole('table', { name: 'Check results' });
    expect(screen.queryByText(/not being checked/i)).not.toBeInTheDocument();
  });

  it('shows a spinner while the numbers load', () => {
    vi.spyOn(api, 'driftSummary').mockImplementation(() => new Promise(() => {}));
    render(<PrimnoxFluentProvider><DiagnosticsTab /></PrimnoxFluentProvider>);
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
  });

  it('says so when the numbers cannot be read, and tries again on request', async () => {
    const spy = vi.spyOn(api, 'driftSummary')
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce(summary());
    render(<PrimnoxFluentProvider><DiagnosticsTab /></PrimnoxFluentProvider>);
    expect(await screen.findByText(/Couldn't read the check results/i)).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /Try again/i }));
    await screen.findByRole('table', { name: 'Check results' });
    expect(spy).toHaveBeenCalledTimes(2);
  });
});

describe('api.driftSummary', () => {
  it('reads the summary route, for the default days when none is given', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(summary()), { status: 200, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetchMock);
    const got = await api.driftSummary();
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/drift\/summary$/);
    expect(got.checks.answers.passed).toBe(12);
    await api.driftSummary(90);
    expect(String(fetchMock.mock.calls[1][0])).toMatch(/\/drift\/summary\?days=90$/);
  });
});

describe('inside Settings', () => {
  it('opening the tab loads the numbers', async () => {
    const spy = vi.spyOn(api, 'driftSummary').mockResolvedValue(summary());
    render(
      <PrimnoxFluentProvider>
        <SettingsView initialTab="Diagnostics" />
      </PrimnoxFluentProvider>,
    );
    await waitFor(() => expect(spy).toHaveBeenCalled());
    expect(await screen.findByRole('table', { name: 'Check results' })).toBeInTheDocument();
  });

  it('is reachable from the tab list', async () => {
    vi.spyOn(api, 'driftSummary').mockResolvedValue(summary());
    vi.spyOn(api, 'health').mockResolvedValue({ ok: true, crs: 'CRS/1.0' } as never);
    vi.spyOn(api, 'describeSettings').mockResolvedValue({ status: { database: 'x', schema_version: 17 } } as never);
    render(
      <PrimnoxFluentProvider>
        <SettingsView />
      </PrimnoxFluentProvider>,
    );
    await userEvent.click(screen.getByRole('tab', { name: 'Diagnostics' }));
    expect(await screen.findByRole('table', { name: 'Check results' })).toBeInTheDocument();
  });
});
