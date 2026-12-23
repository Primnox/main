/* An incognito chat's home says it is incognito: before this it greeted the
 * user exactly like a saved chat, and the only sign was the rail row. */
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ChatHome } from '../src/app/ChatHome';

const base = { accountName: 'Ada Lovelace', onResume: () => {}, onPickSuggestion: () => {}, composer: <div /> };

describe('chat home', () => {
  it('greets by name in a saved chat', () => {
    render(<PrimnoxFluentProvider><ChatHome {...base} /></PrimnoxFluentProvider>);
    expect(screen.getByRole('heading', { level: 1 }).textContent).toMatch(/^(Good (morning|afternoon|evening)|Still up|Happy New Year), Ada\.$/);
  });

  it('says an incognito chat is incognito and not saved', () => {
    render(<PrimnoxFluentProvider><ChatHome {...base} incognito /></PrimnoxFluentProvider>);
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Incognito chat');
    expect(screen.getByText(/Nothing here is saved or remembered/)).toBeTruthy();
  });
});
