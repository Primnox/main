import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { LimitsView, refillsIn } from '../src/app/UsagePanel';

const at = (ms: number) => new Date(Date.UTC(2026, 11, 18, 18, 0) + ms).toISOString();
const now = Date.UTC(2026, 11, 18, 18, 0);

describe('the limits on what can be sent', () => {
  afterEach(cleanup);

  it('says when a limit refills in words', () => {
    expect(refillsIn(at(3 * 3600_000 + 58 * 60_000), now)).toBe('in 3 h 58 min');
    expect(refillsIn(at(45 * 60_000), now)).toBe('in 45 min');
    expect(refillsIn(at(6 * 86400_000 + 3600_000), now)).toBe('in 6 days');
    expect(refillsIn(at(-5000), now)).toBe('any moment now');
    expect(refillsIn('not a date', now)).toBe('');
  });

  it("shows a subscription's limits and today's spend, and nothing when there are none", () => {
    const { container } = render(
      <FluentProvider theme={webLightTheme}>
        <LimitsView
          limits={{
            quotas: [{ profile: 'Antigravity', limits: [{ group: 'Gemini Models', name: 'Weekly', window: 'weekly', remaining: 0.879, resets_at: null }] }],
            spend: { limit: 0.25, spent: 0.06, requests: 3, unpriced: 0, allowed: 0.25, reached: false },
          }}
        />
      </FluentProvider>,
    );
    expect(screen.getByText('Antigravity · Weekly')).toBeTruthy();
    expect(screen.getByText('88% left')).toBeTruthy();
    expect(screen.getByText('$0.06 of $0.25')).toBeTruthy();
    expect(container.querySelectorAll('[role="progressbar"]').length).toBe(2);
    cleanup();
    const empty = render(<LimitsView limits={{ quotas: [], spend: { limit: 0, spent: 0, requests: 0, unpriced: 0, allowed: 0, reached: false } }} />);
    expect(empty.container.textContent).toBe('');
  });
});
