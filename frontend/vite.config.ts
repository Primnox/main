import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
// @ts-expect-error plain JavaScript: the build runs it as it is
import { pythonForTheWeb } from './python/plugin.mjs'

const here = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(here, '..')

// 5273, not 5173 — v2 runs alongside v1 during the migration, and two dev
// servers fighting over one port is a needless way to lose an afternoon.
export default defineConfig(({ mode }) => ({
  // Primnox Web makes files with a Python in the page (src/web/python). The desktop has its own.
  plugins: [react(), ...(mode === 'web' || mode === 'webmock' ? [pythonForTheWeb()] : [])],
  // The browsers vite 4 and 5 built for. Vite 8's own default starts at Chrome 111 and Safari 16.4,
  // so taking the upgrade alone would have left people on an older one with a blank page.
  build: { target: ['es2020', 'edge88', 'firefox78', 'chrome87', 'safari14'] },
  // The shared components are consumed from source, not from a built artifact:
  // one dev server, one HMR graph, no build step between editing a component
  // and seeing it. The alias points at the entry barrel; the `/*` sibling in
  // tsconfig lets a deep path resolve too, for symmetry with the type side.
  resolve: {
    alias: {
      '@primnox/ui': path.resolve(here, '../packages/ui/src'),
    },
    // ONE copy of every library both sides import. packages/ui has its own
    // node_modules (for its tests), and without this a bare import from its
    // source resolves THERE — so the bundle carried two Fluents. Contexts are
    // per copy: the app's menus, popovers and tooltips could not see
    // packages/ui's FluentProvider, portalled into <body> with no theme, and
    // rendered with no background (--colorNeutralBackground1 was empty).
    dedupe: [
      'react',
      'react-dom',
      '@fluentui/react-components',
      '@fluentui/react-icons',
      '@tauri-apps/api',
      'motion',
      // Study typesets maths with it, and the chat's markdown does too.
      'katex',
      // The web build imports web/client's sign-in, vault and sync code from
      // source. On Render only frontend/ is installed, so those imports must
      // resolve here, not in web/client/node_modules.
      '@supabase/supabase-js',
      '@scure/bip39',
      'hash-wasm',
      'uuidv7',
    ],
  },
  // Serving from source means Vite reads files above its own root, which it
  // refuses by default. The repo root is the narrowest allowance that covers
  // packages/ui without opening the filesystem generally.
  //
  // src-tauri is Rust, and its target/ holds cargo's build outputs. Watched,
  // a Tauri build running beside the dev server locked a build-script .exe
  // under the watcher and Vite died with EBUSY (measured 2026-11-23). Tauri's
  // own template ignores it for the same reason.
  server: {
    port: 5273,
    strictPort: true,
    fs: { allow: [repoRoot] },
    watch: { ignored: ['**/src-tauri/**'] },
  },
}))
