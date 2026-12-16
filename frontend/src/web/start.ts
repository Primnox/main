/* Entry for the web build (`vite --mode web`, see .env.web).

   With the Supabase and Render addresses set (the deployed site), the person
   signs in and opens their vault (Gate.tsx); their chats then live in the
   engine (engine/engine.ts): sealed, cached in this browser, synced through
   Render. With VITE_WEB_MOCK=1 the same flow runs on in-memory twins of
   Supabase and Render, for local testing. With neither, phase 1: one person's
   chats kept in this browser. */
import './install'; // listens for the browser's one offer to install
import type { ReactNode } from 'react';
import { createElement } from 'react';
import { SessionStore } from '../../../web/client/src/auth/session';
import { MockAuthClient, SupabaseAuthClient, supabase } from '../../../web/client/src/auth/supabase';
import { config, isConfigured } from '../../../web/client/src/config';
import { fetchTesterUsage } from '../../../web/client/src/model/testerCredit';
import { AccountRoutes } from './account';
import { WebBackend, install, type Handles } from './backend';
import { Engine } from './engine/engine';
import { HttpRecordsApi, MemoryLiveHub, MemoryRecordsApi, idbCache, memoryCache, supabaseLive } from './engine/io';
import { Session, httpVaultApi, memoryVaultApi } from './engine/session';
import { WebGate, readRecovery } from './Gate';
import { indexedDbKV, memoryKV, type KV } from './store';
import { Files, memoryBlobs, supabaseBlobs } from './files';
import { httpAdminApi, memoryAdminApi } from './admin';
import { fetchJevStatus, httpNotice, memoryNotice, sendTurnStat } from './beta';

// Some private windows have no IndexedDB; then nothing outlasts the tab.
const hasIdb = () => typeof indexedDB !== 'undefined';
const browserKV = () => (hasIdb() ? indexedDbKV() : memoryKV());

/** Drafts and the like, kept apart for each account that uses this browser. */
function accountKV(kv: KV, uid: string): KV {
  const k = (key: string) => `${uid}:${key}`;
  return {
    // Kept under one name for everybody until December 2026, readable by whoever signed in
    // next: taken once (the engine keeps only this account's), then removed.
    async get<T>(key: string) {
      const old = await kv.get<T>(key);
      if (old !== undefined) await kv.del(key);
      return (await kv.get<T>(k(key))) ?? old;
    },
    set: (key, v) => kv.set(k(key), v),
    del: (key) => kv.del(k(key)),
  };
}

export function startWebBackend(): WebBackend {
  const backend = new WebBackend({ kv: browserKV() });
  install(backend);
  return backend;
}

export async function bootWeb(render: (node: ReactNode) => void, app: ReactNode): Promise<void> {
  const mock = import.meta.env.VITE_WEB_MOCK === '1';
  if (!mock && !isConfigured()) {
    startWebBackend();
    render(app);
    return;
  }

  // Before supabase-js reads (and clears) the link's #: was this a reset link, and did it work?
  const recovery = readRecovery(window.location);
  const auth = new SessionStore(mock ? new MockAuthClient() : new SupabaseAuthClient());
  const session = new Session(auth, mock ? memoryVaultApi() : httpVaultApi(config.renderApiBase, auth), {
    renderApiBase: mock ? '' : config.renderApiBase,
    betaEscrow: config.betaEscrow,
  });
  const mockServer = mock ? { api: new MemoryRecordsApi(), hub: new MemoryLiveHub(), blobs: memoryBlobs() } : null;

  // One fetch/WebSocket hook for the whole visit; what answers it changes once
  // the vault is open.
  let current: Handles = new AccountRoutes(auth);
  install({
    handle: (m, u, b) => current.handle(m, u, b),
    get bus() {
      return current.bus;
    },
  });
  await session.init();

  const onUnlocked = async () => {
    await session.claimBetaCredit();
    const uid = session.userId ?? 'anon';
    const engine = new Engine({
      dek: session.key,
      api: mockServer?.api ?? new HttpRecordsApi(config.renderApiBase, auth.accessToken),
      live: mockServer ? mockServer.hub.channel() : supabaseLive(supabase(), uid),
      cache: mock || !hasIdb() ? memoryCache() : idbCache(uid),
      kv: accountKV(browserKV(), uid),
      onSaving: (ok) => window.dispatchEvent(new CustomEvent('primnox:saving', { detail: ok })),
      keys: { load: () => session.loadKeys(), save: (p, a) => session.saveKeys(p, a) },
    });
    // Signed out in another tab (or the session was ended): close this one too, so
    // chats don't stay on screen. What was typed is kept in this browser, sealed.
    let leaving = false;
    auth.subscribe(() => {
      if (leaving || auth.getSnapshot().session) return;
      leaving = true;
      void engine.persist().finally(() => window.location.reload());
    });
    const backend = new WebBackend({
      store: engine,
      account: { email: () => auth.getSnapshot().session?.email ?? null, signOut: async () => {
        leaving = true;
        await engine.forget();
        await session.signOut();
      } },
      encryption: { mode: () => session.mode, setPassphrase: (p) => session.setPassphrase(p) },
      // Whoever signs in next starts at the start, not in the settings this one left open.
      onSignedOut: () => {
        window.history.replaceState(null, '', '/');
        window.location.reload();
      },
      testerUsage: () => fetchTesterUsage({ base: mock ? '' : config.renderApiBase, accessToken: auth.accessToken }),
      admin: mock
        ? memoryAdminApi(() => auth.getSnapshot().session?.email ?? null)
        : httpAdminApi(config.renderApiBase, auth.accessToken),
      sendSignInLink: (email) => auth.sendSignInLink(email, `${window.location.origin}/?invite=1`),
      betaNotice: mock ? memoryNotice() : httpNotice(config.renderApiBase, auth.accessToken),
      reportTurn: mock ? undefined : (stat) => void sendTurnStat(config.renderApiBase, auth.accessToken, stat),
      jevStatus: mock ? undefined : () => fetchJevStatus(config.renderApiBase, auth.accessToken),
      claimCredit: async () => {
        const why = await session.claimBetaCredit();
        engine.reloadKeys();
        return why;
      },
      // Sealed here, stored in Supabase Storage (the person's own folder).
      files: new Files(
        mockServer?.blobs ??
          supabaseBlobs({
            url: config.supabaseUrl,
            anonKey: config.supabaseAnonKey,
            userId: () => session.userId,
            accessToken: auth.accessToken,
          }),
        () => session.key,
      ),
    });
    current = backend;
    await backend.handle('GET', new URL('https://backend.primnox.invalid/health'), undefined);
    console.info(
      `[primnox web] opened ${engine.conversations.size} chats from ${engine.stats.rows} cached rows in ${engine.stats.openMs} ms`,
    );
  };
  render(createElement(WebGate, { client: session, onUnlocked, recovery, children: app }));
}
