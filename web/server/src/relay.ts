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
  /** Browser origins allowed to open a "web" socket; '*' allows any. */
  clientOrigin?: string;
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
}

/* A request or a reply carries a file at most a few megabytes large, sealed and
   base64'd; past this the socket is closed rather than buffered. */
export const MAX_FRAME_BYTES = 16 * 1024 * 1024;
/* A sign-in is a token and a name. Nobody is known before it, so nothing bigger is read from them. */
const MAX_SIGN_IN_BYTES = 32 * 1024;
/* What may wait here for an end that isn't reading. Without a limit, one that never reads while the
   other keeps sending fills this server's memory, and everybody's connection goes with it. */
export const MAX_WAITING_BYTES = 3 * MAX_FRAME_BYTES;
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

/* A pong waits its turn behind whatever is on its way there: an 8 MB file to a phone on a 2 Mbit/s line
   takes a minute, and the phone, busy reading it, was taken for gone. What was sent can't be watched
   leaving, since the host's own proxy takes it all at once, so each large frame earns the time that a
   slow line needs for it. */
const SLOW_LINE_BYTES_PER_MS = 100;
const busyUntil = new WeakMap<WebSocket, number>();

function send(ws: WebSocket, msg: object): void {
  if (ws.readyState !== ws.OPEN) return;
  if (ws.bufferedAmount > MAX_WAITING_BYTES) {
    ws.terminate();
    return;
  }
  const text = JSON.stringify(msg);
  if (text.length > 64 * 1024) {
    busyUntil.set(ws, Math.max(Date.now(), busyUntil.get(ws) ?? 0) + text.length / SLOW_LINE_BYTES_PER_MS);
  }
  ws.send(text);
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

/** Who is connected, and which links join them. Kept apart from the socket server so tests can drive it. */
export class RelayHub {
  private desks = new Map<string, Map<string, DeskConn>>();
  private webs = new Map<string, Set<WebConn>>();
  private links = new Map<string, Link>();

  constructor(private log: (msg: string) => void = () => {}) {}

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

  /** Whether this PC is on already: a second copy of Primnox on it waits its turn (`standby`). */
  hasDesk(userId: string, device: string): boolean {
    return !!this.desks.get(userId)?.has(device);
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
      if (desk) send(desk.ws, { t: 'from', link: linkId, data });
    } else {
      if ((from as DeskConn).device !== link.device) return;
      send(link.web.ws, { t: 'from', link: linkId, data });
    }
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
  const hub = new RelayHub(log);
  const wss = new WebSocketServer({ noServer: true, maxPayload: MAX_FRAME_BYTES });
  const allowAnyOrigin = !opts.clientOrigin || opts.clientOrigin === '*';

  const onUpgrade = (req: IncomingMessage, socket: Duplex, head: Buffer) => {
    /* Compared as text. `new URL` throws on an address like "//" or "http://[", and here, outside any
       request, that stopped the whole server: one such request from anybody, signed in or not. */
    if ((req.url ?? '').split('?', 1)[0] !== path) {
      // This is the only thing that answers upgrades, and one nobody answers stays open for good.
      socket.on('error', () => socket.destroy());
      socket.end('HTTP/1.1 404 Not Found\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');
      return;
    }
    wss.handleUpgrade(req, socket, head, (ws) => accept(ws, req));
  };
  server.on('upgrade', onUpgrade);

  function accept(ws: WebSocket, req: IncomingMessage): void {
    let conn: Conn | null = null;
    let signingIn = false;
    // A socket that never says who it is is closed, so a scan can't hold sockets open.
    const timer = setTimeout(() => {
      if (!conn) ws.close(4001, 'sign in first');
    }, opts.authTimeoutMs ?? 10_000);

    ws.on('message', async (raw) => {
      if (!conn && (raw as Buffer).length > MAX_SIGN_IN_BYTES) {
        ws.close(4002, 'bad sign-in');
        return;
      }
      const msg = parse(raw);
      if (!msg) return;
      if (conn) {
        conn.alive = true;
        hub.handle(conn, msg);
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
      if (role === 'web' && !allowAnyOrigin && req.headers.origin !== opts.clientOrigin) {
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
        // Replaced once by a newer copy on the same PC, it asks without pushing that one off again
        // (connector.py): two copies used to take turns, a second each, and no browser kept its link.
        if (msg.standby === true && hub.hasDesk(userId, device)) {
          ws.close(4006, 'in use');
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
      send(ws, { t: 'ready' });
      log(`[relay] ${role} connected (${JSON.stringify(hub.counts())})`);
    });

    ws.on('pong', () => {
      if (conn) conn.alive = true;
    });
    ws.on('close', () => {
      clearTimeout(timer);
      if (!conn) return;
      if (conn.role === 'desk') hub.removeDesk(conn as DeskConn, 'closed');
      else hub.removeWeb(conn as WebConn);
      conn = null;
    });
    ws.on('error', () => ws.close());
    sockets.add(ws);
    ws.on('close', () => sockets.delete(ws));
    alive.set(ws, () => conn);
    wire.set(ws, { socket: req.socket, read: 0 });
  }

  // A socket that stops answering pings (a laptop lid shut mid-link) is closed,
  // so its PC drops off the list instead of looking online for ever.
  const sockets = new Set<WebSocket>();
  const alive = new WeakMap<WebSocket, () => Conn | null>();
  /* The same the other way: a PC sending a file can't answer a ping in the middle of it, and was cut off
     with every browser on it. Bytes still coming in are an answer too. */
  const wire = new WeakMap<WebSocket, { socket: Duplex & { bytesRead?: number }; read: number }>();
  const busy = (ws: WebSocket): boolean => {
    const w = wire.get(ws);
    const read = w?.socket.bytesRead ?? 0;
    const came = !!w && read > w.read;
    if (w) w.read = read;
    return came || (busyUntil.get(ws) ?? 0) > Date.now();
  };
  const ping = setInterval(() => {
    for (const ws of sockets) {
      const c = alive.get(ws)?.();
      const atWork = busy(ws);
      if (c && !c.alive && !atWork) {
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
