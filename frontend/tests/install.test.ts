import { expect, it, vi } from 'vitest';
import { install, installWay, onApple } from '../src/web/install';

it('knows an iPhone and an iPad from a Mac', () => {
  expect(onApple('Mozilla/5.0 (iPhone; CPU iPhone OS 19_0)', 5)).toBe(true);
  expect(onApple('Mozilla/5.0 (Macintosh; Intel Mac OS X)', 5)).toBe(true); // an iPad says it is a Mac
  expect(onApple('Mozilla/5.0 (Macintosh; Intel Mac OS X)', 0)).toBe(false);
});

it('offers a button once the browser says it can, and only once', async () => {
  expect(installWay()).toBe('none');
  const prompt = vi.fn().mockResolvedValue(undefined);
  const e = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), { prompt, userChoice: Promise.resolve({ outcome: 'accepted' }) });
  window.dispatchEvent(e);
  expect(e.defaultPrevented).toBe(true);
  expect(installWay()).toBe('ready');
  await install();
  expect(prompt).toHaveBeenCalledOnce();
  expect(installWay()).toBe('none');
});
