import { expect, it } from 'vitest';
import { joinSoftBreaks } from '../src/lib/softBreaks';

it('carries a wrapped sentence on, and leaves every other line alone', () => {
  expect(joinSoftBreaks('One sentence that\nwas wrapped.\n\nAnother.')).toBe('One sentence that was wrapped.\n\nAnother.');
  expect(joinSoftBreaks('- an item that\n  was wrapped\n- the next\n\n1. first\n2. second')).toBe('- an item that was wrapped\n- the next\n\n1. first\n2. second');
  expect(joinSoftBreaks('## Title\nwords\n| a | b |\n|-|-|\n| 1 | 2 |')).toBe('## Title\nwords\n| a | b |\n|-|-|\n| 1 | 2 |');
  expect(joinSoftBreaks('```\na\nb\n```\nafter')).toBe('```\na\nb\n```\nafter');
  expect(joinSoftBreaks('kept  \nbreak')).toBe('kept  \nbreak');
});
