import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { PermissionCard } from '../src/app/views/CodeView';

const card = (code: string) =>
  render(
    <FluentProvider theme={webLightTheme}>
      <PermissionCard
        item={{ k: 'permission', id: 'j1', action: 'code_run', detail: '', code, options: [{ id: 'allow_once', label: 'Run' }], resolved: null }}
        onAnswer={vi.fn(async () => undefined)}
      />
    </FluentProvider>,
  );

describe('the approval card for a command', () => {
  it('says what a destructive command would do, before it runs', () => {
    card('git reset --hard HEAD~3');
    expect(screen.getByText(/Throws away changes that are not committed/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Run' })).toBeInTheDocument();
  });

  it('lets the command be copied, and says nothing extra about an ordinary one', () => {
    card('npm test');
    expect(screen.getByRole('button', { name: 'Copy command' })).toBeInTheDocument();
    expect(screen.queryByText(/Deletes|Throws away|Overwrites/)).not.toBeInTheDocument();
  });

  it('shows a question left open by an interrupted request as not answered, with no buttons', () => {
    render(
      <FluentProvider theme={webLightTheme}>
        <PermissionCard
          item={{ k: 'permission', id: 'j1', action: 'code_run', detail: 'Run this command in the project folder: Run the tests', code: 'pytest', options: [{ id: 'allow_once', label: 'Run' }], resolved: null }}
          onAnswer={vi.fn(async () => undefined)}
          expired
        />
      </FluentProvider>,
    );
    expect(screen.getByText(/Not answered · Run the tests/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Run' })).not.toBeInTheDocument();
  });
});
