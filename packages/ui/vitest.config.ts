import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

/* The package has no build of its own — both apps compile `src` from source
   through their own Vite. So the test runner uses the same transform they do
   (Vite's own for TS, the React plugin for JSX) rather than a second toolchain
   that could accept code Vite would reject.

   No `resolve.alias` for `react`: the package now carries its own copy in
   devDependencies and declares it as a peer, so Node resolution finds exactly
   one React. tsconfig.json's `paths` are a typecheck-time concern and stay as
   they are — they point at the consuming apps' `@types` and are untouched. */
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: ['./tests/setup.ts'],
    include: ['tests/**/*.test.{ts,tsx}'],
    restoreMocks: true,
  },
});
