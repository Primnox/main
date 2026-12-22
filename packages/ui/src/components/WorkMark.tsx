import './work-mark.css';
import type { ToolIcon } from './toolWords';

/* The mark beside "Searching the web for “goa trains”": four small drops that take another shape for
 * each kind of work, and run from one shape to the next when the work changes. One drop thinks; a
 * comet looks; rows are read; stairs run; a square is made; drops gather what is remembered.
 *
 * Decorative: the words beside it are what is announced. Under reduced motion each shape is held
 * still (work-mark.css, last block). */
export type WorkKind = 'wait' | 'think' | 'gather' | 'look' | 'read' | 'run' | 'make';

const BY_ICON: Record<ToolIcon, WorkKind> = {
  web: 'look', search: 'look',
  page: 'read', file: 'read', folder: 'read', history: 'read',
  memory: 'gather', skill: 'gather',
  draw: 'make', slide: 'make', workspace: 'make',
  code: 'run', app: 'run', info: 'run', tool: 'run',
};
export const workKindOf = (icon: ToolIcon): WorkKind => BY_ICON[icon];

export function WorkMark({ kind, className }: { kind: WorkKind; className?: string }) {
  return (
    <span className={`pnx-wm${className ? ` ${className}` : ''}`} data-kind={kind} aria-hidden="true">
      {/* b takes its place in the shape, i does the shape's own small move. */}
      {[0, 1, 2, 3].map((n) => <b key={n}><i /></b>)}
    </span>
  );
}
