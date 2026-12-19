/* Which build this is. The web build (`vite --mode web`, .env.web) runs this
   same interface with its backend in the page (src/web/backend.ts), so the few
   places that differ ask here instead of guessing from the address. */
/** Built for the browser: Primnox Web, or a browser tab using a PC through it. */
export const IN_BROWSER = import.meta.env.VITE_PRIMNOX_WEB === '1';

/* Remote control (web/remote/): this tab shows one of the person's PCs, so the
   interface is the desktop's, answered by that PC. Read once at load, which is
   why switching in or out reloads the page (web/remote/pairings.ts, USING). */
export const IS_REMOTE = IN_BROWSER && (() => {
  try {
    return !!localStorage.getItem('primnox.remote.use');
  } catch {
    return false;
  }
})();

/** Primnox Web with its own backend in the page: what the browser build is unless it is using a PC. */
export const IS_WEB = IN_BROWSER && !IS_REMOTE;
