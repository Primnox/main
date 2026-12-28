/* Remote control, the browser's end: a socket to the relay, and sealed links
 * through it to the person's PCs.
 *
 * RelayClient is the one WebSocket to web/server's /relay. It signs in with
 * the Supabase token (in the first message: a browser can't put headers on a
 * WebSocket, and an address ends up in logs), keeps the list of this
 * account's PCs that are online, and reconnects by itself.
 *
 * PcLink is one link to one PC: a key exchange, then sealed frames. The relay
 * only links a browser to a PC on the same account, and only while remote
 * control is on at the PC; nothing else is asked of the person. It carries the
 * desktop interface's requests (`request`) and sockets (`socket`) to the PC,
 * which makes them against its own backend and sends the answers back. */
import { Session, SealError, b64, hello, newKey, readHello, shared, unb64 } from './seal';

export type DeskInfo = { device: string; name: string; since: number };

type LinkEnd = {
  frame: (data: string) => void;
  closed: (why: string) => void;
  /** Whether it is waiting for an answer, which may be a large one on a slow line. */
  busy?: () => boolean;
};

const PING_MS = 20_000;
/* A connection that died without a word (a laptop that slept, Wi-Fi to mobile) still looks open to the page,
 * and everything asked of it waits for good. So it is asked, and one that says nothing back is given up.
 * A large answer on its way holds the pong up behind it, so somebody waiting for one gets longer. */
const SILENT_MS = 10_000;
const SILENT_BUSY_MS = 120_000;
/** Heard from this recently, it is there. */
const FRESH_MS = 5_000;
/** How long opening a link waits for the relay itself, which is away for some seconds at each release. */
const RELAY_WAIT_MS = 15_000;
/** How long the relay may take to let this tab in. */
const SIGN_IN_MS = 20_000;
const UNREACHABLE = 'Primnox Web can’t reach its server right now. Check your connection; this page keeps trying.';

export function relayUrl(base: string): string {
  const b = base.replace(/\/+$/, '');
  return `${b.replace(/^http/, 'ws')}/relay`;
}

export class RelayClient {
  desks: DeskInfo[] = [];
  connected = false;
  error: string | null = null;
  private ws: WebSocket | null = null;
  private retry = 0;
  private closed = false;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private listeners = new Set<() => void>();
  private ends = new Map<string, LinkEnd>();
  private opening = new Map<string, { resolve: (link: string) => void; reject: (e: Error) => void }>();
  private started: Promise<void> | null = null;
  private waiting = new Set<{ resolve: () => void; reject: (e: Error) => void }>();
  private heard = 0;
  private pinger: ReturnType<typeof setInterval> | null = null;
  private judge: ReturnType<typeof setTimeout> | null = null;
  private hiddenAt = 0;

  constructor(
    private url: string,
    private token: () => Promise<string>,
    private Socket: typeof WebSocket = WebSocket,
  ) {}

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private changed(): void {
    for (const fn of this.listeners) fn();
  }

  /** Resolves once signed in to the relay (or straight away when it already is). Goes on trying until then. */
  start(): Promise<void> {
    this.closed = false;
    if (!this.started) {
      this.started = new Promise((resolve) => this.waiting.add({ resolve, reject: () => undefined }));
      if (typeof window !== 'undefined') {
        window.addEventListener('online', this.woke);
        document.addEventListener('visibilitychange', this.seen);
      }
      void this.connect();
    }
    return this.started;
  }

  /** Signed in to the relay now, or why not: its own words when it refused, or that it can't be reached. */
  private whenReady(): Promise<void> {
    void this.start();
    if (this.connected) return Promise.resolve();
    // Somebody is waiting: now, not when the back-off gets round to it, unless it has failed for a while.
    if (this.timer && this.retry <= 4) this.again(0);
    return new Promise((resolve, reject) => {
      const end = () => {
        clearTimeout(limit);
        this.waiting.delete(waiter);
      };
      const waiter = { resolve: () => (end(), resolve()), reject: (e: Error) => (end(), reject(e)) };
      const limit = setTimeout(
        () => waiter.reject(new Error(this.error ?? UNREACHABLE)),
        RELAY_WAIT_MS,
      );
      this.waiting.add(waiter);
    });
  }

