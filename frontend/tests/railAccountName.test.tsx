import { render, screen } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { describe, expect, it } from 'vitest';
import { FluentRail } from '@primnox/ui';

describe('rail account row', () => {
  it('shows the first name, keeps the full name as the accessible name', () => {
    render(
      <FluentProvider theme={webDarkTheme}>
        <FluentRail activeView="chats" onNavigate={() => {}} accountName="Ada Lovelace King" connected />
      </FluentProvider>,
    );
    expect(screen.getByRole('button', { name: /Ada Lovelace King — account menu/ })).toBeTruthy();
    expect(screen.queryByText('Ada Lovelace King')).toBeNull();
    expect(screen.getByText('Ada')).toBeTruthy();
  });
});
