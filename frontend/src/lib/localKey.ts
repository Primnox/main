/* The key every request to this PC's backend carries.

   The backend answers on loopback, where any program on the PC can reach it, so the desktop shell
   makes a random key at each launch and gives it to the backend and to this window alone
   (src-tauri/src/backend.rs `api_script`; the backend's side is primnox2/local_key.py). A dev build
   and Primnox Web have none, and then nothing here changes anything. */

type Holder = { __PRIMNOX_KEY__?: unknown; fetch: typeof fetch };

/** The key, taken off the window so that nothing loaded later finds it lying there. */
export function takeKey(from: Holder = globalThis as unknown as Holder): string {
  const key = from.__PRIMNOX_KEY__;
  delete from.__PRIMNOX_KEY__;
  return typeof key === 'string' && /^[0-9a-f]{64}$/.test(key) ? key : '';
}

/** Adds the key to every fetch to `api`, and to no other: the app has some two hundred calls to it,
 *  in this package and in packages/ui, and one that forgot would simply be refused. */
export function addKey(api: string, key: string, on: Holder = globalThis as unknown as Holder): void {
  if (!key) return;
  const plain = on.fetch.bind(on);
  on.fetch = (input, init) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    if (url !== api && !url.startsWith(`${api}/`)) return plain(input, init);
    const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined));
    headers.set('X-Primnox-Key', key);
    return plain(input, { ...init, headers });
  };
}

/** For `new WebSocket(url, protocols)`, where a page can set no header. */
export const socketProtocols = (key: string): string[] | undefined => (key ? ['primnox', `primnox-key.${key}`] : undefined);
