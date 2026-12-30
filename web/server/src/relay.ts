/* Remote control: the relay between a person's PC and their browser.

   The Primnox desktop app, signed in and with remote control switched on,
   keeps one WebSocket open to /relay ("desk"). Primnox Web opens another
   ("web"), lists that person's PCs that are online, and opens a link to one.
   From then on this file only carries `data` strings between the two ends of
   a link. They are sealed end to end with a key only the PC and the paired
   browser hold (frontend/src/web/remote/, backend/primnox2/remote/): this
   server never sees a request, a reply or a key, and could not forge one.

   Who may talk to whom is the one thing decided here: a link joins a browser
   and a PC signed in to the same account, the account read from the verified
   token and never from a message. Nothing is stored and nothing is logged
   beyond counts: a restart drops every link, and both ends reconnect.

   It lives in this process's memory, so it assumes one server instance,
   which is how Render runs the service today. Two instances would need a
   shared channel (Postgres LISTEN/NOTIFY) to find each other's sockets. */

import { randomUUID } from 'node:crypto';
import type { IncomingMessage, Server } from 'node:http';
import type { Duplex } from 'node:stream';
import { WebSocketServer, type RawData, type WebSocket } from 'ws';

export type Verify = (token: string) => Promise<{ userId: string; sessionId?: string; expiresAt?: number }>;

export interface RelayOptions {
  /** The address the relay answers at. */
  path?: string;
  /** Browser origins allowed to open a "web" socket; '*', or none named, allows any. */
  clientOrigins?: string[];
  /** How long a new socket has to say who it is. */
  authTimeoutMs?: number;
  /** How often both ends are pinged, which also keeps proxies from closing a quiet socket. */
  pingMs?: number;
  log?: (msg: string) => void;
  /** Whether a sign-in still exists (devices.ts). Asked again for as long as a socket is open. */
  sessionAlive?: (sessionId: string) => Promise<boolean>;
  /** Tells of a sign-in ended here, so its sockets close at once. Returns how to stop listening. */
  onSessionGone?: (tell: (sessionId: string) => void) => () => void;
  /** How often open sockets are checked against their sign-in. */
  recheckMs?: number;
  signedOutWords?: string;
  /** How long an end may leave a big frame unread. */
  stuckMs?: number;
  /** An account's messages a second, before its sockets are slowed. */
  perSecond?: number;
  /** How many sockets may be open that haven't said who they are. */
  maxStrangers?: number;
}

/* A request or a reply carries a file at most a few megabytes large, sealed and
   base64'd; past this the socket is closed rather than buffered. */
export const MAX_FRAME_BYTES = 16 * 1024 * 1024;
/* A sign-in is a token and a name. Nobody is known before it, so nothing bigger is read from them. */
const MAX_SIGN_IN_BYTES = 32 * 1024;
/* What may wait here for an end that isn't reading. Without a limit, one that never reads while the
   other keeps sending fills this server's memory, and everybody's connection goes with it. */
export const MAX_WAITING_BYTES = 3 * MAX_FRAME_BYTES;
/* The same for all of an account's sockets together, and for everybody's: eight tabs that stopped reading
   held 8 x 48 MB, and this server has 512 (2026-12-28). These two, the two below and inflight.ts's are one
   budget: with 80 MB each here every attack was survived alone, and all of them at once weren't. */
export const MAX_WAITING_PER_USER = 2 * MAX_FRAME_BYTES;
export const MAX_WAITING_ALL = 3 * MAX_FRAME_BYTES;
/* How long an end may leave a big frame unread before it is taken to be gone. */
const STUCK_MS = 15_000;
/* Messages begun and not finished: `ws` keeps them until they are whole. */
export const MAX_RECEIVING_PER_USER = 2 * MAX_FRAME_BYTES;
export const MAX_RECEIVING_ALL = 3 * MAX_FRAME_BYTES;
/* Sockets that haven't said who they are yet, each of which may have sent twice MAX_SIGN_IN_BYTES. */
const MAX_STRANGERS = 1000;
/* An account's messages a second. A reply streams in tens, and a terminal printing flat out in hundreds. */
const PER_SECOND = 2000;
export const MAX_DESKS_PER_USER = 4;
export const MAX_WEBS_PER_USER = 8;
export const MAX_LINKS_PER_WEB = 8;
/* A PC's name is shown in the browser; it comes from the PC and is only ever text. */
const NAME_MAX = 60;
const DEVICE_OK = /^[A-Za-z0-9_-]{8,64}$/;

