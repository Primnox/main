import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { LimitsView } from '../src/app/UsagePanel';

describe('the limits on what can be sent', () => {
  afterEach(cleanup);

  it("shows today's spend, and nothing when there is no limit", () => {
    const { container } = render(
      <FluentProvider theme={webLightTheme}>
        <LimitsView limits={{ spend: { limit: 0.25, spent: 0.06, requests: 3, unpriced: 0, allowed: 0.25, reached: false } }} />
      </FluentProvider>,
    );
    expect(screen.getByText('$0.06 of $0.25')).toBeTruthy();
    expect(container.querySelectorAll('[role="progressbar"]').length).toBe(1);
    cleanup();
    const empty = render(<LimitsView limits={{ spend: { limit: 0, spent: 0, requests: 0, unpriced: 0, allowed: 0, reached: false } }} />);
    expect(empty.container.textContent).toBe('');
  });
});