  private refused(message: string): void {
    this.error = message;
    for (const w of [...this.waiting]) w.reject(new Error(message));
    this.changed();
  }

  private again(delay = Math.min(1000 * 2 ** this.retry++, 15_000)): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.connect();
    }, delay);
  }

  private async connect(): Promise<void> {
    let token = '';
    try {
      token = await this.token();
    } catch {
      /* none right now: tried again below */
    }
    if (this.closed) return;
    if (!token) {
      // Not the end: a token is also missing while it is being renewed or the connection is down, and a tab
      // that gave up here never listed a PC again until it was reloaded.
      this.refused('Sign in to Primnox to reach your PC.');
      this.again();
      return;
    }
    const ws = new this.Socket(this.url);
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ t: 'auth', role: 'web', token }));
    ws.onmessage = (ev) => {
      if (this.ws !== ws) return;
      this.heard = Date.now();
      let m: Record<string, unknown>;
      try {
        m = JSON.parse(String(ev.data));
      } catch {
        return;
      }
      this.on(m);
    };
    ws.onclose = () => this.lost(ws);
    ws.onerror = () => ws.close();
    // On a dead line a browser goes on opening a socket for minutes, and nothing else is tried meanwhile.
    this.quiet();
    this.judge = setTimeout(() => {
      this.lost(ws);
      ws.close();
    }, SIGN_IN_MS);
  }

  /** The connection is gone, closed or given up on. */
  private lost(ws: WebSocket): void {
    if (this.ws !== ws) return;
    this.ws = null;
    this.connected = false;
    this.desks = [];
    this.quiet();
    for (const [id, end] of [...this.ends]) {
      this.ends.delete(id);
      end.closed('relay');
    }
    for (const [, o] of this.opening) o.reject(new Error('Primnox Web lost its connection. Trying again…'));
    this.opening.clear();
    if (!this.closed) this.again();
    // Once is a blink. After that the list of PCs says so, where it went on "looking" for good.
    if (this.retry > 2) this.error ??= UNREACHABLE;
    this.changed();
  }

  private quiet(): void {
    if (this.pinger) clearInterval(this.pinger);
    if (this.judge) clearTimeout(this.judge);
    this.pinger = this.judge = null;
  }

  private busy(): boolean {
    return [...this.ends.values()].some((e) => e.busy?.());
  }

  /** Before something is asked on a line that has been quiet: the relay answers this at once, ahead of the
   *  PC's answer, so a dead line shows in seconds and not after the time a large answer may take. */
  stillThere(): void {
    if (!this.judge && !this.busy() && Date.now() - this.heard > FRESH_MS) this.check(SILENT_MS);
  }

  /** Ask whether anybody is there, and give the connection up when nothing at all comes back in time. */
  private check(limit: number): void {
    const ws = this.ws;
    if (!ws || !this.connected) return;
    const asked = Date.now();
    ws.send(JSON.stringify({ t: 'ping' }));
    if (this.judge) clearTimeout(this.judge);
    let left = ws.bufferedAmount;
    const look = () => {
      this.judge = null;
      if (this.ws !== ws || this.heard >= asked) return;
      // Still sending a large file: the question itself hasn't left yet.
      if (left > 64 * 1024 && ws.bufferedAmount < left) {
        left = ws.bufferedAmount;
        this.judge = setTimeout(look, limit);
        return;
      }
      this.lost(ws);
      ws.close();
    };
    this.judge = setTimeout(look, limit);
  }

  private woke = (): void => {
    if (this.connected) this.check(SILENT_MS);
    else if (this.timer) this.again(0);
  };

  private seen = (): void => {
    if (document.visibilityState === 'hidden') this.hiddenAt = Date.now();
    // A phone or laptop stops a page's connections some time after it is put away.
    else if (Date.now() - this.hiddenAt > 30_000) this.woke();
  };

  private on(m: Record<string, unknown>): void {
    switch (m.t) {
      case 'ready':
        this.connected = true;
        this.error = null;
        this.retry = 0;
        this.quiet();
        this.pinger = setInterval(() => {
          if (!this.judge) this.check(this.busy() ? SILENT_BUSY_MS : SILENT_MS);
        }, PING_MS);
        for (const w of [...this.waiting]) w.resolve();
        this.waiting.clear();
        this.changed();
        break;
      case 'desks':
        this.desks = Array.isArray(m.desks) ? (m.desks as DeskInfo[]) : [];
        this.changed();
        break;
      case 'opened': {
        const o = this.opening.get(String(m.device));
        if (o) {
          this.opening.delete(String(m.device));
          o.resolve(String(m.link));
        } else {
          // Nobody waits for it any more: left open, eight of these use up what a tab may have.
          this.closeLink(String(m.link));
        }
        break;
      }
      case 'error': {
        const msg = typeof m.message === 'string' ? m.message : 'Something went wrong reaching your PC.';
        const o = typeof m.device === 'string' ? this.opening.get(m.device) : undefined;
        if (o && typeof m.device === 'string') {
          this.opening.delete(m.device);
          o.reject(new Error(msg));
        } else {
          this.refused(msg);
        }
        break;
      }
      case 'from':
        this.ends.get(String(m.link))?.frame(String(m.data));
        break;
      case 'closed': {
        const id = String(m.link);
        const end = this.ends.get(id);
        this.ends.delete(id);
        end?.closed(String(m.why ?? 'closed'));
        break;
      }
    }
  }

  async open(device: string, end: LinkEnd): Promise<string> {
    await this.whenReady();
    const link = await new Promise<string>((resolve, reject) => {
      this.opening.set(device, { resolve, reject });
      this.ws!.send(JSON.stringify({ t: 'open', device }));
      setTimeout(() => {
        if (this.opening.get(device)?.resolve === resolve) {
          this.opening.delete(device);
          reject(new Error('Your PC didn’t answer. Check Primnox is open on it.'));
        }
      }, 15_000);
    });
    this.ends.set(link, end);
    return link;
  }

  send(link: string, data: string): void {
    if (this.ws?.readyState === 1) this.ws.send(JSON.stringify({ t: 'to', link, data }));
  }

  closeLink(link: string): void {
    this.ends.delete(link);
    if (this.ws?.readyState === 1) this.ws.send(JSON.stringify({ t: 'close', link }));
  }

  close(): void {
    this.closed = true;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.quiet();
    if (typeof window !== 'undefined') {
      window.removeEventListener('online', this.woke);
      document.removeEventListener('visibilitychange', this.seen);
    }
    const ws = this.ws;
    this.ws = null;
    this.connected = false;
    this.started = null;
    ws?.close();
  }
}

