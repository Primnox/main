/* Prism's extra language packs register themselves on a global `Prism`.
 * prism-react-renderer bundles its own Prism instance, so that instance is
 * made the global before any pack loads — this module exists only so its
 * side effect runs first (see prism-languages.ts's import order). */
import { Prism } from 'prism-react-renderer';

(globalThis as unknown as { Prism: typeof Prism }).Prism = Prism;
