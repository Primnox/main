import { afterEach, describe, expect, it, vi } from 'vitest';
import { asFile, diagramConfig, tidy, wrapAt } from '../src/lib/diagram';

/* Mermaid draws only in a real browser, so what is held here is what is asked of it and what is done with its drawing. The drawing was
   looked at for fifteen kinds of diagram, in both themes, each saved and opened again (2027-01-01). */

const xml = (s: string) => new DOMParser().parseFromString(s, 'image/svg+xml');

/* As Mermaid 12 writes them: a group with its title, an arrow through it, a state whose words start at the left. */
const DRAWN = `<svg id="d" width="100%" xmlns="http://www.w3.org/2000/svg" style="max-width: 300px;" viewBox="0 0 300 200"><g class="root">
<g class="clusters"><g class="cluster" id="d-WEB"><rect style="" x="10" y="20" width="200" height="100"></rect><g class="cluster-label" transform="translate(60, 20)"><g><text y="-10.1">Web</text></g></g></g></g>
<g class="edgePaths"><path d="M0,0L9,9"></path></g>
<g class="nodes"><g class="node statediagram-state"><rect class="basic label-container" x="-68" y="-17" width="136" height="34"></rect><g class="label" transform="translate(-60, -9)"><text y="-10.1">Idle</text></g></g>
<g class="node default"><rect class="basic label-container" x="-68" y="-17" width="136" height="34"></rect><g class="label" transform="translate(-60, -9)"><text y="-10.1">Order</text></g></g></g></g></svg>`;

afterEach(() => vi.restoreAllMocks());

describe('what is asked of Mermaid', () => {
  it('words as text and the first step at the top, which version 12 no longer does by itself', () => {
    const c = diagramConfig('flowchart TD\n A --> B', {}, true);
    expect(c).toMatchObject({ htmlLabels: false, layout: 'dagre', look: 'classic', securityLevel: 'strict' });
  });
  it('room for the longest word, within reason', () => {
    expect(wrapAt('A[Start] --> B[Stop]')).toBe(260);
    const long = wrapAt('A["(GlicPerformActions · chrome_intelligence_proto_features.Actions)"]');
    expect(long).toBeGreaterThan(300);
    expect(wrapAt(`A[${'x'.repeat(400)}]`)).toBe(460);
  });
});

describe('the drawing', () => {
  it('is valid XML even with a <br> in it, which a picture with one is not', () => {
    const html = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><foreignObject><div xmlns="http://www.w3.org/1999/xhtml"><p>one<br>two</p></div></foreignObject></svg>';
    expect(xml(html).querySelector('parsererror')).not.toBeNull();
    expect(xml(tidy(html)).querySelector('parsererror')).toBeNull();
  });
  it('has a group’s title at its corner and over the arrows', () => {
    const svg = xml(tidy(DRAWN)).documentElement;
    const label = svg.querySelector('.cluster-label')!;
    expect(label.getAttribute('transform')).toBe('translate(24, 20)');
    const arrows = svg.querySelector('.edgePaths')!;
    expect(arrows.compareDocumentPosition(label) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // Behind the words, as wide as they are: 200 less 50 on either side.
    expect(label.previousElementSibling!.getAttribute('width')).toBe('112');
  });
  it('has a state’s words in the middle of its box, and leaves the others as they are', () => {
    const [state, other] = [...xml(tidy(DRAWN)).querySelectorAll('.node .label')];
    expect(state!.getAttribute('transform')).toBe('translate(0, -9)');
    expect(state!.querySelector('text')!.getAttribute('text-anchor')).toBe('middle');
    expect(other!.getAttribute('transform')).toBe('translate(-60, -9)');
  });
});

describe('as a file', () => {
  it('carries its size, its background and its font', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(new Uint8Array([1, 2, 3]))));
    const svg = xml(await asFile(tidy(DRAWN), '#111111')).documentElement;
    expect([svg.getAttribute('width'), svg.getAttribute('height'), svg.getAttribute('viewBox')]).toEqual(['332', '232', '-16 -16 332 232']);
    expect(svg.querySelector('rect')!.getAttribute('fill')).toBe('#111111');
    expect(svg.querySelector('style')!.textContent).toContain("url(data:font/woff2;base64,AQID)");
    expect(svg.hasAttribute('style')).toBe(false);
  });
  it('is still a file when the font can’t be had', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('', { status: 404 })));
    const { asFile: fresh, tidy: t } = await (vi.resetModules(), import('../src/lib/diagram'));
    const svg = xml(await fresh(t(DRAWN), '#ffffff'));
    expect(svg.querySelector('parsererror, style')).toBeNull();
    expect(svg.documentElement.getAttribute('width')).toBe('332');
  });
});
