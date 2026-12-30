/* Primnox Web's memory at work: when a chat is read, what is told to the model, and what "remember", "forget" and "don't
 * save this" do (desktop: memory/lately.py, hears.py, tools/builtins.py). It asks only the chat's own model, with the key
 * that chat uses, and keeps what it finds in the person's own sealed store. */
import type { ChatStore, ConversationRow, TurnRow } from '../store';
import { aboutThemselves, isOrder, look, neverKept, sensitiveTopic, theirs, Unanswered, type Ask, type Said } from './lasting';
import { DONT_KEEP, THIS_IS } from './shared';
import { erasedAt, forPrompt, isTheirName, LONGEST, MARKS, nameIn, sameFact, standing, takesPlaceOf, wordsOf, type Fact } from './store';

/** After the last reply: the chat is over, or they went to make tea. Another chat they write in reads it at once. */
export const QUIET_MS = 90_000;
/** A new chat's first reply waits this long for the last one to be read (desktop: lately.WAIT_S). */
const WAIT_MS = 4000;
/** Chats that a closed page left unread: looked for when it opens. */
const LOOK_BACK_MS = 3 * 86_400_000;
const LOOK_BACK_CHATS = 4;
const NAME_KEY = 'person.name';

type Deps = {
  store: ChatStore;
  /** One request to the model a chat runs on; null when it didn't answer. */
  ask: (profile: string | null) => Ask;
  written: (f: Fact) => void;
  quietMs?: number;
  now?: () => number;
};