export type Reply = { status: number; ctype: string | null; disposition: string | null; body: Uint8Array };

type Pending = { resolve: (r: Reply) => void; reject: (e: Error) => void };

export class PcLink {
  name = '';
  onDown: ((why: string) => void) | null = null;
  private session: Session | null = null;
  private link = '';
  private nextId = 1;
  private pending = new Map<number, Pending>();
  private tunnels = new Map<string, TunnelSocket>();
  private sendChain: Promise<void> = Promise.resolve();
  private openChain: Promise<void> = Promise.resolve();
  private down = false;

  private constructor(private relay: RelayClient, readonly device: string) {}

  /** A sealed link to `device`, one of this account's PCs. */
  static async connect(relay: RelayClient, device: string, browser: string): Promise<PcLink> {
    const pc = new PcLink(relay, device);
    try {
      await pc.greet(browser);
      return pc;
    } catch (e) {
      // A link that didn't come to anything is closed. A PC that was slow to answer kept each try's, and the
      // ninth was refused until the page was reloaded.
      pc.fail(e instanceof Error ? e.message : 'The link to your PC closed.');
      throw e;
    }
  }

  private async greet(browser: string): Promise<void> {
    const nonce = crypto.getRandomValues(new Uint8Array(16));
    const mine = await newKey();
    const first = new Promise<string>((resolve, reject) => {
      this.firstFrame = { resolve, reject };
    });
    first.catch(() => undefined); // failing before anybody waits for it is no error of its own
    this.link = await this.relay.open(this.device, {
      frame: (data) => this.onFrame(data),
      closed: (why) => this.closed(why),
      busy: () => this.pending.size > 0,
    });
    this.relay.send(this.link, hello({ pub: b64(mine.publicRaw), nonce: b64(nonce) }));
    const reply = readHello(await withTimeout(first, 15_000, 'Your PC didn’t answer. Check Primnox is open on it.'));
    if (!reply || typeof reply.pub !== 'string' || typeof reply.nonce !== 'string') {
      throw new Error('Your PC answered with something Primnox didn’t understand. Update Primnox on it and try again.');
    }
    this.session = await Session.make(await shared(mine.privateKey, unb64(reply.pub)), nonce, unb64(reply.nonce));
    const greeted = new Promise<Record<string, unknown>>((resolve, reject) => (this.greeting = { resolve, reject }));
    greeted.catch(() => undefined);
    await this.sealAndSend({ t: 'hi', browser });
    const ready = await withTimeout(greeted, 15_000, 'Your PC didn’t finish connecting. Try again.');
    this.name = typeof ready.name === 'string' ? ready.name : 'Your PC';
  }

