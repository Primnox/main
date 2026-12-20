import { describe, expect, it } from 'vitest';
import { typedCommand } from '../src/app/code/typedCommand';

describe('!command in the Code box', () => {
  it('takes what follows the !', () => {
    expect(typedCommand('!npm test')).toBe('npm test');
    expect(typedCommand('  ! git status  ')).toBe('git status');
    expect(typedCommand('!python -c "print(1)"\n')).toBe('python -c "print(1)"');
  });
  it('is not a command otherwise', () => {
    expect(typedCommand('!')).toBeNull();
    expect(typedCommand('!!')).toBeNull();
    expect(typedCommand('run npm test!')).toBeNull();
    expect(typedCommand('fix the !important rule')).toBeNull();
  });
});