type Role = 'desk' | 'web';

interface Conn {
  ws: WebSocket;
  role: Role;
  userId: string;
  alive: boolean;
  /** The sign-in it was opened with, and when its token runs out. */
  sessionId?: string;
  expiresAt?: number;
}

interface DeskConn extends Conn {
  role: 'desk';
  device: string;
  name: string;
  since: number;
}

interface WebConn extends Conn {
  role: 'web';
  links: Set<string>;
}

interface Link {
  id: string;
  userId: string;
  device: string;
  web: WebConn;
}

export interface DeskView {
  device: string;
  name: string;
  since: number;
}

function send(ws: WebSocket, msg: object): void {
  if (ws.readyState !== ws.OPEN) return;
  if (ws.bufferedAmount > MAX_WAITING_BYTES) ws.terminate();
  else ws.send(JSON.stringify(msg));
}

function parse(raw: RawData): Record<string, unknown> | null {
  try {
    const v = JSON.parse(raw.toString());
    return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

const str = (v: unknown, max = 256): string | null => (typeof v === 'string' && v.length > 0 && v.length <= max ? v : null);

/** Bytes of messages that aren't whole yet, each account's and everybody's, and whose have been here longest. */
class Receiving {
  private all = 0;
  private each = new Map<string, number>();
  private parts = new Map<WebSocket, string | undefined>(); // oldest first

  /** `whole`: the message is, or its socket has gone. */
  add(ws: WebSocket, userId: string | undefined, bytes: number, whole = false): void {
    if (whole) this.parts.delete(ws);
    else if (!this.parts.has(ws)) this.parts.set(ws, userId);
    this.all += bytes;
    if (!userId) return;
    const mine = (this.each.get(userId) ?? 0) + bytes;
    if (mine > 0) this.each.set(userId, mine);
    else this.each.delete(userId);
  }

  /** The socket to hang up on when there is too much: the account's oldest, or anybody's. Never simply the one that
      sent last: three accounts sitting on half a message each had everybody else hung up on. */
  tooMuch(userId: string | undefined): WebSocket | undefined {
    if (userId && (this.each.get(userId) ?? 0) > MAX_RECEIVING_PER_USER) {
      for (const [ws, who] of this.parts) if (who === userId) return ws;
    }
    return this.all > MAX_RECEIVING_ALL ? this.parts.keys().next().value : undefined;
  }
}

/** So many messages a second of an account's are read, with a little saved up; past that its sockets are paused, not
    closed, so what it sent still arrives. A big one counts for more: one for each 16 KB, which is 32 MB a second.
    One account that sent small messages as fast as it could kept this server from answering anybody (2026-12-28). */
class Pace {
  private left = new Map<string, { n: number; at: number }>();

  constructor(private perSecond: number) {}

  /** How many ms until this account may go on; 0 for now. */
  spend(userId: string, n: number): number {
    const now = Date.now();
    const b = this.left.get(userId) ?? { n: this.perSecond, at: now };
    b.n = Math.min(this.perSecond, b.n + ((now - b.at) / 1000) * this.perSecond) - n;
    b.at = now;
    this.left.set(userId, b);
    return b.n >= 0 ? 0 : Math.ceil((-b.n / this.perSecond) * 1000);
  }

  sweep(): void {
    for (const [k, b] of this.left) if (Date.now() - b.at > 60_000) this.left.delete(k);
  }
}

/** Two things pause a socket, a slow other end and Pace, and it may go on when neither does. */
const holds = new WeakMap<WebSocket, number>();
function hold(ws: WebSocket, by: 1 | -1): void {
  const n = (holds.get(ws) ?? 0) + by;
  holds.set(ws, n);
  if (n > 0) ws.pause();
  else if (ws.readyState === ws.OPEN) ws.resume();
}

/** Who is connected, and which links join them. Kept apart from the socket server so tests can drive it. */
export class RelayHub {
  private desks = new Map<string, Map<string, DeskConn>>();
  private webs = new Map<string, Set<WebConn>>();
  private links = new Map<string, Link>();

  constructor(
    private log: (msg: string) => void = () => {},
    private stuckMs = STUCK_MS,
  ) {}

  desksOf(userId: string): DeskView[] {
    return [...(this.desks.get(userId)?.values() ?? [])]
      .map((d) => ({ device: d.device, name: d.name, since: d.since }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  counts(): { desks: number; webs: number; links: number } {
    let desks = 0;
    let webs = 0;
    for (const m of this.desks.values()) desks += m.size;
    for (const s of this.webs.values()) webs += s.size;
    return { desks, webs, links: this.links.size };
  }

  addDesk(c: DeskConn): string | null {
    const mine = this.desks.get(c.userId) ?? new Map<string, DeskConn>();
    // The same PC coming back (a reconnect after sleep, the app restarted)
    // replaces its old socket instead of counting twice.
    const old = mine.get(c.device);
    if (!old && mine.size >= MAX_DESKS_PER_USER) {
      return `This account already has ${MAX_DESKS_PER_USER} PCs connected. Turn off remote control on one of them first.`;
    }
    if (old) this.removeDesk(old, 'replaced');
    mine.set(c.device, c);
    this.desks.set(c.userId, mine);
    this.tellWebs(c.userId);
    return null;
  }

  removeDesk(c: DeskConn, why: string): void {
    const mine = this.desks.get(c.userId);
    if (mine?.get(c.device) !== c) return;
    mine.delete(c.device);
    if (!mine.size) this.desks.delete(c.userId);
    for (const l of [...this.links.values()]) {
      if (l.userId === c.userId && l.device === c.device) {
        this.links.delete(l.id);
        l.web.links.delete(l.id);
        send(l.web.ws, { t: 'closed', link: l.id, why: 'offline' });
      }
    }
    if (why === 'replaced') c.ws.close(4000, 'replaced');
    this.tellWebs(c.userId);
  }

  addWeb(c: WebConn): string | null {
    const mine = this.webs.get(c.userId) ?? new Set<WebConn>();
    if (mine.size >= MAX_WEBS_PER_USER) {
      return 'Primnox Web is open in too many tabs on this account. Close one and try again.';
    }
    mine.add(c);
    this.webs.set(c.userId, mine);
    send(c.ws, { t: 'desks', desks: this.desksOf(c.userId) });
    return null;
  }

  removeWeb(c: WebConn): void {
    for (const id of c.links) this.closeLink(id, c.userId, 'web');
    const mine = this.webs.get(c.userId);
    mine?.delete(c);
    if (mine && !mine.size) this.webs.delete(c.userId);
  }

  private tellWebs(userId: string): void {
    const desks = this.desksOf(userId);
    for (const w of this.webs.get(userId) ?? []) send(w.ws, { t: 'desks', desks });
  }

  open(web: WebConn, device: string): void {
    const desk = this.desks.get(web.userId)?.get(device);
    if (!desk) {
      send(web.ws, { t: 'error', device, message: 'That PC isn’t online. Open Primnox on it and check remote control is on.' });
      return;
    }
    if (web.links.size >= MAX_LINKS_PER_WEB) {
      send(web.ws, { t: 'error', device, message: 'Too many links are open in this tab. Reload the page and try again.' });
      return;
    }
    const id = `lnk_${randomUUID()}`;
    const link: Link = { id, userId: web.userId, device, web };
    this.links.set(id, link);
    web.links.add(id);
    send(desk.ws, { t: 'open', link: id });
    send(web.ws, { t: 'opened', link: id, device });
  }

  /** A sealed frame from either end, passed to the other end of its link. */
  forward(from: Conn, linkId: string, data: string): void {
    const link = this.links.get(linkId);
    // Same account on both ends, always: a link id guessed or replayed from
    // another account's socket names nothing here.
    if (!link || link.userId !== from.userId) return;
    if (from.role === 'web') {
      if (link.web !== from) return;
      const desk = this.desks.get(link.userId)?.get(link.device);
      if (desk) this.pass(from.ws, desk.ws, link.userId, linkId, data);
    } else {
      if ((from as DeskConn).device !== link.device) return;
      this.pass(from.ws, link.web.ws, link.userId, linkId, data);
    }
  }

  /** Makes room for `bytes` more to wait for `to`. False when `to` itself is what has to go. */
  private roomFor(to: WebSocket, userId: string, bytes: number): boolean {
    let mine = 0;
    let all = 0;
    let fullest: WebSocket | null = null;
    const add = (c: Conn) => {
      all += c.ws.bufferedAmount;
      if (c.userId === userId) mine += c.ws.bufferedAmount;
      if (c.ws.bufferedAmount > (fullest?.bufferedAmount ?? 0)) fullest = c.ws;
    };
    for (const m of this.desks.values()) m.forEach(add);
    for (const s of this.webs.values()) s.forEach(add);
    if (mine + bytes > MAX_WAITING_PER_USER) return false;
    if (all + bytes <= MAX_WAITING_ALL) return true;
    // Everybody's room is out: whoever leaves most unread goes, not whoever is sent something next.
    if (!fullest || fullest === to) return false;
    (fullest as WebSocket).terminate();
    return true;
  }

  /** One frame on its way. An end that isn't reading while there is no more room is closed; it reconnects by itself. */
  private pass(from: WebSocket, to: WebSocket, userId: string, link: string, data: string): void {
    if (to.readyState !== to.OPEN) return;
    if (to.bufferedAmount > 0 && !this.roomFor(to, userId, data.length)) {
      to.terminate();
      return;
    }
    if (data.length < 64 * 1024) {
      send(to, { t: 'from', link, data });
      return;
    }
    // Nothing more is read from the sender until this frame has left, so an end that is slow to read
    // slows the other down, where it used to fill this server.
    hold(from, 1);
    const stuck = setTimeout(() => to.terminate(), this.stuckMs);
    to.send(JSON.stringify({ t: 'from', link, data }), () => {
      clearTimeout(stuck);
      hold(from, -1);
    });
  }

  closeLink(linkId: string, userId: string, by: Role): void {
    const link = this.links.get(linkId);
    if (!link || link.userId !== userId) return;
    this.links.delete(linkId);
    link.web.links.delete(linkId);
    if (by === 'web') {
      const desk = this.desks.get(userId)?.get(link.device);
      if (desk) send(desk.ws, { t: 'closed', link: linkId });
    } else {
      send(link.web.ws, { t: 'closed', link: linkId, why: 'closed' });
    }
  }

  /** One message from a socket that has said who it is. */
  handle(c: Conn, msg: Record<string, unknown>): void {
    const t = msg.t;
    if (t === 'ping') {
      send(c.ws, { t: 'pong' });
      return;
    }
    if (c.role === 'web') {
      const w = c as WebConn;
      if (t === 'list') send(w.ws, { t: 'desks', desks: this.desksOf(w.userId) });
      else if (t === 'open') {
        const device = str(msg.device, 64);
        if (device) this.open(w, device);
      } else if (t === 'to') {
        const link = str(msg.link);
        if (link && typeof msg.data === 'string') this.forward(w, link, msg.data);
      } else if (t === 'close') {
        const link = str(msg.link);
        if (link) this.closeLink(link, w.userId, 'web');
      }
      return;
    }
    if (t === 'to') {
      const link = str(msg.link);
      if (link && typeof msg.data === 'string') this.forward(c, link, msg.data);
    } else if (t === 'drop') {
      const link = str(msg.link);
      if (link) this.closeLink(link, c.userId, 'desk');
    }
  }
}

/** The socket side: who a new socket is, then everything it says, to the hub. */
export function attachRelay(server: Server, verify: Verify, opts: RelayOptions = {}): { hub: RelayHub; close: () => void } {
  const path = opts.path ?? '/relay';
  const log = opts.log ?? (() => {});
  const hub = new RelayHub(log, opts.stuckMs);
  const wss = new WebSocketServer({ noServer: true, maxPayload: MAX_FRAME_BYTES });
  const allowAnyOrigin = !opts.clientOrigins?.length || opts.clientOrigins.includes('*');

  const onUpgrade = (req: IncomingMessage, socket: Duplex, head: Buffer) => {
    /* Compared as text. `new URL` throws on an address like "//" or "http://[", and here, outside any
       request, that stopped the whole server: one such request from anybody, signed in or not. */
    if ((req.url ?? '').split('?', 1)[0] !== path) {
      // This is the only thing that answers upgrades, and one nobody answers stays open for good.
      socket.on('error', () => socket.destroy());
      socket.end('HTTP/1.1 404 Not Found\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');
      return;
    }
    // The one that has said nothing longest makes room. Signing in takes a moment; refusing the newcomer let
    // 1,050 silent sockets keep nearly everybody else out.
    if (strangers.size >= (opts.maxStrangers ?? MAX_STRANGERS)) {
      const oldest = strangers.values().next().value!;
      strangers.delete(oldest); // now, not when it has closed: the next one may be here before that
      oldest.terminate();
    }
    wss.handleUpgrade(req, socket, head, (ws) => accept(ws, req));
  };
  const strangers = new Set<WebSocket>(); // oldest first
  const pace = new Pace(opts.perSecond ?? PER_SECOND);
  const receiving = new Receiving();
  server.on('upgrade', onUpgrade);

  function accept(ws: WebSocket, req: IncomingMessage): void {
    let conn: Conn | null = null;
    let signingIn = false;
    let stranger = true;
    strangers.add(ws);
    /* Counted as they arrive. The length check below sees a message only once the whole of it is here, and 60
       sockets that never signed in, each with most of a 16 MB message, ended this server (2026-12-28). */
    let before = 0; // everything sent before the sign-in was accepted
    let part = 0; // of a message that isn't whole yet
    const count = (d: Buffer) => {
      part += d.length;
      receiving.add(ws, conn?.userId, d.length);
      if (stranger) before += d.length;
      if (before > 2 * MAX_SIGN_IN_BYTES) ws.terminate();
      else receiving.tooMuch(conn?.userId)?.terminate();
    };
    const counted = () => {
      receiving.add(ws, conn?.userId, -part, true);
      part = 0;
    };
    const paced = (n: number) => {
      const ms = conn ? pace.spend(conn.userId, n) : 0;
      if (!ms) return;
      hold(ws, 1);
      setTimeout(() => hold(ws, -1), ms).unref();
    };
    /** Signed in, or gone. */
    const known = () => {
      if (!stranger) return;
      stranger = false;
      strangers.delete(ws);
      before = 0;
      // What came during the check was counted as nobody's.
      receiving.add(ws, undefined, -part, true);
      if (part) receiving.add(ws, conn?.userId, part);
    };
    // First in line, before `ws` reads the same bytes and says that a message is whole.
    req.socket.prependListener('data', count);
    // A socket that never says who it is is closed, so a scan can't hold sockets open.
    const timer = setTimeout(() => {
      if (conn) return;
      ws.close(4001, 'sign in first');
      setTimeout(() => ws.terminate(), 1000).unref(); // `ws` waits 30 s for an answer, and keeps what was sent
    }, opts.authTimeoutMs ?? 10_000);

    ws.on('message', async (raw) => {
      counted();
      if (!conn && (raw as Buffer).length > MAX_SIGN_IN_BYTES) {
        ws.close(4002, 'bad sign-in');
        return;
      }
      const msg = parse(raw);
      if (!msg) return;
      if (conn) {
        conn.alive = true;
        hub.handle(conn, msg);
        paced(1 + Math.floor((raw as Buffer).length / (16 * 1024)));
        return;
      }
      // One sign-in per socket. A second sent while the first was being checked made two
      // connections of one socket, and closing it only took the later one off the list.
      if (msg.t !== 'auth' || signingIn) return;
      signingIn = true;
      // The token goes in the first message, never the address: an address is
      // written to proxy and server logs, and a browser can't set headers on a
      // WebSocket.
      const token = str(msg.token, 8192);
      const role = msg.role === 'desk' || msg.role === 'web' ? (msg.role as Role) : null;
      if (!token || !role) {
        ws.close(4002, 'bad sign-in');
        return;
      }
      if (role === 'web' && !allowAnyOrigin && !opts.clientOrigins!.includes(req.headers.origin ?? '')) {
        ws.close(4003, 'origin');
        return;
      }
      let userId: string;
      let sessionId: string | undefined;
      let expiresAt: number | undefined;
      try {
        ({ userId, sessionId, expiresAt } = await verify(token));
      } catch (e) {
        // A refusal may carry its own words (auth.ts SignedOut); otherwise the token didn't check out.
        const said = (e as { said?: unknown } | null)?.said;
        send(ws, { t: 'error', message: typeof said === 'string' ? said : 'Your sign-in has expired. Sign in to Primnox again.' });
        ws.close(4004, 'sign-in expired');
        return;
      }
      if (ws.readyState !== ws.OPEN) return;
      clearTimeout(timer);
      if (role === 'desk') {
        const device = str(msg.device, 64);
        if (!device || !DEVICE_OK.test(device)) {
          ws.close(4002, 'bad device');
          return;
        }
        const name = (str(msg.name, 500) ?? 'PC').replace(/[\u0000-\u001f\u007f]/g, '').trim().slice(0, NAME_MAX) || 'PC';
        const d: DeskConn = { ws, role, userId, sessionId, expiresAt, alive: true, device, name, since: Date.now() };
        const refused = hub.addDesk(d);
        if (refused) {
          send(ws, { t: 'error', message: refused });
          ws.close(4005, 'too many');
          return;
        }
        conn = d;
      } else {
        const w: WebConn = { ws, role, userId, sessionId, expiresAt, alive: true, links: new Set() };
        const refused = hub.addWeb(w);
        if (refused) {
          send(ws, { t: 'error', message: refused });
          ws.close(4005, 'too many');
          return;
        }
        conn = w;
      }
      known();
      send(ws, { t: 'ready' });
      log(`[relay] ${role} connected (${JSON.stringify(hub.counts())})`);
    });

    ws.on('ping', () => paced(1)); // answered by `ws` itself, and never a message
    ws.on('pong', () => {
      if (conn) conn.alive = true;
    });
    ws.on('close', () => {
      clearTimeout(timer);
      known();
      counted();
      if (!conn) return;
      if (conn.role === 'desk') hub.removeDesk(conn as DeskConn, 'closed');
      else hub.removeWeb(conn as WebConn);
      conn = null;
    });
    ws.on('error', () => ws.close());
    sockets.add(ws);
    ws.on('close', () => sockets.delete(ws));
    alive.set(ws, () => conn);
  }

  // A socket that stops answering pings (a laptop lid shut mid-link) is closed,
  // so its PC drops off the list instead of looking online for ever.
  const sockets = new Set<WebSocket>();
  const alive = new WeakMap<WebSocket, () => Conn | null>();
  const ping = setInterval(() => {
    for (const ws of sockets) {
      const c = alive.get(ws)?.();
      if (c && !c.alive) {
        ws.terminate();
        continue;
      }
      if (c) c.alive = false;
      try {
        ws.ping();
      } catch {
        ws.terminate();
      }
    }
    pace.sweep();
  }, opts.pingMs ?? 25_000);
  ping.unref?.();

  /* The sign-in is checked when a socket opens, but a socket stays open for days: a browser signed
     out from Signed-in devices went on using the PC until its tab closed. So each open socket is
     asked about again, and one whose sign-in is gone is closed, which closes its links too. A token
     that merely ran out is not the end (the person is still signed in, and closing would cut a reply
     off every hour), except when it names no session to ask about: then it is all there is to go by. */
  const signOut = (ws: WebSocket, why: string) => {
    send(ws, { t: 'error', message: why });
    ws.close(4004, 'signed out');
    // Off the lists now, not when the other end gets round to closing.
    const c = alive.get(ws)?.();
    if (c?.role === 'desk') hub.removeDesk(c as DeskConn, 'closed');
    else if (c) hub.removeWeb(c as WebConn);
  };
  const signedOut = opts.signedOutWords ?? 'This device was signed out of Primnox. Sign in again to use it.';
  const unlisten = opts.onSessionGone?.((id) => {
    for (const ws of sockets) if (alive.get(ws)?.()?.sessionId === id) signOut(ws, signedOut);
  });
  const recheck = setInterval(() => {
    for (const ws of sockets) {
      const c = alive.get(ws)?.();
      if (!c) continue;
      if (c.sessionId) {
        void opts.sessionAlive?.(c.sessionId).then((ok) => ok || signOut(ws, signedOut), () => undefined);
      } else if (c.expiresAt !== undefined && c.expiresAt <= Date.now()) {
        signOut(ws, 'Your sign-in has expired. Sign in to Primnox again.');
      }
    }
  }, opts.recheckMs ?? 30_000);
  recheck.unref?.();

  return {
    hub,
    close: () => {
      clearInterval(ping);
      clearInterval(recheck);
      unlisten?.();
      server.off('upgrade', onUpgrade);
      for (const ws of sockets) ws.terminate();
      wss.close();
    },
  };
}
