import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { TaskList } from '../src/app/code/SessionPanes';

describe('a Code task list', () => {
  afterEach(cleanup);

  it('says each task’s state, not only draws it', () => {
    render(
      <FluentProvider theme={webLightTheme}>
        <TaskList
          tasks={[
            { text: 'Read the router', status: 'done' },
            { text: 'Fix the redirect', status: 'active' },
            { text: 'Run the tests', status: 'todo' },
          ]}
        />
      </FluentProvider>,
    );
    const items = screen.getAllByRole('listitem');
    expect(items.map((li) => li.querySelector('svg')?.getAttribute('aria-label'))).toEqual(['Done:', 'Working on:', 'To do:']);
  });
});
