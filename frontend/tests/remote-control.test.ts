/* Remote control, the browser's end (src/web/remote/): the seal agrees with
 * the PC's, and a link carries the interface's requests and sockets to a PC
 * and back. The PC here is a stand-in written with the same seal, behind a
 * stand-in relay that passes frames as web/server/src/relay.ts does; the real
 * PC side is tested in backend/tests/test_remote_control.py. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PcLink, RelayClient, relayUrl } from '../src/web/remote/link';
import { RemoteBackend } from '../src/web/remote/backend';
import { Session, b64, hello, newKey, readHello, shared, unb64 } from '../src/web/remote/seal';
import { browserLabel, sentOff, switchTo } from '../src/web/remote/using';

describe('the seal', () => {
  it('seals the same frame the PC’s half does (backend test_the_browser_side_derives_the_same_frames)', async () => {
    const w = new TextEncoder().encode('w'.repeat(16));
    const d = new TextEncoder().encode('d'.repeat(16));
    const web = await Session.make(Uint8Array.from({ length: 32 }, (_, i) => i), w, d);
    expect(await web.seal({ t: 'hi' })).toBe('s1.AAAAAAAAAAAAAAAAs3k+UN1/N82Z7lY8BXdrIUTXggZdb3z7ttY=');
  });

  it('both ends of a key exchange reach the same secret, and frames must come in order', async () => {
    const a = await newKey();
    const b = await newKey();
    expect(a.publicRaw.length).toBe(65);
    const s1 = await shared(a.privateKey, b.publicRaw);
    expect(s1).toEqual(await shared(b.privateKey, a.publicRaw));
    const n1 = crypto.getRandomValues(new Uint8Array(16));
    const n2 = crypto.getRandomValues(new Uint8Array(16));
    const web = await Session.make(s1, n1, n2);
    const desk = await DeskSession.make(s1, n1, n2);
    const f1 = await web.seal({ n: 1 });
    const f2 = await web.seal({ n: 2 });
    await expect(desk.open(f2)).rejects.toThrow();
    expect(await desk.open(f1)).toEqual({ n: 1 });
    await expect(desk.open(f1)).rejects.toThrow();
  });
});

/* The PC's half, for the stand-in PC: the same derivation with the directions swapped. */
class DeskSession {
  private sent = 0;
  private next = 0;
  private constructor(private out: CryptoKey, private inKey: CryptoKey) {}
  static async make(secret: Uint8Array, nw: Uint8Array, nd: Uint8Array) {
    const salt = new Uint8Array([...nw, ...nd]);
    const base = await crypto.subtle.importKey('raw', secret as BufferSource, 'HKDF', false, ['deriveBits']);
    const key = async (info: string) =>
      crypto.subtle.importKey(
        'raw',
        await crypto.subtle.deriveBits(
          { name: 'HKDF', hash: 'SHA-256', salt: salt as BufferSource, info: new TextEncoder().encode(`primnox-remote/1 ${info}`) },
          base,
          256,
        ),
        'AES-GCM',
        false,
        ['encrypt', 'decrypt'],
      );
    return new DeskSession(await key('desk->web'), await key('web->desk'));
  }
  private iv(n: number) {
    const out = new Uint8Array(12);
    new DataView(out.buffer).setBigUint64(4, BigInt(n));
    return out;
  }
  async seal(obj: unknown) {
    const iv = this.iv(this.sent++);
    const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, this.out, new TextEncoder().encode(JSON.stringify(obj))));
    return 's1.' + b64(new Uint8Array([...iv, ...ct]));
  }
  async open(frame: string) {
    const raw = unb64(frame.slice(3));
    const iv = raw.subarray(0, 12);
    if (iv.join() !== this.iv(this.next).join()) throw new Error('out of order');
    const body = await crypto.subtle.decrypt({ name: 'AES-GCM', iv }, this.inKey, raw.subarray(12));
    this.next++;
    return JSON.parse(new TextDecoder().decode(body));
  }
}

type World = {
  desks?: { device: string; name: string; since: number }[];
  answer?: (req: Record<string, unknown>) => Record<string, unknown>;
  token?: () => Promise<string>;
  /** What the relay says instead of letting the nth socket in. */
  refuse?: (n: number) => string | null;
  /** The PC gets the browser's hello and says nothing. */
  mute?: boolean;
};

