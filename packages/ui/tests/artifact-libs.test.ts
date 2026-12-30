import { afterEach, describe, expect, it } from 'vitest';
import { neededArtifactLibs, setArtifactLibrarySource, stripArtifactLibTags, withOwnKits } from '../src/components/artifactLibs';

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

// The looks kit (backend/primnox2/skills/standout-looks/kit/looks.js): the skill's drawing, called and not copied.
describe('the looks kit', () => {
  const tag = '<script src="https://primnox.tech/kit/looks.js"></script>';
  afterEach(() => setArtifactLibrarySource(async () => ''));

  it('comes with its tag, and with a call when the tag was forgotten', () => {
    expect(neededArtifactLibs(tag)).toEqual(['looks']);
    expect(neededArtifactLibs("<script>Looks.sky('#top')</script>")).toEqual(['looks']);
    expect(stripArtifactLibTags(tag + '<p>x</p>')).toBe('<p>x</p>');
  });

  it('stays out of a page that means something else', () => {
    for (const page of ['<p>Looks.good to me</p>', '<p>Looks good</p>', "<script>shop.Looks.browse()</script>", "<script>const Looks = { sky() {} }; Looks.sky()</script>"]) expect(neededArtifactLibs(page), page).toEqual([]);
  });

  it('is written into a page that is saved, before what uses it', async () => {
    setArtifactLibrarySource(async (lib) => `/* ${lib} */ "</script>"`);
    const saved = await withOwnKits(`<h1>x</h1><script src="https://cdn.jsdelivr.net/npm/chart.js"></script>${tag}<script>Looks.sky('h1')</script>`);
    expect(saved).toBe('<h1>x</h1><script>/* looks */ "<\\/script>"</script><script src="https://cdn.jsdelivr.net/npm/chart.js"></script><script>Looks.sky(\'h1\')</script>');
    expect(await withOwnKits('<p>plain</p>')).toBe('<p>plain</p>');
    setArtifactLibrarySource(async () => { throw new Error('gone'); });
    expect(await withOwnKits(tag)).toBe(tag);
  });
});
