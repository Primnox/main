/// <reference types="vitest" />
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import tailwindcss from 'tailwindcss';
import autoprefixer from 'autoprefixer';

// `__dirname` is not defined when Vite loads this config as ESM (package.json
// says "type": "module"), so it is reconstructed rather than assumed.
const dir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(dir, '../..');

// base: served from the root of its own Render static site. VITE_BASE_PATH
// overrides it for hosting under a sub-path (the old GitHub Pages build used
// /primnox-chat/).
// port 5274 so it never fights the desktop v2 dev server on 5273.
// PostCSS is wired explicitly rather than via auto-discovered postcss.config.js.
export default defineConfig({
  base: process.env.VITE_BASE_PATH ?? '/',
  plugins: [react()],
  // The browsers vite 4 and 5 built for. Vite 8's own default starts at Chrome 111 and Safari 16.4,
  // so taking the upgrade alone would have left people on an older one with a blank page.
  build: { target: ['es2020', 'edge88', 'firefox78', 'chrome87', 'safari14'] },
  // The shared components are consumed as SOURCE, not as a built package: one
  // alias, no build step between editing a component and seeing it here. There
  // is no npm workspace linking `@primnox/ui` into node_modules, so this alias
  // and the matching `paths` entry in tsconfig.json are the only two places
  // that know where the package lives.
  resolve: {
    alias: {
      '@primnox/ui': path.resolve(dir, '../../packages/ui/src'),
    },
    /* Every dependency the package shares with this app, resolved from this
       app's root rather than from wherever the importing file sits.
       Two reasons, and both are load-bearing:

       Correctness — the package has its own node_modules so its test runner
       can render. Without this, resolution from inside its source finds that
       copy, and two Reacts in one bundle break hooks outright, because the
       dispatcher is module-level state.

       Resolvability — CI installs only this workspace, so nothing exists above
       packages/ui at all and Rollup cannot resolve its bare imports. That
       fails the build in CI while passing locally, which is the worst shape a
       build error can take. Keep this list in step with the package's
       third-party imports. */
    dedupe: [
      'react',
      'react-dom',
      'lucide-react',
      'motion',
      'react-markdown',
      'remark-gfm',
      '@base-ui-components/react',
      '@fluentui/react-components',
      '@fluentui/react-icons',
      '@tauri-apps/api',
      'katex',
    ],
  },
  server: {
    port: 5274,
    strictPort: true,
    // The alias points outside this Vite root, and the dev server refuses to
    // serve files outside its root unless told they are in bounds.
    fs: { allow: [repoRoot] },
  },
  css: {
    postcss: {
      plugins: [tailwindcss(), autoprefixer()],
    },
  },
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
});
