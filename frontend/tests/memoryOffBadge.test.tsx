/* A chat with memory off says so in its header, so it is still visible after
 * the first message locks the Tools-menu switch. */
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { TopBar } from '../src/app/TopBar';

function mount(props: { memoryOff?: boolean; incognito?: boolean }) {
  render(
    <PrimnoxFluentProvider>
      <TopBar title="A chat" onOpenSearch={() => {}} contextOpen={false} onToggleContext={() => {}} {...props} />
    </PrimnoxFluentProvider>,
  );
}

describe('Memory off badge', () => {
  it('shows when memory is off', () => {
    mount({ memoryOff: true });
    expect(screen.getByText('Memory off')).toBeTruthy();
  });
  it('is absent by default', () => {
    mount({});
    expect(screen.queryByText('Memory off')).toBeNull();
  });
  it('is left to the incognito wording in an incognito chat', () => {
    mount({ memoryOff: true, incognito: true });
    expect(screen.queryByText('Memory off')).toBeNull();
  });
});