/** A relay socket and a PC behind it, in one: answers like relay.ts, and like remote/connector.py. */
function world(opts: World = {}) {
  const seen: { relay: Record<string, unknown>[]; pc: Record<string, unknown>[] } = { relay: [], pc: [] };
  const sockets: FakeRelaySocket[] = [];
  class FakeRelaySocket {
    static OPEN = 1;
    readyState = 0;
    bufferedAmount = 0;
    /** Nothing passes any more, and nothing is closed: a laptop that slept. */
    dead = false;
    onopen: (() => void) | null = null;
    onmessage: ((e: { data: string }) => void) | null = null;
    onclose: (() => void) | null = null;
    onerror: (() => void) | null = null;
    private desk: DeskSession | null = null;
    private chain = Promise.resolve();
    constructor(readonly url: string) {
      sockets.push(this);
      setTimeout(() => {
        this.readyState = 1;
        this.onopen?.();
      }, 0);
    }
    say(m: object) {
      setTimeout(() => this.dead || this.onmessage?.({ data: JSON.stringify(m) }), 0);
    }
    send(raw: string) {
      if (this.dead) return;
      const m = JSON.parse(raw);
      seen.relay.push(m);
      if (m.t === 'auth') {
        const no = opts.refuse?.(sockets.length);
        if (no) {
          this.say({ t: 'error', message: no });
          setTimeout(() => this.close(), 0);
          return;
        }
        this.say({ t: 'ready' });
        this.say({ t: 'desks', desks: opts.desks ?? [{ device: 'pc-1', name: 'Study PC', since: 1 }] });
      } else if (m.t === 'ping') this.say({ t: 'pong' });
      else if (m.t === 'open') {
        if (opts.desks && !opts.desks.some((d) => d.device === m.device)) this.say({ t: 'error', device: m.device, message: 'That PC isn’t online.' });
        else this.say({ t: 'opened', link: `lnk_${sockets.length}`, device: m.device });
      } else if (m.t === 'to' && !opts.mute) this.chain = this.chain.then(() => this.pc(m.link, m.data));
    }
    private async pc(link: string, data: string) {
      if (!this.desk) {
        const h = readHello(data)!;
        const mine = await newKey();
        const nd = crypto.getRandomValues(new Uint8Array(16));
        this.desk = await DeskSession.make(await shared(mine.privateKey, unb64(String(h.pub))), unb64(String(h.nonce)), nd);
        this.say({ t: 'from', link, data: hello({ pub: b64(mine.publicRaw), nonce: b64(nd) }) });
        return;
      }
      const m = await this.desk.open(data);
      seen.pc.push(m);
      const reply = m.t === 'hi' ? { t: 'ready', name: 'Study PC', device: 'pc-1' } : opts.answer?.(m);
      if (reply) this.say({ t: 'from', link, data: await this.desk.seal(reply) });
    }
    /** Somebody at the PC presses Disconnect: its last word, and the relay closing the link right behind it. */
    async disconnect(link: string) {
      this.say({ t: 'from', link, data: await this.desk!.seal({ t: 'bye' }) });
      this.say({ t: 'closed', link, why: 'closed' });
      this.desk = null; // the next link makes keys of its own
    }
    close() {
      if (this.readyState === 3) return;
      this.readyState = 3;
      setTimeout(() => this.onclose?.(), 0);
    }
  }
  const relay = new RelayClient('ws://relay.test/relay', opts.token ?? (async () => 'token-1'), FakeRelaySocket as unknown as typeof WebSocket);
  return { relay, seen, sockets, opts };
}

