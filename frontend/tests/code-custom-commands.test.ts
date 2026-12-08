import { describe, expect, it } from 'vitest';
import { expandCommand, splitArgs } from '../src/app/code/customCommands';

describe("a project's own commands", () => {
  it('fills $ARGUMENTS, $ARGUMENTS[N] and $N', () => {
    expect(expandCommand('Fix issue $ARGUMENTS.', '123 high')).toBe('Fix issue 123 high.');
    expect(expandCommand('Make $0 in $ARGUMENTS[1].', 'Button "src/ui kit"')).toBe('Make Button in src/ui kit.');
  });

  it('appends what was typed when the command names no argument', () => {
    expect(expandCommand('Review the code.', 'only the API')).toBe('Review the code.\n\nARGUMENTS: only the API');
    expect(expandCommand('Review the code.', '')).toBe('Review the code.');
  });

  it('splits on spaces but keeps quoted words together', () => {
    expect(splitArgs(`a "b c" 'd e' f`)).toEqual(['a', 'b c', 'd e', 'f']);
  });
});
