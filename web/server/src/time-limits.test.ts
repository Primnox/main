import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { githubApi, githubFetch } from './github.js';
import { openRouterKeys } from './tester-keys.js';

/* Somebody else's server that takes the call and never answers. Each had only the five minutes Node waits by itself. */

const asked: number[] = [];
const never = ((_url: unknown, init?: RequestInit) =>
  new Promise((_res, reject) => {
    init?.signal?.addEventListener('abort', () => reject(init.signal!.reason));
  })) as typeof fetch;

beforeEach(() => {
  asked.length = 0;
  const real = AbortSignal.timeout.bind(AbortSignal);
  vi.spyOn(AbortSignal, 'timeout').mockImplementation((ms) => {
    asked.push(ms);
    return real(20);
  });
  vi.stubGlobal('fetch', never);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('a service that never answers', () => {
  it('OpenRouter: each call about a key gives up', async () => {
    const keys = openRouterKeys('mgmt', never);
    await expect(keys.create('n', 1)).rejects.toThrow();
    await expect(keys.usage('h')).rejects.toThrow();
    await expect(keys.setDisabled('h', true)).rejects.toThrow();
    expect(asked).toHaveLength(3);
    expect(Math.max(...asked)).toBeLessThanOrEqual(30_000);
  });

  it('GitHub: what is said then is a sentence, because the person connecting sees it', async () => {
    const words = /GitHub took too long to answer\. Try again in a minute\./;
    await expect(githubFetch('https://github.com/x')).rejects.toThrow(words);
    await expect(githubApi('t').users.getAuthenticated()).rejects.toThrow(words);
  });

  it('GitHub: any other failure keeps its own words', async () => {
    vi.stubGlobal('fetch', async () => {
      throw new Error('no network');
    });
    await expect(githubFetch('https://github.com/x')).rejects.toThrow('no network');
  });
});
