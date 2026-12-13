import { render, screen } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { describe, expect, it } from 'vitest';
import { FluentRail } from '@primnox/ui';

/* Primnox Web is for chatting; coding stays in the desktop app (ARCHITECTURE_WEB D10). */
describe('rail in the web build', () => {
  const rail = (chatOnly?: boolean) =>
    render(
      <FluentProvider theme={webDarkTheme}>
        <FluentRail activeView="chats" onNavigate={() => {}} onNewChat={() => {}} onSettings={() => {}} connected chatOnly={chatOnly} />
      </FluentProvider>,
    );

  it('has the Chat/Code switch by default', () => {
    rail();
    expect(screen.getByRole('radiogroup', { name: 'Mode' })).toBeTruthy();
  });

  it('has no Chat/Code switch when chatOnly', () => {
    rail(true);
    expect(screen.queryByRole('radiogroup', { name: 'Mode' })).toBeNull();
    expect(screen.queryByRole('radio', { name: 'Code' })).toBeNull();
  });
});
