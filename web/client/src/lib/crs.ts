/* Compat shim so the ported desktop components (TurnBlock, TrackRow,
   RecoveryBlock, …) run unchanged against the web runtime.

   Desktop's crs.ts is a WebSocket client + pure-fold reducer talking to a
   loopback backend. On web that job is done by CRS/1.0-W: the browser produces
   events, seals them, and folds decrypted ones through runtime/reducer.ts.
   This module only re-exposes the `Turn` shape those components read, plus a
   mapper from the web `TurnState`.

   The shape itself no longer lives here. It is `@primnox/ui`'s `types.ts` —
   the same declarations both apps render against, so a field cannot drift on
   one side and be quietly wrong on the other. What stays is the mapper, which
   is web's alone: nothing in the package knows what a web `TurnState` is. */

import type { TurnState } from '../runtime/reducer';

export type {
  Turn,
  TurnStatus,
  TurnError,
  ToolCall,
  ScrubItem,
  Execution,
  PermissionRequest,
  UserQuestion,
  ComputerSession,
} from '@primnox/ui';

/* Re-exported rather than re-declared for the same reason as the types above.
   `COMPUTER_TOOLS` names the desktop tools whose calls TurnBlock renders as a
   timeline instead of as generic rows; web produces none of them, so the set
   is inert here — but it is the package's set that TurnBlock actually reads,
   and a second empty copy on this side would only look like it mattered. */
export { TERMINAL, COMPUTER_TOOLS } from '@primnox/ui';

import type { Turn, TurnStatus } from '@primnox/ui';

/** Map a web runtime turn to the shape the ported components read.
 *
 * Tools, permissions, assets and workspaces are folded from their own event
 * kinds and pass straight through. The rest are empty for reasons that differ,
 * and the difference matters:
 *
 *   - `thinking`, `plan`, `questions`, `executions` — CRS/1.0-W defines no
 *     event that carries them. The components are ported and correct; nothing
 *     produces their input yet.
 *   - `privacyScrub` — retired on web by design (§4.2/§4.6). The browser holds
 *     the plaintext, so there is no scrub step to mirror; `model.egress`
 *     records egress as counts instead.
 *   - `computer` — Computer Use is desktop-only.
 */
export function toTurn(t: TurnState): Turn {
  return {
    id: t.id,
    status: t.status as TurnStatus,
    userText: t.userText ?? '',
    assistantText: t.assistantText,
    thinking: '',
    partial: t.cancelled,
    error: t.error ? { ...t.error } : null,
    plan: null,
    toolCalls: t.toolCalls.map(({ name, status, arguments: args, summary }) => ({
      name,
      status,
      arguments: args,
      summary,
    })),
    executions: [],
    workspaces: t.workspaces.map((w) => ({ ...w })),
    assets: t.assets.map((a) => ({ ...a })),
    permissions: t.permissions.map((p) => ({ ...p, options: p.options.map((o) => ({ ...o })) })),
    questions: [],
    computer: [],
    privacyScrub: [],
    createdAt: t.createdAt,
  };
}
