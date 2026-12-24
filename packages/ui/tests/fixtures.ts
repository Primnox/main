/* Fixtures built out of the package's own exported types.
 *
 * Every helper's return type is the real type, not a structural stand-in, so a
 * field added to one of them breaks compilation here
 * instead of letting the tests keep asserting against a shape the app no
 * longer produces. That is the whole reason these are typed rather than
 * `any` — a fixture that cannot go stale is worth more than a shorter file.
 */
import type { PermissionRequest, ScrubItem, UserQuestion } from '../src/types';

export function makePermission(overrides: Partial<PermissionRequest> = {}): PermissionRequest {
  return {
    id: 'p1',
    action: 'shell.run',
    detail: 'Run `pytest -q` inside the sandbox.',
    options: [
      { id: 'allow_once', label: 'Allow once' },
      { id: 'allow_turn', label: 'Allow for this turn' },
      { id: 'deny', label: 'Decline' },
    ],
    auto: false,
    resolved: null,
    ...overrides,
  };
}

export function makeQuestion(overrides: Partial<UserQuestion> = {}): UserQuestion {
  return {
    id: 'q1',
    question: 'Which spreadsheet did you mean?',
    options: [
      { id: 'a', label: 'budget.xlsx' },
      { id: 'b', label: 'forecast.xlsx' },
    ],
    answered: null,
    ...overrides,
  };
}

export function makeScrubItem(overrides: Partial<ScrubItem> = {}): ScrubItem {
  return { original: 'ada@example.com', placeholder: '[EMAIL_1]', label: 'email', ...overrides };
}