describe('a link to a PC', () => {
  it('signs in to the relay with the token in a message, never the address, and lists the PCs', async () => {
    const { relay, seen } = world();
    await relay.start();
    await new Promise((r) => setTimeout(r, 5));
    expect(seen.relay[0]).toEqual({ t: 'auth', role: 'web', token: 'token-1' });
    expect(relay.desks.map((d) => d.name)).toEqual(['Study PC']);
    expect(relayUrl('https://main-2ubb.onrender.com/')).toBe('wss://main-2ubb.onrender.com/relay');
  });

  it('connects with no code, and says which browser it is', async () => {
    const { relay, seen } = world();
    const pc = await PcLink.connect(relay, 'pc-1', 'Chrome on Windows');
    expect(pc.name).toBe('Study PC');
    expect(seen.pc[0]).toEqual({ t: 'hi', browser: 'Chrome on Windows' });
  });

  it('carries a request and its answer, and nothing readable crosses the relay', async () => {
    const { relay, seen } = world({
      answer: (m) => ({ t: 'res', id: m.id, status: 200, ctype: 'application/json', body: b64(new TextEncoder().encode('{"sessions":[1]}')) }),
    });
    const pc = await PcLink.connect(relay, 'pc-1', 'Firefox');
    const r = await pc.request('POST', '/code/sessions?x=1', 'application/json', new TextEncoder().encode('{"folder":"C:/w"}'));
    expect(r.status).toBe(200);
    expect(new TextDecoder().decode(r.body)).toBe('{"sessions":[1]}');
    expect(seen.pc[1]).toMatchObject({ t: 'req', method: 'POST', path: '/code/sessions?x=1', ctype: 'application/json' });
    const wire = JSON.stringify(seen.relay);
    expect(wire).not.toContain('folder');
    expect(wire).not.toContain('/code/sessions');
  });

  it('opens a socket through the link, as CrsSocket and the terminal use one', async () => {
    const { relay, seen } = world({
      answer: (m) => (m.t === 'ws' ? { t: 'ws_open', id: m.id } : m.t === 'ws_msg' ? { t: 'ws_msg', id: m.id, data: `echo ${m.data}` } : null)!,
    });
    const pc = await PcLink.connect(relay, 'pc-1', 'Edge');
    const sock = pc.socket('/ws');
    const got: string[] = [];
    await new Promise<void>((resolve) => {
      sock.onopen = () => sock.send('{"type":"hello"}');
      sock.onmessage = (e) => {
        got.push(String(e.data));
        resolve();
      };
    });
    expect(got).toEqual(['echo {"type":"hello"}']);
    expect(seen.pc.find((m) => m.t === 'ws')).toMatchObject({ path: '/ws' });
  });
});

describe('the page’s backend while using a PC', () => {
  it('sends a request whole, form data included, and gives back a real Response', async () => {
    const { relay, seen } = world({
      answer: (m) => ({ t: 'res', id: m.id, status: 201, ctype: 'application/json', body: b64(new TextEncoder().encode('{"ok":true}')) }),
    });
    const backend = new RemoteBackend(relay, 'pc-1', 'Study PC', 'Chrome');
    const form = new FormData();
    // A text field, not a Blob: under jsdom a Blob inside FormData never finishes reading (browsers are fine).
    form.append('note', 'hello');
    const url = new URL('https://backend.primnox.invalid/assets?x=1');
    const res = await backend.passThrough(url, 'POST', { method: 'POST', body: form }, url);
    expect(res.status).toBe(201);
    expect(await res.json()).toEqual({ ok: true });
    const req = seen.pc.find((m) => m.t === 'req')!;
    expect(String(req.ctype)).toMatch(/^multipart\/form-data; boundary=/);
    expect(new TextDecoder().decode(unb64(String(req.body)))).toContain('hello');
    expect(backend.status.state).toBe('online');
  });

  it('says a file is too large instead of cutting the connection to the PC', async () => {
    const { relay, seen } = world({ answer: (m) => ({ t: 'res', id: m.id, status: 201, ctype: 'application/json', body: b64(new TextEncoder().encode('{}')) }) });
    const backend = new RemoteBackend(relay, 'pc-1', 'Study PC', 'Chrome');
    const url = new URL('https://backend.primnox.invalid/assets');
    const res = await backend.passThrough(url, 'POST', { method: 'POST', body: new Uint8Array(9 * 1024 * 1024) }, url);
    expect(res.status).toBe(413);
    expect((await res.json()).detail).toBe('That’s too large to send to your PC from here: the most is 8 MB. Add it in Primnox on the PC instead.');
    expect(seen.pc.some((m) => m.t === 'req')).toBe(false);
  });

  it('says in a sentence when the PC can’t be reached', async () => {
    // A PC that is off never finishes a link; the wait for it is cut short here.
    const silent = new RelayClient('ws://relay.test/relay', async () => '', WebSocket);
    const backend = new RemoteBackend(silent, 'pc-1', 'Study PC', 'Chrome');
    (backend as unknown as { waitForLink: () => Promise<null> }).waitForLink = async () => null;
    const url = new URL('https://backend.primnox.invalid/conversations');
    const res = await backend.passThrough(url, 'GET', undefined, url);
    expect(res.status).toBe(503);
    expect((await res.json()).detail).toMatch(/Study PC isn’t reachable right now/);
  });
});

