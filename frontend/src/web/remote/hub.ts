/* The one relay connection a Primnox Web tab keeps, and the PC it is using.
 *
 * start.ts configures it once the person is signed in; Settings › Account
 * (YourPcsSection) reads the list of PCs from it, and RemoteBar reads the
 * state of the PC in use. Nothing connects until something asks: a tab that
 * never opens Settings and isn't using a PC never opens a socket. */
import { RelayClient, relayUrl } from './link';
import type { RemoteBackend } from './backend';

let client: RelayClient | null = null;
let uid: string | null = null;
let using: RemoteBackend | null = null;
const listeners = new Set<() => void>();

export function configureRemote(opts: { base: string; token: () => Promise<string>; uid: string }): void {
  uid = opts.uid;
  if (!opts.base) return;
  client?.close();
  client = new RelayClient(relayUrl(opts.base), opts.token);
}

/** The relay, or null where Primnox Web has no server to reach (the mock and local-only builds). */
export function relay(): RelayClient | null {
  return client;
}

/** The signed-in account: a PC chosen in this browser is remembered for it alone. */
export function remoteUid(): string | null {
  return uid;
}

export function setUsing(backend: RemoteBackend | null): void {
  using = backend;
  for (const fn of listeners) fn();
}

export function usingBackend(): RemoteBackend | null {
  return using;
}

export function onUsingChange(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
