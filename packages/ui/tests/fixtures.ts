/* Fixtures built out of the package's own exported types.
 *
 * Every helper's return type is the real type, not a structural stand-in, so a
 * field added to `Turn` or a narrowed `TurnStatus` breaks compilation here
 * instead of letting the tests keep asserting against a shape the app no
 * longer produces. That is the whole reason these are typed rather than
 * `any` — a fixture that cannot go stale is worth more than a shorter file.
 */
import type {
  Execution,
  PermissionRequest,
  ScrubItem,
  ToolCall,
  Turn,
  TurnError,
  UserQuestion,
} from '../src/types';
import type { UiHost } from '../src/host';
import { vi } from 'vitest';

export function makeTurn(overrides: Partial<Turn> = {}): Turn {
  return {
    id: 't1',
    status: 'completed',
    userText: 'summarise the quarterly numbers',
    assistantText: 'Revenue rose 12% quarter on quarter.',
    thinking: '',
    partial: false,
    error: null,
    plan: null,
    toolCalls: [],
    executions: [],
    workspaces: [],
    assets: [],
    permissions: [],
    questions: [],
    computer: [],
    privacyScrub: [],
    createdAt: Date.now(),
    ...overrides,
  };
}

export function makeError(overrides: Partial<TurnError> = {}): TurnError {
  return {
    code: 'unknown_failure',
    message: 'The provider returned something unusable.',
    retryable: true,
    ...overrides,
  };
}

export function makeToolCall(overrides: Partial<ToolCall> = {}): ToolCall {
  return { name: 'read_file', status: 'ok', summary: 'read notes.md', ...overrides };
}

export function makeExecution(overrides: Partial<Execution> = {}): Execution {
  return {
    id: 'x1',
    runtime: 'python',
    status: 'ok',
    summary: 'ran in 1.2s',
    output: ['done'],
    changes: null,
    artifacts: [],
    ...overrides,
  };
}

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

/** A host whose every method is a spy, so a call can be asserted on by name. */
export type MockHost = { [K in keyof UiHost]: UiHost[K] } & {
  retry: ReturnType<typeof vi.fn>;
  resolvePermission: ReturnType<typeof vi.fn>;
  answerQuestion: ReturnType<typeof vi.fn>;
  workspace: ReturnType<typeof vi.fn>;
  revert: ReturnType<typeof vi.fn>;
  preview: ReturnType<typeof vi.fn>;
  assetVersions: ReturnType<typeof vi.fn>;
  revertAsset: ReturnType<typeof vi.fn>;
};

export function makeHost(overrides: Partial<UiHost> = {}): MockHost {
  return {
    apiBase: 'http://localhost:8765',
    retry: vi.fn(async () => ({})),
    resolvePermission: vi.fn(async () => ({})),
    answerQuestion: vi.fn(async () => ({})),
    workspace: vi.fn(async () => ({})),
    revert: vi.fn(async () => ({})),
    preview: vi.fn(async () => ({})),
    assetVersions: vi.fn(async () => ({ versions: [], head: '', retention: 'history' as const })),
    revertAsset: vi.fn(async () => ({})),
    ...overrides,
  } as MockHost;
}
