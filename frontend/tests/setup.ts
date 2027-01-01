import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup, configure } from '@testing-library/react';

/* The default wait is one second. With all 138 files running side by side a dialog can take
   longer than that to open, so a different test failed each run. A wait ends as soon as it
   succeeds, so a passing run is no slower. */
configure({ asyncUtilTimeout: 5000 });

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

/* Unit tests never reach a real Primnox. Components fetch from
   http://127.0.0.1:4109, and an unmocked call (AccountTab's refresh on mount)
   only "passed" because nothing was listening there. With the app or a dev
   backend running it answered with that machine's real account, replaced the
   fixture, and five AccountTab tests failed. Assigned directly rather than via
   vi.stubGlobal, so a test's own stub followed by vi.unstubAllGlobals()
   returns here and not to the real network. A test that needs a reply stubs
   fetch itself, as most already do. */
globalThis.fetch = (async (input: RequestInfo | URL) => {
  throw new TypeError(`network is disabled in unit tests (${String(input)})`);
}) as typeof fetch;

afterEach(() => {
  cleanup();
});

/* jsdom lays nothing out: the page is 0 by 0 and nothing has an `offsetParent`. Fluent's focus library takes both for "can't be seen", so a dialog that
   opened put it on itself and not on its first button, and a quarter of a second later was hidden from screen readers and from `getByRole`. A quick test was
   over by then; on a busy computer a different one failed each run. In Chromium it is never so: 98 dialogs, on a crowded core too (2026-12-31).
   `dialogs-stay-reachable.test.tsx` watches it. */
const noLayout = Element.prototype.getBoundingClientRect;
Element.prototype.getBoundingClientRect = function (this: Element) {
  return this === document.body ? new DOMRect(0, 0, window.innerWidth, window.innerHeight) : noLayout.call(this);
};
Object.defineProperty(HTMLElement.prototype, 'offsetParent', {
  configurable: true,
  get(this: HTMLElement) {
    if (!this.isConnected || this === document.body) return null;
    for (let e: HTMLElement | null = this; e; e = e.parentElement) if (e.hidden || e.style.display === 'none') return null;
    return this.parentElement;
  },
});