  private firstFrame: { resolve: (d: string) => void; reject: (e: Error) => void } | null = null;
  private greeting: { resolve: (m: Record<string, unknown>) => void; reject: (e: Error) => void } | null = null;

  private onFrame(data: string): void {
    if (this.firstFrame) {
      const f = this.firstFrame;
      this.firstFrame = null;
      f.resolve(data);
      return;
    }
    // Opened one at a time, in arrival order: the counters must match.
    this.openChain = this.openChain.then(async () => {
      if (!this.session || this.down) return;
      let m: Record<string, unknown>;
      try {
        m = await this.session.open(data);
      } catch (e) {
        if (e instanceof SealError) this.fail('Something on the way changed a message from your PC, so the link was closed.');
        return;
      }
      this.onMessage(m);
    });
  }

  private onMessage(m: Record<string, unknown>): void {
    switch (m.t) {
      case 'bye':
        this.sentOff = true;
        this.fail('Disconnected at your PC.');
        break;
      case 'ready':
        this.greeting?.resolve(m);
        this.greeting = null;
        break;
      case 'res': {
        const p = this.pending.get(Number(m.id));
        if (!p) return;
        this.pending.delete(Number(m.id));
        let body: Uint8Array = new Uint8Array(0);
        try {
          if (typeof m.body === 'string') body = unb64(m.body);
        } catch {
          /* an empty body */
        }
        p.resolve({
          status: Number(m.status) || 502,
          ctype: typeof m.ctype === 'string' ? m.ctype : null,
          disposition: typeof m.disposition === 'string' ? m.disposition : null,
          body,
        });
        break;
      }
      case 'ws_open':
        this.tunnels.get(String(m.id))?.opened();
        break;
      case 'ws_msg':
        if (typeof m.data === 'string') this.tunnels.get(String(m.id))?.message(m.data);
        break;
      case 'ws_close': {
        const t = this.tunnels.get(String(m.id));
        this.tunnels.delete(String(m.id));
        t?.ended(Number(m.code) || 1000);
        break;
      }
    }
  }

  private sealAndSend(obj: unknown): Promise<void> {
    // seal() takes its counter when called, so frames are sealed and sent in one queue.
    const step = this.sendChain.then(async () => {
      if (!this.session || this.down) return;
      this.relay.send(this.link, await this.session.seal(obj));
    });
    this.sendChain = step.catch(() => undefined);
    return step;
  }

  get alive(): boolean {
    return !this.down;
  }

  /** Somebody at the PC pressed Disconnect: not a connection to get back by itself. */
  sentOff = false;

