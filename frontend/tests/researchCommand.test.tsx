import { describe, expect, it } from 'vitest';
import { SLASH_COMMANDS } from '../src/app/CommandPalette';

describe('Research slash command', () => {
  it('starts a sourced report', () => {
    const c = SLASH_COMMANDS.find((x) => x.id === 'research');
    expect(c?.template).toMatch(/report with sources/i);
  });
});
