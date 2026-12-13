/* Which build this is. The web build (`vite --mode web`, .env.web) runs this
   same interface with its backend in the page (src/web/backend.ts), so the few
   places that differ ask here instead of guessing from the address. */
export const IS_WEB = import.meta.env.VITE_PRIMNOX_WEB === '1';