  request(method: string, path: string, ctype: string | null, body: Uint8Array | null): Promise<Reply> {
    if (this.down) return Promise.reject(new Error('down'));
    this.relay.stillThere();
    const id = this.nextId++;
    return new Promise<Reply>((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      const msg: Record<string, unknown> = { t: 'req', id, method, path };
      if (ctype) msg.ctype = ctype;
      if (body && body.length) msg.body = b64(body);
      void this.sealAndSend(msg).catch((e) => {
        this.pending.delete(id);
        reject(e);
      });
    });
  }

  socket(path: string): TunnelSocket {
    const id = `t${this.nextId++}`;
    const sock = new TunnelSocket(
      (data) => void this.sealAndSend({ t: 'ws_msg', id, data }),
      () => {
        this.tunnels.delete(id);
        void this.sealAndSend({ t: 'ws_close', id });
      },
    );
    this.tunnels.set(id, sock);
    if (this.down) queueMicrotask(() => sock.ended(1006));
    else void this.sealAndSend({ t: 'ws', id, path });
    return sock;
  }

  private closed(why: string): void {
    const end = () => this.fail(why === 'offline' ? 'Your PC went offline.' : 'The link to your PC closed.');
    // What the PC said last is still being opened when the relay says that it closed the link, and that may be
    // that somebody there disconnected this browser.
    if (why === 'closed') void this.openChain.then(end);
    else end();
  }

  private fail(message: string): void {
    if (this.down) return;
    this.down = true;
    this.firstFrame?.reject(new Error(message));
    this.greeting?.reject(new Error(message));
    for (const [, p] of this.pending) p.reject(new Error(message));
    this.pending.clear();
    for (const [, t] of this.tunnels) t.ended(1006);
    this.tunnels.clear();
    if (this.link) this.relay.closeLink(this.link);
    this.onDown?.(message);
  }

  close(): void {
    this.fail('closed');
  }
}

function withTimeout<T>(p: Promise<T>, ms: number, message: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const t = setTimeout(() => reject(new Error(message)), ms);
    p.then(
      (v) => (clearTimeout(t), resolve(v)),
      (e) => (clearTimeout(t), reject(e)),
    );
  });
}

/** Just enough of the WebSocket interface for CrsSocket and the terminal pane, carried over a PcLink. */
export class TunnelSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  readonly CONNECTING = 0;
  readonly OPEN = 1;
  readonly CLOSING = 2;
  readonly CLOSED = 3;
  readyState = 0;
  binaryType: BinaryType = 'blob';
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  private listeners = new Map<string, Set<(ev: Event) => void>>();

  constructor(private out: (data: string) => void, private shut: () => void) {}

  private fire(type: string, ev: Event): void {
    const handler = (this as unknown as Record<string, ((e: Event) => void) | null>)[`on${type}`];
    handler?.call(this, ev);
    for (const fn of this.listeners.get(type) ?? []) fn(ev);
  }

  opened(): void {
    if (this.readyState !== 0) return;
    this.readyState = 1;
    this.fire('open', new Event('open'));
  }

  message(data: string): void {
    if (this.readyState === 1) this.fire('message', new MessageEvent('message', { data }));
  }

  ended(code: number): void {
    if (this.readyState === 3) return;
    this.readyState = 3;
    if (code !== 1000) this.fire('error', new Event('error'));
    this.fire('close', new CloseEvent('close', { code, wasClean: code === 1000 }));
  }

  send(data: string | ArrayBufferLike | Blob | ArrayBufferView): void {
    if (this.readyState !== 1) return;
    this.out(typeof data === 'string' ? data : '');
  }

  close(): void {
    if (this.readyState >= 2) return;
    this.readyState = 2;
    this.shut();
    setTimeout(() => this.ended(1000), 0);
  }

  addEventListener(type: string, fn: (ev: Event) => void): void {
    const set = this.listeners.get(type) ?? new Set();
    set.add(fn);
    this.listeners.set(type, set);
  }

  removeEventListener(type: string, fn: (ev: Event) => void): void {
    this.listeners.get(type)?.delete(fn);
  }
}
