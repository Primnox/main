import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';
import { MotionGlobalConfig } from 'motion/react';

/* Layout and presence motion (app/motionKit.tsx) is skipped in tests: an
   item leaves the DOM when it is removed, as a test expects, rather than
   after its exit animation. */
MotionGlobalConfig.skipAnimations = true;

/* Everything below is a jsdom gap, not a component concession.
   jsdom implements the DOM, not the whole browser: these four APIs are ones
   real browsers have and jsdom does not, so a component that legitimately uses
   one would fail for the environment's reasons rather than its own. Stubbing
   them keeps a failure meaningful. Nothing here fakes component behaviour. */

if (!('matchMedia' in window)) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  });
}

if (!('ResizeObserver' in globalThis)) {
  (globalThis as any).ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = () => {};
}

/* jsdom declares `window.scrollTo` and then throws "Not implemented" from it.
   Motion's keyframe resolver reads it while measuring, so every animated
   component prints a stack trace that has nothing to do with the test. */
window.scrollTo = () => {};

/* jsdom ships no `navigator.clipboard`. CopyButton catches the resulting
   throw and renders "Blocked", so leaving it absent would test the failure
   path everywhere by accident. A test that wants the failure path removes
   this deliberately. */
if (!navigator.clipboard) {
  Object.defineProperty(navigator, 'clipboard', {
    writable: true,
    configurable: true,
    value: { writeText: vi.fn(async () => {}) },
  });
}

afterEach(() => {
  cleanup();
});
