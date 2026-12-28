/* The page's backend while this tab is using a PC: every request and socket
 * the desktop interface makes goes to that PC over a sealed link, unchanged.
 *
 * Primnox Web's own backend (web/backend.ts) answers the interface inside the
 * page. This one answers nothing itself: install() hands it each request
 * whole (passThrough) and each WebSocket (socket), and it sends them to the
 * PC, which makes them against its own backend on 127.0.0.1. So what shows is
 * the PC's own state: its chats, its Code sessions, its models.
 *
 * The link drops when the PC sleeps or the relay restarts. Requests made
 * then wait a little for it to come back, then fail with a sentence the
 * interface shows as it is (lib/crs.ts `json`). The event stream's CrsSocket
 * reconnects by itself, which opens a fresh tunnel. */
import { EventBus } from '../bus';
import { WEB_API } from '../backend';
import { PcLink, type RelayClient, type TunnelSocket } from './link';
import { sentOff, setSentOff } from './using';

export type RemoteState = { state: 'connecting' | 'online' | 'offline' | 'sent-off'; name: string; message: string | null };

const NO_BODY = new Set([101, 204, 205, 304]);
const WAIT_FOR_LINK_MS = 20_000;
const LOOK_AGAIN_MS = 700;

const unreachable = (name: string) =>
  `${name} isn’t reachable right now. Check it’s on and Primnox is open on it; this page keeps trying.`;

export class RemoteBackend {
  readonly bus = new EventBus();
  status: RemoteState;
  private link: PcLink | null = null;
  private linking: Promise<PcLink> | null = null;
  private retry = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private listeners = new Set<() => void>();
  /** When a link that worked went down. */
  private lostAt = 0;
  private onlineSince = 0;
  private unwatch: () => void;

  constructor(
    private relay: RelayClient,
    private device: string,
    name: string,
    private browser: string,
  ) {
    this.status = { state: 'connecting', name: name || 'Your PC', message: null };
    if (sentOff(device)) this.stayOff();
    this.unwatch = relay.subscribe(() => this.look());
  }

  /** The relay says when the PC comes on. The back-off alone found it up to half a minute later. */
  private look(): void {
    const since = this.relay.desks.find((d) => d.device === this.device)?.since ?? 0;
    const came = since !== 0 && since !== this.onlineSince;
    this.onlineSince = since;
    if (!came || !this.timer) return;
    clearTimeout(this.timer);
    this.timer = null;
    this.retry = 0;
    void this.ensure().catch(() => undefined);
  }

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private set(s: Partial<RemoteState>): void {
    this.status = { ...this.status, ...s };
    for (const fn of this.listeners) fn();
  }

  /** The link, connecting it if needed. One attempt at a time, shared by everybody waiting. */
  ensure(): Promise<PcLink> {
    if (this.link?.alive) return Promise.resolve(this.link);
    if (this.linking) return this.linking;
    if (this.status.state === 'sent-off') return Promise.reject(new Error(this.status.message ?? ''));
    this.set({ state: 'connecting' });
    const attempt = PcLink.connect(this.relay, this.device, this.browser)
      .then((link) => {
        this.link = link;
        this.retry = 0;
        this.set({ state: 'online', name: link.name || this.status.name, message: null });
        link.onDown = () => {
          if (this.link === link) this.link = null;
          if (link.sentOff) return this.stayOff();
          this.lostAt = Date.now();
          this.set({ state: 'offline', message: unreachable(this.status.name) });
          this.later();
        };
        return link;
      })
      .catch((e: Error) => {
        // The PC being off is the usual reason; the relay's own sentence says
        // so when it knows ("That PC isn't online…").
        this.set({ state: 'offline', message: e.message || unreachable(this.status.name) });
        this.later();
        throw e;
      })
      .finally(() => {
        this.linking = null;
      });
    this.linking = attempt;
    return attempt;
  }

  /** Disconnected by somebody at the PC. Everything else that ends a link is got over by itself; this isn't,
   *  or Disconnect would last a second. */
  private stayOff(): void {
    setSentOff(this.device);
    this.lostAt = 0;
    this.set({ state: 'sent-off', message: `This browser was disconnected at ${this.status.name}.` });
  }

  /** Somebody at this browser wants the PC back. */
  comeBack(): void {
    if (this.status.state !== 'sent-off') return;
    setSentOff(null);
    this.retry = 0;
    this.set({ state: 'connecting', message: null });
    void this.ensure().catch(() => undefined);
  }

