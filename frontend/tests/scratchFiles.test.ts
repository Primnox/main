/* Long tool results are saved as files (web_search-output.txt). They filled the
 * Library and search with things nobody made. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../src/lib/crs';

const row = (original_name: string, source: string) => ({ id: original_name, original_name, source });

afterEach(() => vi.unstubAllGlobals());

describe('the file list', () => {
  it('leaves out saved tool output and keeps real files', async () => {
    const assets = [
      row('web_search-output.txt', 'tool_output'),
      row('node-output.txt', 'tool_output'),
      row('deck.pptx', 'tool_output'),
      row('my-output.txt', 'upload'),
    ];
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ assets }))));
    const listed = (await api.assets()).assets.map((a) => a.original_name);
    expect(listed).toEqual(['deck.pptx', 'my-output.txt']);
  });
});
