import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));

/* The same transform and the same `@primnox/ui` alias the app builds with
   (vite.config.ts), so a test can't pass on code the real build would reject.
   jsdom setup is shared with packages/ui — tests/setup.ts is a copy of it. */
export default defineConfig({
  plugins: [react()],
  // As in vite.config.ts: src/web/skills.ts reads the desktop's skill files, above this folder.
  server: { fs: { allow: [path.resolve(here, '..')] } },
  resolve: {
    alias: { '@primnox/ui': path.resolve(here, '../packages/ui/src') },
    /* packages/ui carries its own React and Fluent for its own tests. The app
       build ends up with one copy of each (checked: one React 18.3.1 in the
       bundle); the test runner would otherwise load both, and a hook from one
       React inside the other's renderer throws "reading 'useContext'". */
    // The same list as vite.config.ts: packages/ui has no node_modules of its own.
    dedupe: ['react', 'react-dom', '@fluentui/react-components', '@fluentui/react-icons', '@tauri-apps/api',
      '@base-ui-components/react', 'lucide-react', 'motion', 'react-markdown', 'remark-gfm', 'katex'],
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./tests/setup.ts'],
    // Longer than the 5 s a single wait may take (tests/setup.ts).
    testTimeout: 20_000,
    include: ['tests/**/*.test.{ts,tsx}'],
    restoreMocks: true,
  },
});