  /* Back off, but keep trying: a PC waking from sleep should reappear on its own. */
  private later(): void {
    if (this.timer) return;
    const delay = Math.min(1000 * 2 ** this.retry++, 30_000);
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.ensure().catch(() => undefined);
    }, delay);
  }

  private async waitForLink(): Promise<PcLink | null> {
    const until = Date.now() + WAIT_FOR_LINK_MS;
    for (;;) {
      try {
        return await Promise.race([
          this.ensure(),
          new Promise<never>((_, reject) => setTimeout(() => reject(new Error('timeout')), Math.max(0, until - Date.now()))),
        ]);
      } catch {
        // A PC that is off is off. One that was here a moment ago is coming back (the relay restarted, the
        // Wi-Fi changed) and may be a second behind this page, so what was asked meanwhile waits for it.
        if (Date.now() >= Math.min(until, this.lostAt + WAIT_FOR_LINK_MS)) return null;
        await new Promise((r) => setTimeout(r, LOOK_AGAIN_MS));
      }
    }
  }

  /** Never used: passThrough takes every request. Kept so this is a Handles like the others. */
  async handle(): Promise<{ status: number; json: unknown }> {
    return { status: 501, json: { detail: unreachable(this.status.name) } };
  }

  passThrough(url: URL, method: string, init: RequestInit | undefined, input: RequestInfo | URL): Promise<Response> {
    return this.forward(url, method, init, input);
  }

  private async forward(url: URL, method: string, init: RequestInit | undefined, input: RequestInfo | URL): Promise<Response> {
    const { body, ctype } = await bodyOf(url, method, init, input);
    if (body && body.length > MAX_SEND) return sentence(413, 'That’s too large to send to your PC from here: the most is 8 MB. Add it in Primnox on the PC instead.');
    const link = await this.waitForLink();
    if (!link) return sentence(503, this.status.message ?? unreachable(this.status.name));
    try {
      const r = await link.request(method, url.pathname + url.search, ctype, body);
      const headers = new Headers();
      if (r.ctype) headers.set('Content-Type', r.ctype);
      if (r.disposition) headers.set('Content-Disposition', r.disposition);
      return new Response(NO_BODY.has(r.status) ? null : (r.body as BodyInit), { status: r.status, headers });
    } catch {
      return sentence(503, unreachable(this.status.name));
    }
  }

  /* Typed as a WebSocket because that is what the page's `new WebSocket` hands
     back: TunnelSocket has the part of the interface CrsSocket and the terminal use. */
  socket(raw: string): WebSocket {
    const wsBase = WEB_API.replace(/^http/, 'ws');
    const path = raw.startsWith(wsBase) ? raw.slice(wsBase.length) || '/' : '/';
    if (this.link?.alive) return this.link.socket(path) as unknown as WebSocket;
    // No link yet: a socket that opens once the link is up, or closes so its
    // owner's reconnect (CrsSocket's backoff) asks again.
    const proxy = new DeferredSocket();
    this.waitForLink().then((link) => {
      if (!link || proxy.cancelled) return proxy.fail();
      proxy.attach(link.socket(path));
    });
    return proxy as unknown as WebSocket;
  }

  close(): void {
    this.unwatch();
    if (this.timer) clearTimeout(this.timer);
    this.link?.close();
  }
}

function sentence(status: number, detail: string): Response {
  return new Response(JSON.stringify({ detail }), { status, headers: { 'Content-Type': 'application/json' } });
}

/** The relay closes a socket on a frame past 16 MiB, and a body is base64 twice over by then: a larger file
 *  cut the connection to the PC and said nothing about size. The PC's own limit is the same (connector.py). */
const MAX_SEND = 8 * 1024 * 1024;

/** The request's body as bytes, and its type: FormData keeps its boundary this way. */
async function bodyOf(url: URL, method: string, init: RequestInit | undefined, input: RequestInfo | URL) {
  if (method === 'GET' || method === 'HEAD') return { body: null, ctype: null };
  const req = input instanceof Request && !init ? input : new Request(url, { method, body: init?.body ?? null, headers: init?.headers });
  const bytes = new Uint8Array(await req.arrayBuffer());
  return { body: bytes.length ? bytes : null, ctype: req.headers.get('content-type') };
}

/** Stands in for a socket until the link exists, then passes everything through to the real tunnel. */
class DeferredSocket {
  readonly CONNECTING = 0;
  readonly OPEN = 1;
  readonly CLOSING = 2;
  readonly CLOSED = 3;
  readyState = 0;
  cancelled = false;
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  private inner: TunnelSocket | null = null;

  attach(t: TunnelSocket): void {
    this.inner = t;
    t.onopen = (e) => {
      this.readyState = 1;
      this.onopen?.(e);
    };
    t.onmessage = (e) => this.onmessage?.(e);
    t.onerror = (e) => this.onerror?.(e);
    t.onclose = (e) => {
      this.readyState = 3;
      this.onclose?.(e);
    };
  }

  fail(): void {
    if (this.readyState === 3) return;
    this.readyState = 3;
    setTimeout(() => {
      this.onerror?.(new Event('error'));
      this.onclose?.(new CloseEvent('close', { code: 1006 }));
    }, 0);
  }

  send(data: string): void {
    this.inner?.send(data);
  }

  close(): void {
    this.cancelled = true;
    if (this.inner) this.inner.close();
    else this.fail();
  }

  addEventListener(): void {}
  removeEventListener(): void {}
}