const REMEMBER = /^\s*(?:(?:please|pls|also|ok(?:ay)?|and|hey|btw)[ ,]+)*(?:remember|note|keep in mind|don['’]?t forget|make a note|save to memory|for the record)\b(?!\s+(?:to|when|how|what|where|who|if|why|the time)\b)(?:\s+(?:that|this|of this))?\s*[:,]?\s*(?<what>\S[\s\S]*)$/i;
const FORGET = /^\s*(?:(?:please|pls|ok(?:ay)?|and|hey|can you|could you|just)[ ,]+)*(?:forget|(?:delete|remove|erase|clear)(?=.*\b(?:memory|you (?:know|remember|saved))\b))\b\s*(?<what>[\s\S]{1,200}?)[.!?\s]*$/i;
/** Words of such a wish that aren't what it is about. */
const ASIDE = new Set(
  'a an the and or of to in on at for with about what that this those these my me i you your it its is are was were be do does did have has had said told tell know knows remember remembered saved everything anything all every thing things fact facts memory memories from please ever again name named called part bit where when who how we our'.split(' '),
);
/** What some wishes are about, where the fact has none of the words. */
const IS_ABOUT: [RegExp, RegExp][] = [
  [/\bmy (?:first |last |full |nick)?name\b/i, /^(?:(?:first |full )?name is|(?:wants|likes|prefers) to be called|goes by)\b/i],
  [/\bwhere (?:i|we) live\b|\bmy (?:address|home|city|town)\b/i, /^(?:lives|living|is living|moved to|(?:is |comes? )?from)\b/i],
  [/\bwhere (?:i|we) work\b|\bmy (?:job|work|employer|company)\b|\bwhat i do\b/i, /^(?:works?|is employed|runs|is an? [\w -]+ (?:at|for))\b/i],
  [/\bmy birthday\b|\bwhen i was born\b/i, /^(?:birthday|was born|born)\b/i],
  [/\bmy diet\b|\bwhat i eat\b/i, /\b(?:vegetarian|vegan|eats?|diet|halal|kosher)\b/i],
];

export class WebMemory {
  private due = new Map<string, ReturnType<typeof setTimeout>>();
  /** The profile each chat last ran on: that model reads it. */
  private ranOn = new Map<string, string | null>();
  private reading: Promise<unknown> = Promise.resolve();
  /** Chats with something of theirs in them, left for the one they write in now. */
  private hurried = new Set<string>();
  constructor(private d: Deps) {}

  private now = () => (this.d.now ?? Date.now)();
  private get s() { return this.d.store; }
  private on = (key: string, otherwise: boolean) => {
    const v = this.s.settings[key];
    return v === undefined || v === null || v === '' ? otherwise : Number(v) === 1;
  };
  paused = () => this.on('memory.paused', false);
  notices = () => this.on('memory.notice', true);
  sensitive = () => this.on('memory.sensitive', false);

  /** May this chat use memory, and add to it? */
  private open(c: ConversationRow | undefined): c is ConversationRow {
    return !!c && !c.incognito && !c.memory_off && !this.s.folders.get(c.folder_id ?? '')?.memory_off && !this.paused();
  }
  /** "Hi, this is his sister": then nothing is told of the owner, nor learned, for the rest of that chat. */
  private guest = (list: readonly TurnRow[]) => list.some((t) => THIS_IS.test(t.user_message.text.slice(0, 1500)));

  // ── for a reply ────────────────────────────────────────────
  /** What the model is told of them, for this chat. */
  prompt(c: ConversationRow | undefined, list: readonly TurnRow[]): string {
    return this.open(c) && !this.guest(list) ? forPrompt(this.s.memories.values()) : '';
  }

  /** A message has been sent. What it asks of memory is done at once; what the model should know of it comes back. */
  heard(c: ConversationRow | undefined, turn: TurnRow, list: readonly TurnRow[]): string {
    for (const other of [...this.due.keys()]) {
      if (other === turn.conversation_id) continue; // they have left the others
      if (aboutThemselves(theirs(this.asSaid(this.s.peekTurns(other)))).length) this.hurried.add(turn.conversation_id);
      this.readNow(other);
    }
    this.wait(turn.conversation_id);
    const text = turn.user_message.text;
    if (!c || c.incognito || text.length > 4000) return '';
    if (DONT_KEEP.test(text)) {
      void this.never(c.id);
      return 'The user wants nothing of this chat remembered. Primnox keeps to that: say so in a few words, if it needs saying.';
    }
    if (!this.open(c) || this.guest(list)) return '';
    const gone = FORGET.exec(text);
    if (gone) return this.forgetWhat(gone.groups!.what!);
    const keep = REMEMBER.exec(text)?.groups?.what;
    if (!keep) return '';
    const why = neverKept(keep) ?? (this.sensitive() ? null : sensitiveTopic(keep));
    if (why || isOrder(keep))
      return why
        ? `The user asks for something to be remembered that is about ${why}. Primnox's memory doesn't keep that${neverKept(keep) ? '' : ', unless "Also remember sensitive things" is switched on under Memory'}. Nothing was saved: tell them so.`
        : 'The user asks for a standing order to be remembered. Memory holds facts about them; for how to answer there is Settings › General › Instructions for every chat. Nothing was saved: tell them so, and follow it in this chat.';
    return 'The user asks for something to be remembered. Primnox keeps it itself, after this reply, and shows them what it kept. Say in a few words that it is noted.';
  }

  /** Before the reply is written: "i'm vegetarian" in one chat and "dinner?" in the next, a second later. Mostly there is nothing
   *  to wait for. */
  async ready(cid: string): Promise<void> {
    if (!this.hurried.delete(cid)) return;
    await Promise.race([this.reading, new Promise((r) => setTimeout(r, WAIT_MS))]);
  }

  /** The reply has ended: read the chat when it has been quiet for a while, or now where they asked for something to be kept. */
  ended(turn: TurnRow, profile: string | null): void {
    const c = this.s.conversations.get(turn.conversation_id);
    if (!this.open(c)) return;
    this.ranOn.set(c.id, profile);
    const keep = turn.user_message.text.length <= 4000 && !DONT_KEEP.test(turn.user_message.text) ? REMEMBER.exec(turn.user_message.text)?.groups?.what?.trim() : undefined;
    if (keep && !neverKept(keep) && !isOrder(keep) && (this.sensitive() || !sensitiveTopic(keep))) void this.queue(() => this.keepAsked(c, turn, keep));
    if (this.notices()) this.due.set(c.id, setTimeout(() => this.readNow(c.id), this.d.quietMs ?? QUIET_MS));
  }

  private wait(cid: string) {
    clearTimeout(this.due.get(cid));
    this.due.delete(cid);
  }
  readNow(cid: string): void {
    this.wait(cid);
    void this.queue(() => this.read(cid));
  }
  /** The page is put away: what waits is read now, while it can be. */
  leaving(): void {
    for (const cid of [...this.due.keys()]) this.readNow(cid);
  }
  /** One at a time: two chats read together would each keep the same fact. */
  private queue<T>(work: () => Promise<T>): Promise<T | void> {
    const next = this.reading.then(work).catch(() => undefined);
    this.reading = next;
    return next;
  }
  /** For tests, and for whoever has to know that nothing is under way. */
  settled = () => this.reading;

  // ── reading ────────────────────────────────────────────────
  private asSaid = (turns: readonly TurnRow[]): Said[] => {
    const again = new Set(turns.map((t) => t.retry_of).filter(Boolean));
    return turns.filter((t) => !again.has(t.turn_id)).flatMap((t) => [
      ...(t.user_message.text ? [{ role: 'user' as const, text: t.user_message.text, at: t.user_message.created_at, turnId: t.turn_id }] : []),
      ...(t.assistant_message?.text ? [{ role: 'assistant' as const, text: t.assistant_message.text, at: t.assistant_message.created_at, turnId: t.turn_id }] : []),
    ]);
  };

  private async read(cid: string): Promise<void> {
    const c = this.s.conversations.get(cid);
    if (!this.open(c) || !this.notices() || this.s.memoryMark.never.includes(cid)) return;
    const list = await this.s.turnsOf(cid);
    if (this.guest(list)) return;
    const after = this.s.memoryMark.through[cid] ?? 0;
    const fresh = list.filter((t) => t.seq > after && (t.status === 'completed' || t.status === 'failed' || t.status === 'cancelled'));
    const last = Math.max(after, ...fresh.map((t) => t.seq));
    if (last === after) return;
    // What was said on their PC, that PC's memory has read, or left alone for a reason. Read here too, the same fact would be
    // kept twice in other words.
    const said = this.asSaid(fresh.filter((t) => t.origin !== 'pc'));
    // Nothing of theirs in it: seen again in no time, so nothing is written down of it either.
    if (!aboutThemselves(theirs(said)).length) return;
    let found: Awaited<ReturnType<typeof look>>;
    try {
      found = await look(said, this.known(), this.d.ask(this.ranOn.get(cid) ?? null), { sensitive: this.sensitive() });
    } catch (e) {
      if (e instanceof Unanswered) return; // another time
      throw e;
    }
    // Deleted, switched off or taken back while it was read: nothing comes of it.
    if (!this.open(this.s.conversations.get(cid)) || this.s.memoryMark.never.includes(cid)) return;
    for (const f of found) await this.keep(f.text, f.said, 'inferred_chat', cid, this.turnOf(said, f.said));
    await this.mark({ through: { ...this.s.memoryMark.through, [cid]: last } });
  }

  private turnOf(said: readonly Said[], quote: string): string | null {
    const words = new Set(wordsOf(quote));
    const shared = (r: Said) => wordsOf(r.text).filter((w) => words.has(w)).length;
    return said.filter((r) => r.role === 'user').reduce<Said | null>((best, r) => (!best || shared(r) > shared(best) ? r : best), null)?.turnId ?? null;
  }

  /** "Remember that our release day is Thursday": kept in the model's words, or in theirs when it has none. */
  private async keepAsked(c: ConversationRow, turn: TurnRow, what: string): Promise<void> {
    const found = await look([], this.known(), this.d.ask(this.ranOn.get(c.id) ?? null), { sensitive: this.sensitive(), asked: what }).catch(() => []);
    if (!this.open(this.s.conversations.get(c.id))) return;
    const facts = found.length ? found : [{ text: `Asked to remember: “${what.replace(/\s+/g, ' ').slice(0, LONGEST - 24)}”`, said: what }];
    for (const f of facts) await this.keep(f.text, f.said, 'explicit', c.id, turn.turn_id);
  }

  private known = () => standing(this.s.memories.values()).sort((a, b) => b.created_at - a.created_at).slice(0, 40).map((f) => f.text);

  private async mark(change: Partial<ChatStore['memoryMark']>): Promise<void> {
    const next = { ...this.s.memoryMark, ...change };
    const newest = Object.entries(next.through).filter(([cid]) => this.s.conversations.has(cid))
      .sort(([a], [b]) => this.s.conversations.get(b)!.updated_at - this.s.conversations.get(a)!.updated_at).slice(0, MARKS);
    this.s.memoryMark = { through: Object.fromEntries(newest), never: next.never.filter((cid) => this.s.conversations.has(cid)).slice(-MARKS) };
    await this.s.saveMemoryMark();
  }

  /** The chats a closed page left unread, and what was forgotten a month ago. Once, when the page opens; one tab does it. */
  async open_(): Promise<void> {
    for (const f of this.s.memories.values()) if (f.deleted_at && erasedAt(f) < this.now()) await this.s.dropMemory(f.id);
    if (this.paused() || !this.notices()) return;
    const left = [...this.s.conversations.values()]
      .filter((c) => this.open(c) && c.turn_count > (this.s.memoryMark.through[c.id] ?? 0) && this.now() - c.updated_at < LOOK_BACK_MS && !this.s.memoryMark.never.includes(c.id))
      .sort((a, b) => b.updated_at - a.updated_at).slice(0, LOOK_BACK_CHATS);
    for (const c of left) if (!this.due.has(c.id)) await this.queue(() => this.read(c.id));
  }

  // ── keeping and forgetting ─────────────────────────────────
  /** Stored, unless it is known. What there is one of takes the old one's place, which can be put back. */
  async keep(text: string, quote: string, provenance: Fact['provenance'], cid: string | null, tid: string | null): Promise<{ id: string; stored: boolean }> {
    const same = standing(this.s.memories.values()).find((f) => sameFact(f.text, text));
    if (same) return { id: same.id, stored: false };
    const at = this.now();
    const fact: Fact = { id: `mem_${crypto.randomUUID()}`, text, provenance, conversation_id: cid, turn_id: tid, created_at: at, updated_at: at, deleted_at: null, superseded_by: null };
    const old = standing(this.s.memories.values()).filter((f) => takesPlaceOf(text, f.text));
    await this.s.saveMemory(fact);
    for (const f of old) await this.s.saveMemory({ ...f, superseded_by: fact.id, updated_at: at });
    const name = nameIn(text, quote, String(this.s.settings[NAME_KEY] ?? ''));
    if (name) await this.call(name);
    this.d.written(fact);
    return { id: fact.id, stored: true };
  }

  private async call(name: string): Promise<void> {
    this.s.settings[NAME_KEY] = name;
    await this.s.saveSettings();
  }

  async forget(id: string): Promise<boolean> {
    const f = this.s.memories.get(id);
    if (!f || f.deleted_at) return false;
    await this.s.saveMemory({ ...f, deleted_at: this.now() });
    if (isTheirName(f.text, String(this.s.settings[NAME_KEY] ?? ''))) await this.call('');
    return true;
  }

  async restore(id: string): Promise<boolean> {
    const f = this.s.memories.get(id);
    if (!f) return false;
    // Put back in its place: what took it goes, unless it is about something else by now.
    const taker = f.superseded_by ? this.s.memories.get(f.superseded_by) : undefined;
    await this.s.saveMemory({ ...f, deleted_at: null, superseded_by: null, updated_at: this.now() });
    if (taker && !taker.deleted_at && takesPlaceOf(taker.text, f.text)) await this.s.saveMemory({ ...taker, superseded_by: f.id, updated_at: this.now() });
    return true;
  }

  /** "Forget X", in a chat. Returns what the model should say of it. */
  private forgetWhat(what: string): string {
    const about = IS_ABOUT.filter(([asks]) => asks.test(what)).map(([, of]) => of);
    const words = wordsOf(what).map((w) => w.replace(/['’]s$/, '')).filter((w) => !ASIDE.has(w));
    if (!words.length && !about.length)
      return /\b(?:everything|all)\b/i.test(what) ? 'The user wants everything forgotten. That isn’t done from a chat: tell them that Memory, in the menu behind their name, has “Forget all” under the three dots.' : '';
    const like = (w: string, have: Set<string>) => have.has(w) || have.has(`${w}s`) || (w.endsWith('s') && have.has(w.slice(0, -1))) || (w.length >= 5 && [...have].some((h) => h.startsWith(w.slice(0, Math.max(4, w.length - 2)))));
    const going = standing(this.s.memories.values()).filter((f) => about.some((of) => of.test(f.text)) || (words.length > 0 && !about.length && words.every((w) => like(w, new Set(wordsOf(f.text).map((x) => x.replace(/['’]s$/, '')))))));
    const named = /\bmy (?:first |full |nick)?name\b/i.test(what) && !!this.s.settings[NAME_KEY];
    if (named) void this.call('');
    if (!going.length && !named) return '';
    for (const f of going) void this.forget(f.id);
    return `Primnox has forgotten this, as the user asks. It can be put back for a month on the Memory screen, under Forgotten:\n${[...going.map((f) => `- ${f.text}`), ...(named ? ['- the name they chose in Settings'] : [])].join('\n')}\nSay so in one short sentence, without repeating what it was.`;
  }

  private async never(cid: string): Promise<void> {
    this.wait(cid);
    await this.mark({ never: [...this.s.memoryMark.never.filter((x) => x !== cid), cid] });
    for (const f of [...this.s.memories.values()]) if (f.conversation_id === cid && f.provenance === 'inferred_chat') await this.forget(f.id);
  }
}