describe('disconnected at the PC', () => {
  const url = new URL('https://backend.primnox.invalid/health');
  const fine: World['answer'] = (m) => ({ t: 'res', id: m.id, status: 200, ctype: 'application/json', body: b64(new TextEncoder().encode('{}')) });
  const opened = (seen: { relay: Record<string, unknown>[] }) => seen.relay.filter((m) => m.t === 'open').length;
  afterEach(() => sessionStorage.clear());

  it('stays off until somebody here asks for the PC back', async () => {
    const { relay, seen, sockets } = world({ answer: fine });
    const backend = new RemoteBackend(relay, 'pc-1', 'Study PC', 'Chrome');
    await backend.ensure();
    await sockets[0].disconnect('lnk_1');
    await vi.waitFor(() => expect(backend.status).toMatchObject({ state: 'sent-off', message: 'This browser was disconnected at Study PC.' }));
    // Neither the back-off, nor the PC being listed again, nor what the page goes on asking brings it back.
    sockets[0].say({ t: 'desks', desks: [{ device: 'pc-1', name: 'Study PC', since: 8 }] });
    const res = await backend.passThrough(url, 'GET', undefined, url);
    expect(res.status).toBe(503);
    expect((await res.json()).detail).toBe('This browser was disconnected at Study PC.');
    await new Promise((r) => setTimeout(r, 1_300));
    expect(opened(seen)).toBe(1);
    expect(backend.status.state).toBe('sent-off');

    backend.comeBack();
    await vi.waitFor(() => expect(backend.status.state).toBe('online'));
    expect((await backend.passThrough(url, 'GET', undefined, url)).status).toBe(200);
    expect(sentOff('pc-1')).toBe(false);
    backend.close();
    relay.close();
  });

  it('and through a reload of the tab, but not for another PC or once this one is chosen again', async () => {
    const first = world();
    const before = new RemoteBackend(first.relay, 'pc-1', 'Study PC', 'Chrome');
    await before.ensure();
    await first.sockets[0].disconnect('lnk_1');
    await vi.waitFor(() => expect(before.status.state).toBe('sent-off'));
    first.relay.close();

    const { relay, seen } = world();
    const after = new RemoteBackend(relay, 'pc-1', 'Study PC', 'Chrome');
    await expect(after.ensure()).rejects.toThrow('This browser was disconnected at Study PC.');
    expect(opened(seen)).toBe(0);
    expect(new RemoteBackend(relay, 'pc-2', 'Laptop', 'Chrome').status.state).toBe('connecting');
    switchTo({ uid: 'u', device: 'pc-1', name: 'Study PC' }, () => undefined);
    const again = new RemoteBackend(relay, 'pc-1', 'Study PC', 'Chrome');
    await again.ensure();
    expect(again.status.state).toBe('online');
    localStorage.clear();
    relay.close();
  });
});

