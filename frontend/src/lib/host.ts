/* What @primnox/ui needs from the app it is mounted in, answered for the
 * desktop.
 *
 * The shared components stopped importing `api` directly because there is more
 * than one backend behind them now: this app talks to a loopback HTTP server,
 * the web client talks to an encrypted coordination plane. Neither component
 * should know which. So each app names its own answers once, here, and the
 * components read them off context.
 *
 * Every method is a straight pass-through to the client in crs.ts — no method
 * is a no-op on the desktop, because the loopback server implements all of
 * them. If one ever cannot be served, it belongs at this seam rather than
 * inside a component branching on which app it is in.
 */
import type { UiHost } from '@primnox/ui';
import { API, api } from './crs';

/* Frozen at module scope rather than built in a render, so the context value
   is referentially stable: a fresh object literal each render would re-render
   every consumer of HostContext on every parent render, for no change. */
export const desktopHost: UiHost = {
  apiBase: API,
  retry: api.retry,
  resolvePermission: api.resolvePermission,
  /* One route serves both: the backend exposes `/permissions/{id}` and a
     question's id is a job id it resolves the same way. That is a fact about
     this transport, not about the two being the same thing — the reducer and
     the UI keep them apart — so the mapping is stated here rather than left
     for a component to assume. */
  answerQuestion: api.resolvePermission,
  workspace: api.workspace,
  revert: api.revert,
  preview: api.preview,
  assetVersions: api.assetVersions,
  revertAsset: api.revertAsset,
};
