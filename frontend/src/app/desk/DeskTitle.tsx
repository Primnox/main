/* The coloured head of a window, with its drawing: what makes one belong to the desk.
 * The surface around it carries the class `pnx-window`. */
import type { ReactNode } from 'react';
import { DialogTitle } from '@fluentui/react-components';
import { COLOURS, INK } from './colours';
import { DeskArt } from './DeskArt';

export function DeskTitle({ hue = 1, drawn = 0, small, seed, children }: { hue?: number; drawn?: number; small?: boolean; seed?: string; children: ReactNode }) {
  return (
    <DialogTitle className="pnx-window-head" data-small={small || undefined} style={{ backgroundColor: COLOURS[hue % COLOURS.length], color: INK }}>
      <DeskArt seed={seed ?? (typeof children === 'string' ? children : 'window')} drawn={drawn} />
      <span>{children}</span>
    </DialogTitle>
  );
}