describe('when something goes wrong on the way', () => {
  const url = new URL('https://backend.primnox.invalid/health');
  const fine: World['answer'] = (m) => ({ t: 'res', id: m.id, status: 200, ctype: 'application/json', body: b64(new TextEncoder().encode('{}')) });
  afterEach(() => vi.useRealTimers());
  /* Timers are the test's, so minutes pass at once; the keys are made for real, off the timers, so `until` lets them. */
  const clocked = () => vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] });
  const until = async (what: () => boolean, step = 1) => {
    for (let i = 0; i < 2000 && !what(); i++) {
      await vi.advanceTimersByTimeAsync(step);
      await new Promise((r) => setImmediate(r));
    }
    expect(what()).toBe(true);
  };

  it('asks for a token again when there was none, instead of giving up until the page is reloaded', async () => {
    clocked();
    let asked = 0;
    const { relay } = world({ token: async () => (asked++ ? 'token-1' : '') });
    void relay.start();
    await until(() => relay.error !== null);
    await vi.advanceTimersByTimeAsync(2_000);
    expect(relay.connected).toBe(true);
    expect(relay.error).toBeNull();
    relay.close();
  });

  it('says why the relay turned the tab away, not “Connecting…” for good', async () => {
    const words = 'This device was signed out of Primnox. Sign in again to use it.';
    const { relay } = world({ refuse: () => words });
    const backend = new RemoteBackend(relay, 'pc-1', 'Study PC', 'Chrome');
    await expect(backend.ensure()).rejects.toThrow(words);
    expect(backend.status).toMatchObject({ state: 'offline', message: words });
    backend.close();
    relay.close();
  });

  it('closes a link the PC never answered on, so tries don’t use up what a tab may have', async () => {
    clocked();
    const { relay, seen } = world({ mute: true });
    const tried = PcLink.connect(relay, 'pc-1', 'Chrome').catch((e: Error) => e.message);
    await until(() => seen.relay.some((m) => m.t === 'to'));
    await vi.advanceTimersByTimeAsync(15_000);
    expect(await tried).toMatch(/didn’t answer/);
    expect(seen.relay.at(-1)).toEqual({ t: 'close', link: 'lnk_1' });
    relay.close();
  });

  it('closes a link that opens after nobody waits for it any more', async () => {
    const { relay, seen, sockets } = world();
    await relay.start();
    sockets[0].say({ t: 'opened', link: 'lnk_late', device: 'pc-1' });
    await new Promise((r) => setTimeout(r, 5));
    expect(seen.relay.at(-1)).toEqual({ t: 'close', link: 'lnk_late' });
    relay.close();
  });

  it('goes to the PC the moment it comes on, not at the end of its own wait', async () => {
    const { relay, sockets, opts } = world({ desks: [], answer: fine });
    const backend = new RemoteBackend(relay, 'pc-1', 'Study PC', 'Chrome');
    await expect(backend.ensure()).rejects.toThrow('That PC isn’t online.');
    (backend as unknown as { retry: number }).retry = 9; // off for a long time: the next try is half a minute away
    (backend as unknown as { timer: unknown }).timer = setTimeout(() => undefined, 30_000);
    opts.desks = [{ device: 'pc-1', name: 'Study PC', since: 5 }];
    sockets[0].say({ t: 'desks', desks: opts.desks });
    await vi.waitFor(() => expect(backend.status.state).toBe('online'), 900);
    backend.close();
    relay.close();
  });

  it('holds what is asked while the relay restarts, and answers it after', async () => {
    const { relay, sockets, opts } = world({ answer: fine });
    const backend = new RemoteBackend(relay, 'pc-1', 'Study PC', 'Chrome');
    expect((await backend.passThrough(url, 'GET', undefined, url)).status).toBe(200);
    // The relay goes; back, it knows this tab before the PC, which is a moment behind.
    opts.desks = [];
    sockets[0].close();
    await new Promise((r) => setTimeout(r, 5));
    const asked = backend.passThrough(url, 'GET', undefined, url);
    setTimeout(() => (opts.desks = [{ device: 'pc-1', name: 'Study PC', since: 9 }]), 300);
    expect((await asked).status).toBe(200);
    expect(sockets.length).toBe(2);
    backend.close();
    relay.close();
  });

  it('gives up a connection that died without a word, soon after something is asked on it', async () => {
    clocked();
    const { relay, sockets } = world({ answer: fine });
    let pc: PcLink | null = null;
    void PcLink.connect(relay, 'pc-1', 'Chrome').then((l) => (pc = l));
    await until(() => pc !== null);
    sockets[0].dead = true;
    await vi.advanceTimersByTimeAsync(6_000);
    const asked = pc!.request('GET', '/health', null, null).catch((e: Error) => e.message);
    await vi.advanceTimersByTimeAsync(10_500);
    expect(await asked).toBe('The link to your PC closed.');
    await vi.advanceTimersByTimeAsync(2_000);
    expect(relay.connected).toBe(true); // on a new one
    expect(sockets.length).toBe(2);
    relay.close();
  });

  it('waits for a large answer on a slow line, though nothing else gets through meanwhile', async () => {
    clocked();
    const { relay, sockets } = world(); // the PC has the request, and its answer is on its way
    let pc: PcLink | null = null;
    void PcLink.connect(relay, 'pc-1', 'Chrome').then((l) => (pc = l));
    await until(() => pc !== null);
    void pc!.request('GET', '/assets/a/download', null, null).catch(() => undefined);
    sockets[0].dead = true;
    await vi.advanceTimersByTimeAsync(80_000);
    expect(relay.connected).toBe(true);
    relay.close();
  });
});

it('names the browser for the PC’s list', () => {
  expect(browserLabel('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36')).toBe(
    'Chrome on Windows',
  );
  expect(browserLabel('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1')).toBe(
    'Safari on iOS',
  );
});
