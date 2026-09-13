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
  },
  // Serving from source means Vite reads files above its own root, which it
  // refuses by default. The repo root is the narrowest allowance that covers
  // packages/ui without opening the filesystem generally.
  server: { port: 5273, strictPort: true, fs: { allow: [repoRoot] } },
  build: {
    rollupOptions: {
      input: {
        main: 'index.html',
        proto: 'proto.html',
        // The full Fluent rewrite, built in isolation with mock data so the
        // real (backend-wired) `main` entry keeps working the whole time.
        // Wiring it to the real backend and retiring `main` is a deliberate
        // later step, not this one.
        newapp: 'newapp.html',
      },
    },
  },
})
