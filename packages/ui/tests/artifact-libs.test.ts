import { describe, expect, it } from 'vitest';
import { neededArtifactLibs, stripArtifactLibTags } from '../src/components/artifactLibs';

// The motion kit (frontend/src/app/kits/motion.js) arrives like Chart.js: the page
// names it with a script tag and Primnox writes the bundled copy into the page.
describe('artifact library pack', () => {
  const page = '<script src="https://primnox.tech/kit/motion.js"></script><script>Motion.film({scenes:[]})</script>';

  it('recognises the motion kit', () => {
    expect(neededArtifactLibs(page)).toEqual(['motion']);
  });

  it('removes its tag and leaves the page script', () => {
    const out = stripArtifactLibTags(page);
    expect(out).not.toContain('primnox.tech/kit');
    expect(out).toContain('Motion.film');
  });

  it('keeps the other libraries and an unknown script as they were', () => {
    const html = page + '<script src="https://cdn.jsdelivr.net/npm/chart.js"></script><script src="https://example.com/x.js"></script>';
    expect(neededArtifactLibs(html)).toEqual(['chart', 'motion']);
    expect(stripArtifactLibTags(html)).toContain('example.com/x.js');
  });
});
