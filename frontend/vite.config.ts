import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const here = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(here, '..')

// 5273, not 5173 — v2 runs alongside v1 during the migration, and two dev
// servers fighting over one port is a needless way to lose an afternoon.
//
// proto.html is a second entry point, not a second app: it mounts the UI
// research prototypes behind a switcher so all thirteen are reachable from one
// dev server. Thirteen prototypes on thirteen ports was the alternative, and
// nobody was going to run thirteen servers to compare two components.
export default defineConfig({
  plugins: [react()],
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
      '@base-ui-components/react',
      'lucide-react',
      'motion',
      'react-markdown',
      'remark-gfm',
      // Study typesets maths with it, and the chat's markdown does too.
      'katex',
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
  build: {
    rollupOptions: {
      input: {
        main: 'index.html',
        proto: 'proto.html',
      },
    },
  },
})
