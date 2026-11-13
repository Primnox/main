import { createContext, useContext } from 'react';
import type { LinkKind } from '../../lib/crs';

/* "Open this": a linked task, event, note, reminder or chat, from wherever it
 * is shown. The shell (App.tsx) knows how to get to each; everything else just
 * asks. Outside a provider it does nothing, so a component shown on its own (a
 * test, a dialog) never breaks for want of a shell. */
export type OpenTarget = { kind: LinkKind; id: string; start?: string };
export const OpenItemContext = createContext<(target: OpenTarget) => void>(() => undefined);
export const useOpenItem = () => useContext(OpenItemContext);
