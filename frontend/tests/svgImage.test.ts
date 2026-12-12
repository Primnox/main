import { describe, expect, it } from 'vitest';
import { MAX_SIDE, pngScale, svgSize } from '../src/lib/svgImage';

describe('svgSize / pngScale', () => {
  it('reads the viewBox first, then width and height, then a default', () => {
    expect(svgSize('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 120" width="10" height="10"/>')).toEqual({ width: 300, height: 120 });
    expect(svgSize('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="50"/>')).toEqual({ width: 200, height: 50 });
    expect(svgSize('<svg xmlns="http://www.w3.org/2000/svg"/>')).toEqual({ width: 800, height: 600 });
  });
  it('draws at 2x, but never a canvas wider than the cap', () => {
    expect(pngScale(300, 120)).toBe(2);
    expect(pngScale(10000, 100) * 10000).toBeLessThanOrEqual(MAX_SIDE);
  });
});
