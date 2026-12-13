/* The event side of the browser backend: what the desktop backend's /ws does.

   lib/crs.ts's CrsSocket opens `new WebSocket(`${API}/ws`)`, sends a `hello`
   with its cursor, expects any missed events then `sync.complete {head}`, and
   from then on every event, in sequence. This gives it exactly that, from a
   log kept in this page. Like the desktop backend, live events go to every
   open connection unfiltered: CrsSocket drops sequences below its cursor and
   buffers gaps, so filtering here would leave it waiting on a gap for ever. */

export type BusEvent = {
  event_id: string;
  sequence: number | null;
  ts: number;
  scope: 'conversation' | 'ambient' | 'system';
  conversation_id: string | null;
  turn_id: string | null;
  kind: string;
  payload: unknown;
};

/* Replay covers this page's life only. History is a state read
   (/conversations/{id}/history), never a replay, so an older cursor just
   adopts `head` — the same rule the desktop backend relies on. */
const KEEP = 5000;

export class EventBus {
  private log: BusEvent[] = [];
  private head = 0;
  private sockets = new Set<FakeSocket>();

  current(): number {
    return this.head;
  }

  emit(conversationId: string | null, turnId: string | null, kind: string, payload: unknown): BusEvent {
    const e: BusEvent = {
      event_id: `evt_${crypto.randomUUID()}`,
      sequence: ++this.head,
      ts: Date.now(),
      scope: conversationId ? 'conversation' : 'system',
      conversation_id: conversationId,
      turn_id: turnId,
      kind,
      payload,
    };
    this.log.push(e);
    if (this.log.length > KEEP) this.log.splice(0, this.log.length - KEEP);
    for (const s of this.sockets) s.deliver(e);
    return e;
  }

  attach(s: FakeSocket): void {
    this.sockets.add(s);
  }

  detach(s: FakeSocket): void {
    this.sockets.delete(s);
  }

  replay(after: number, conversations: string[]): BusEvent[] {
    const want = new Set(conversations);
    return this.log.filter((e) => (e.sequence ?? 0) > after && e.conversation_id && want.has(e.conversation_id));
  }
}

/** Just enough of the WebSocket interface for CrsSocket. */
export class FakeSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  readonly CONNECTING = 0;
  readonly OPEN = 1;
  readonly CLOSING = 2;
  readonly CLOSED = 3;
  readyState = 0;
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;

  constructor(private bus: EventBus) {
    // Opened asynchronously, as a real socket is: CrsSocket sets its handlers
    // after the constructor returns.
    queueMicrotask(() => {
      if (this.readyState !== 0) return;
      this.readyState = 1;
      this.bus.attach(this);
      this.onopen?.(new Event('open'));
    });
  }

  deliver(e: unknown): void {
    if (this.readyState !== 1) return;
    const data = JSON.stringify(e);
    // A task, not a direct call: a real socket never re-enters the caller.
    setTimeout(() => this.readyState === 1 && this.onmessage?.(new MessageEvent('message', { data })), 0);
  }

  send(raw: string): void {
    let msg: { type?: string; last_event_seen?: number; conversations?: string[] };
    try {
      msg = JSON.parse(raw);
    } catch {
      return;
    }
    if (msg.type !== 'hello') return;
    for (const e of this.bus.replay(Number(msg.last_event_seen ?? 0), msg.conversations ?? [])) this.deliver(e);
    this.deliver({ kind: 'sync.complete', scope: 'system', payload: { head: this.bus.current(), crs: '1.0-web' } });
  }

  close(): void {
    if (this.readyState === 3) return;
    this.readyState = 3;
    this.bus.detach(this);
    setTimeout(() => this.onclose?.(new CloseEvent('close')), 0);
  }

  addEventListener(): void {}
  removeEventListener(): void {}
}
