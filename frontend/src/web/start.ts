/* Entry for the web build (`vite --mode web`, see .env.web): install the
   in-page backend before the interface makes its first request. */

import { WebBackend, install } from './backend';
import { indexedDbKV, memoryKV } from './store';

export function startWebBackend(): WebBackend {
  // Some private windows have no IndexedDB; chats then last until the tab closes.
  const kv = typeof indexedDB === 'undefined' ? memoryKV() : indexedDbKV();
  const backend = new WebBackend({ kv });
  install(backend);
  return backend;
}
