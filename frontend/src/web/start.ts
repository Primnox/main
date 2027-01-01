/* Entry for the web build (`vite --mode web`, see .env.web).

   With the Supabase and Render addresses set (the deployed site), the person
   signs in and opens their vault (Gate.tsx); their chats then live in the
   engine (engine/engine.ts): sealed, cached in this browser, synced through
   Render. With VITE_WEB_MOCK=1 the same flow runs on in-memory twins of
   Supabase and Render, for local testing. With neither, phase 1: one person's
   chats kept in this browser. */
import './install'; // listens for the browser's one offer to install
import type { ReactNode } from 'react';
import { askWith, rests } from '../app/teamSaid';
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
import { Files, memoryBlobs, r2Blobs, supabaseBlobs } from './files';
import { httpAdminApi, memoryAdminApi } from './admin';
import { httpDevicesApi, memoryDevicesApi } from './devices';
import { httpMachineApi } from './python/machine';
import { httpPagesApi } from './pages/look';
import { httpSharesApi, memorySharesApi } from './shares';
import { readShareLink } from '../lib/shareChat';
import { eraseAccount, forgetThem, httpAccountDeletion, memoryAccountDeletion, sayDeleted, wasDeleted } from './deleteAccount';
import { httpCredits, httpNotice, memoryCredits, memoryNotice, sendIncognito, sendTurnStat } from './beta';
import { IS_REMOTE } from '../lib/platform';
import { configureRemote, relay, setUsing } from './remote/hub';
import { RemoteBackend } from './remote/backend';
import { browserLabel, switchTo, usingNow } from './remote/using';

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
  const backend = new WebBackend({ kv: browserKV(), names: true });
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

  // What Primnox's team has to say is asked of its server, signed in or not.
  if (config.renderApiBase) askWith(() => fetch(`${config.renderApiBase}/controls`).then((r) => (r.ok ? r.json() : null)));
  // A shared chat's link: the page that reads it, for anybody, and nothing of the app. First, because its key is behind the "#" too.
  const shared = readShareLink(window.location);
  if (shared) {
    const { SharedChat } = await import('./SharedChat');
    render(createElement(SharedChat, { link: shared, base: config.renderApiBase }));
    return;
  }
  // Before supabase-js reads (and clears) the link's #: was this a reset link, and did it work?
  const recovery = readRecovery(window.location);
  const auth = new SessionStore(mock ? new MockAuthClient() : new SupabaseAuthClient());
  const inSupabase = supabaseBlobs({
    url: config.supabaseUrl,
    anonKey: config.supabaseAnonKey,
    userId: () => session.userId,
    accessToken: auth.accessToken,
  });
  const session: Session = new Session(auth, mock ? memoryVaultApi() : httpVaultApi(config.renderApiBase, auth), {
    renderApiBase: mock ? '' : config.renderApiBase,
    betaEscrow: config.betaEscrow,
    // Also where files are in R2 now: those from before the move are still in Supabase.
    emptyFiles: mock ? undefined : () => inSupabase.empty(),
    forgetHere: async (uid) => {
      if (!mock && hasIdb()) await idbCache(uid).clear();
      await accountKV(browserKV(), uid).del('drafts');
    },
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
    passThrough: (url, method, init, input) => current.passThrough?.(url, method, init, input) ?? null,
    socket: (url) => current.socket?.(url) ?? null,
  });
  await session.init();

  // Sealed here, stored in the person's own folder: Supabase Storage, or Cloudflare R2 when the build asks for it.
  const blobs = mockServer?.blobs ?? (config.files === 'r2' ? r2Blobs({ api: config.renderApiBase, accessToken: auth.accessToken, old: inSupabase }) : inSupabase);

  /** Going away by itself: signed out or deleted, so the page isn't closed under it. */
  let leaving = false;
  let opened: Engine | null = null;
  // Also for somebody who can't open the vault any more: it needs their sign-in, never the key.
  const deleteAccount = async (typed: string) => {
    const uid = session.userId;
    const email = () => auth.getSnapshot().session?.email ?? null;
    leaving = true;
    try {
      await eraseAccount(typed, mock ? memoryAccountDeletion(email) : httpAccountDeletion(config.renderApiBase, auth.accessToken), blobs);
    } catch (e) {
      leaving = false;
      throw e;
    }
    // It is gone. Nothing from here on may say otherwise, so what fails is passed over.
    if (opened) await opened.erase().catch(() => undefined);
    else if (uid && !mock && hasIdb()) {
      await idbCache(uid).clear().catch(() => undefined);
      await accountKV(browserKV(), uid).del('drafts').catch(() => undefined);
    }
    await session.signOut().catch(() => undefined);
    try {
      forgetThem(localStorage);
      sayDeleted();
    } catch {
      /* no storage in some private windows, so nothing in it either */
    }
    startAgain();
  };
  // Whoever signs in next starts at the start, not in the settings this one left open.
  const startAgain = () => {
    window.history.replaceState(null, '', '/');
    window.location.reload();
  };

  const onUnlocked = async () => {
    const uid = session.userId ?? 'anon';
    // Remote control (web/remote/): the relay is where this account's PCs are
    // found. VITE_RELAY_BASE points a local build at `npm run dev:relay`.
    configureRemote({
      base: (import.meta.env.VITE_RELAY_BASE as string | undefined) || (mock ? '' : config.renderApiBase),
      token: auth.accessToken,
      uid,
    });
    if (IS_REMOTE) {
      // This tab shows a PC: everything the interface asks goes to it, and
      // Primnox Web's own chats aren't opened at all.
      const using = usingNow();
      const through = relay();
      if (!using || using.uid !== uid || !through) {
        switchTo(null);
        return;
      }
      const remote = new RemoteBackend(through, using.device, using.name, browserLabel());
      setUsing(remote);
      current = remote;
      void remote.ensure().catch(() => undefined);
      return;
    }
    await session.claimBetaCredit();
    const engine = new Engine({
      dek: session.key,
      api: mockServer?.api ?? new HttpRecordsApi(config.renderApiBase, auth.accessToken),
      live: mockServer ? mockServer.hub.channel() : supabaseLive(supabase(), uid),
      cache: mock || !hasIdb() ? memoryCache() : idbCache(uid),
      kv: accountKV(browserKV(), uid),
      onSaving: (ok, full) => window.dispatchEvent(new CustomEvent('primnox:saving', { detail: ok ? 'ok' : full ? 'full' : 'waiting' })),
      keys: { load: () => session.loadKeys(), save: (p, a) => session.saveKeys(p, a) },
      // Not while this browser deletes the account: the page would start again before the answer, and keep what is cleared after it.
      startedOver: async () => !leaving && (await session.startedOver()),
      onStartedOver: () => {
        leaving = true;
        window.location.reload();
      },
    });
    opened = engine;
    // Signed out in another tab (or the session was ended): close this one too, so
    // chats don't stay on screen. What was typed is kept in this browser, sealed.
    auth.subscribe(() => {
      if (leaving || auth.getSnapshot().session) return;
      leaving = true;
      void engine.persist().finally(() => window.location.reload());
    });
    const backend = new WebBackend({
      names: true,
      store: engine,
      account: { email: () => auth.getSnapshot().session?.email ?? null, signOut: async () => {
        leaving = true;
        await engine.forget();
        await session.signOut();
      }, erase: deleteAccount },
      encryption: { mode: () => session.mode, setPassphrase: (p) => session.setPassphrase(p) },
      onSignedOut: startAgain,
      testerUsage: () => fetchTesterUsage({ base: mock ? '' : config.renderApiBase, accessToken: auth.accessToken }),
      admin: mock
        ? memoryAdminApi(() => auth.getSnapshot().session?.email ?? null, true)
        : httpAdminApi(config.renderApiBase, auth.accessToken),
      devices: mock ? memoryDevicesApi() : httpDevicesApi(config.renderApiBase, auth.accessToken),
      // The mock has one only when it is told where (`VITE_TRY_MACHINE`), to try this with.
      machine: mock && !import.meta.env.VITE_TRY_MACHINE ? undefined : httpMachineApi(import.meta.env.VITE_TRY_MACHINE || config.renderApiBase, auth.accessToken),
      pages: mock && !import.meta.env.VITE_TRY_PAGES ? undefined : httpPagesApi(import.meta.env.VITE_TRY_PAGES || config.renderApiBase, auth.accessToken),
      shares: mock ? memorySharesApi() : httpSharesApi(config.renderApiBase, auth.accessToken),
      sendSignInLink: (email) => auth.sendSignInLink(email, `${window.location.origin}/?invite=1`),
      betaNotice: mock ? memoryNotice() : httpNotice(config.renderApiBase, auth.accessToken),
      credits: mock ? memoryCredits() : httpCredits(config.renderApiBase, auth.accessToken),
      reportTurn: mock ? undefined : (stat) => void sendTurnStat(config.renderApiBase, auth.accessToken, stat),
      rests,
      countIncognito: mock ? undefined : (count) => void sendIncognito(config.renderApiBase, auth.accessToken, count),
      claimCredit: async (refused) => {
        const why = await session.claimBetaCredit(refused);
        engine.reloadKeys();
        return why;
      },
      files: new Files(blobs, () => session.key),
    });
    current = backend;
    await backend.handle('GET', new URL('https://backend.primnox.invalid/health'), undefined);
    console.info(
      `[primnox web] opened ${engine.conversations.size} chats from ${engine.stats.rows} cached rows in ${engine.stats.openMs} ms`,
    );
  };
  render(createElement(WebGate, { client: session, onUnlocked, recovery, onDelete: deleteAccount, said: wasDeleted(), children: app }));
}
