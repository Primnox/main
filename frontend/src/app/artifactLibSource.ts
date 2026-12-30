import { setArtifactLibrarySource, type ArtifactLib } from '@primnox/ui';

/* Where the offline library pack comes from. Each file is a single
 * self-contained browser build, imported as raw text behind a dynamic import so
 * Vite splits it into its own chunk: the main bundle does not grow, and a
 * library is only fetched (from the app's own files, never the network) the
 * first time a page uses it. ArtifactFrame inlines the text into the page. */
/* Paths go through node_modules directly: several of these packages' `exports`
 * maps do not expose their dist files to a bare specifier. */
const LOADERS: Record<ArtifactLib, () => Promise<{ default: string }>> = {
  tailwind: () => import('../../node_modules/@tailwindcss/browser/dist/index.global.js?raw'),
  chart: () => import('../../node_modules/chart.js/dist/chart.umd.min.js?raw'),
  d3: () => import('../../node_modules/d3/dist/d3.min.js?raw'),
  react: () => import('../../node_modules/react/umd/react.production.min.js?raw'),
  'react-dom': () => import('../../node_modules/react-dom/umd/react-dom.production.min.js?raw'),
  babel: () => import('../../node_modules/@babel/standalone/babel.min.js?raw'),
  motion: () => import('./kits/motion.js?raw'),
  // Beside its skill, so there is one copy: a Code session takes it from there.
  looks: () => import('../../../backend/primnox2/skills/standout-looks/kit/looks.js?raw'),
};

setArtifactLibrarySource(async (lib) => (await LOADERS[lib]()).default);
