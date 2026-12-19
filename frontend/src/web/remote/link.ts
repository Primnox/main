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

type LinkEnd = { frame: (data: string) => void; closed: (why: string) => void };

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
  private ready: Promise<void> | null = null;
  private readyResolve: (() => void) | null = null;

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

  /** Resolves once signed in to the relay (or straight away when it already is). */
  start(): Promise<void> {
    this.closed = false;
    if (!this.ready) {
      this.ready = new Promise((r) => (this.readyResolve = r));
      void this.connect();
    }
    return this.ready;
  }

  private async connect(): Promise<void> {
    let token = '';
    try {
      token = await this.token();
    } catch {
      /* treated as signed out below */
    }
    if (this.closed) return;
    if (!token) {
      this.error = 'Sign in to Primnox to reach your PC.';
      this.changed();
      return;
    }
    const ws = new this.Socket(this.url);
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ t: 'auth', role: 'web', token }));
    ws.onmessage = (ev) => {
      let m: Record<string, unknown>;
      try {
        m = JSON.parse(String(ev.data));
      } catch {
        return;
      }
      this.on(m);
    };
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.ws = null;
      this.connected = false;
      for (const [id, end] of this.ends) {
        this.ends.delete(id);
        end.closed('relay');
      }
      for (const [, o] of this.opening) o.reject(new Error('Primnox Web lost its connection. Trying again…'));
      this.opening.clear();
      this.changed();
      if (this.closed) return;
      const delay = Math.min(1000 * 2 ** this.retry++, 15_000);
      this.timer = setTimeout(() => void this.connect(), delay);
    };
    ws.onerror = () => ws.close();
  }

  private on(m: Record<string, unknown>): void {
    switch (m.t) {
      case 'ready':
        this.connected = true;
        this.error = null;
        this.retry = 0;
        this.readyResolve?.();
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
          this.error = msg;
          this.changed();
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
    await this.start();
    if (!this.ws || this.ws.readyState !== 1) throw new Error('Primnox Web isn’t connected yet. Try again in a moment.');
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
    this.ws?.close();
    this.ws = null;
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
    const nonce = crypto.getRandomValues(new Uint8Array(16));
    const mine = await newKey();
    const first = new Promise<string>((resolve, reject) => {
      pc.firstFrame = { resolve, reject };
    });
    pc.link = await relay.open(device, {
      frame: (data) => pc.onFrame(data),
      closed: (why) => pc.closed(why),
    });
    relay.send(pc.link, hello({ pub: b64(mine.publicRaw), nonce: b64(nonce) }));
    const reply = readHello(await withTimeout(first, 15_000, 'Your PC didn’t answer. Check Primnox is open on it.'));
    if (!reply || typeof reply.pub !== 'string' || typeof reply.nonce !== 'string') {
      pc.fail('Your PC answered with something Primnox didn’t understand. Update Primnox on it and try again.');
      throw new Error('Your PC answered with something Primnox didn’t understand. Update Primnox on it and try again.');
    }
    pc.session = await Session.make(await shared(mine.privateKey, unb64(reply.pub)), nonce, unb64(reply.nonce));
    const greeted = new Promise<Record<string, unknown>>((resolve, reject) => (pc.greeting = { resolve, reject }));
    await pc.sealAndSend({ t: 'hi', browser });
    const ready = await withTimeout(greeted, 15_000, 'Your PC didn’t finish connecting. Try again.');
    pc.name = typeof ready.name === 'string' ? ready.name : 'Your PC';
    return pc;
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

  request(method: string, path: string, ctype: string | null, body: Uint8Array | null): Promise<Reply> {
    if (this.down) return Promise.reject(new Error('down'));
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
    this.fail(why === 'offline' ? 'Your PC went offline.' : 'The link to your PC closed.');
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
    this.relay.closeLink(this.link);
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
