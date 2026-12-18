import { describe, expect, it } from 'vitest';
import { homeShort } from '../src/app/code/paths';

describe('a folder on the start screen', () => {
  it('shows home as ~, so the part that tells folders apart is in view', () => {
    expect(homeShort('C:\\Users\\anike\\AppData\\Local\\Temp\\repo')).toBe('~\\AppData\\Local\\Temp\\repo');
    expect(homeShort('C:/Users/anike/code/app')).toBe('~/code/app');
    expect(homeShort('/home/sam/src/app')).toBe('~/src/app');
    expect(homeShort('C:\\Users\\anike')).toBe('~');
  });

  it('leaves a folder outside home as it is', () => {
    expect(homeShort('D:\\New folder\\Leonida')).toBe('D:\\New folder\\Leonida');
    expect(homeShort('C:\\Usersmith\\x')).toBe('C:\\Usersmith\\x');
  });
});
