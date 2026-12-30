/* A page saved as a file has to work where Primnox isn't (src/app/artifactMeta.tsx). */
import { setArtifactLibrarySource } from '@primnox/ui';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { saveArtifact } from '../src/app/artifactMeta';

describe('a page saved as a file', () => {
  const saved: Blob[] = [];
  const save = async (kind: string, content: string) => {
    saved.length = 0;
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: (b: Blob) => { saved.push(b); return 'blob:x'; }, revokeObjectURL: () => undefined }));
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
    saveArtifact('Page', kind, null, content);
    await vi.waitFor(() => expect(saved).toHaveLength(1));
    return saved[0]!.text();
  };
  afterEach(() => { vi.restoreAllMocks(); setArtifactLibrarySource(async () => ''); });

  it('carries the kit it draws with: outside Primnox there is nowhere to fetch it from', async () => {
    setArtifactLibrarySource(async (lib) => `/* the ${lib} kit */`);
    const looks = await save('html', '<h1>x</h1><script src="https://primnox.tech/kit/looks.js"></script><script>Looks.sky("h1")</script>');
    expect(looks).toBe('<h1>x</h1><script>/* the looks kit */</script><script>Looks.sky("h1")</script>');
    expect(await save('html', '<script src="https://primnox.tech/kit/motion.js"></script><script>Motion.film({})</script>')).toContain('/* the motion kit */');
  });
  it('is otherwise saved as it is, and so is a document that speaks of the kit', async () => {
    setArtifactLibrarySource(async () => 'never');
    expect(await save('html', '<p>plain</p>')).toBe('<p>plain</p>');
    expect(await save('markdown', 'Call `Looks.sky()`')).toBe('Call `Looks.sky()`');
  });
});
