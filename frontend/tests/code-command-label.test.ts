import { describe, expect, it } from 'vitest';
import { commandLabel } from '../src/app/code/commandLabel';
import { reviewPrompt } from '../src/app/code/reviewPrompt';
import { COMMANDS } from '../src/app/code/CodeComposer';

describe('commandLabel', () => {
  it('names each /review target', () => {
    expect(commandLabel(reviewPrompt({ kind: 'commit', sha: '2df0b7010bfcd44f', subject: 'x' }))).toEqual({ name: 'review', detail: 'commit 2df0b70' });
    expect(commandLabel(reviewPrompt({ kind: 'base', branch: 'main' }))).toEqual({ name: 'review', detail: 'against main' });
    expect(commandLabel(reviewPrompt({ kind: 'uncommitted' }))).toEqual({ name: 'review', detail: 'uncommitted changes' });
    expect(commandLabel(reviewPrompt({ kind: 'custom', instructions: 'check auth' }))).toEqual({ name: 'review', detail: 'check auth' });
  });

  it('names a built-in prompt command and keeps what was added', () => {
    const test = COMMANDS.find((c) => c.name === 'test')!.prompt!;
    expect(commandLabel(test)).toEqual({ name: 'test', detail: '' });
    expect(commandLabel(`${test}\n\nonly the parser`)).toEqual({ name: 'test', detail: 'only the parser' });
  });

  it('leaves ordinary requests alone', () => {
    expect(commandLabel('Review my plan for the parser')).toBeNull();
    expect(commandLabel('Add a subtract function')).toBeNull();
  });
});
