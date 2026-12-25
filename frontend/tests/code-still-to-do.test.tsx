import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { StillToDo } from '../src/app/code/StillToDo';
import type { Task } from '../src/app/code/SessionPanes';

const show = (open: Task[], onCarryOn?: () => void) => render(<FluentProvider theme={webLightTheme}><StillToDo open={open} onCarryOn={onCarryOn} /></FluentProvider>);

it('names what was left open, and a press goes on with it', () => {
  const on = vi.fn();
  show([{ text: 'Run the tests', status: 'active' }, { text: 'Update the docs', status: 'todo' }], on);
  expect(screen.getByText('2 things are still to do')).toBeInTheDocument();
  expect(screen.getByText('Run the tests')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Carry on' }));
  expect(on).toHaveBeenCalledOnce();
});

it('says nothing when nothing is left', () => {
  show([]);
  expect(screen.queryByRole('region', { name: 'Still to do' })).toBeNull();
});
