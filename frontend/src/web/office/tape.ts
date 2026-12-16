/* Undo for a file open for editing. A change keeps the nodes it replaced, and Undo puts them back. */
import type { Live } from './zip';

type Moved = { el: Element; parent: Node; ref: Node | null; added: boolean };
type Step = { kids: { el: Element; before: ChildNode[]; after: ChildNode[] }[]; tree: Moved[]; swap?: { undo: () => void; redo: () => void }; parts?: Step[]; key?: string; at: number };

export class Tape {
  private steps: Step[] = [];
  private undone: Step[] = [];
  private now: Step | null = null;
  private saved: Step | undefined;

  constructor(private live: Live) {}

  get canUndo() { return this.steps.length > 0; }
  get canRedo() { return this.undone.length > 0; }
  get dirty() { return this.steps[this.steps.length - 1] !== this.saved; }
  kept() { this.saved = this.steps[this.steps.length - 1]; }

  /** Make a change that can be taken back. One that fails half way is taken back at once. */
  record(key: string | undefined, change: () => void): void {
    const done = this.start(key);
    try {
      change();
    } catch (e) {
      done(false);
      throw e;
    }
    done(true);
  }
  async recordSlow(change: () => Promise<void>): Promise<void> {
    const done = this.start();
    try {
      await change();
    } catch (e) {
      done(false);
      throw e;
    }
    done(true);
  }
  /** Several changes that are one to the person who made them. */
  async group<T>(go: () => Promise<T>): Promise<T> {
    const from = this.steps.length;
    // A step of its own, so typing just before isn't drawn into this.
    if (from) this.steps[from - 1]!.key = undefined;
    try {
      return await go();
    } finally {
      const parts = this.steps.splice(from);
      if (parts.length) this.steps.push(parts.length === 1 ? parts[0]! : { kids: [], tree: [], parts, at: 0 });
    }
  }
  /** A change to something that isn't XML. */
  swap(how: { undo: () => void; redo: () => void }) {
    this.undone = [];
    this.steps.push({ kids: [], tree: [], swap: how, at: 0 });
  }
  private start(key?: string): (ok: boolean) => void {
    const last = this.steps[this.steps.length - 1];
    // Typing in one place is one thing to undo, not one per letter.
    const same = !!key && last?.key === key && last !== this.saved && Date.now() - last.at < 1200;
    const s: Step = same ? this.steps.pop()! : { kids: [], tree: [], key, at: 0 };
    this.now = s;
    return (ok) => {
      this.now = null;
      if (!ok) return void this.play(s, true);
      for (const k of s.kids) k.after = Array.from(k.el.childNodes);
      s.at = Date.now();
      this.steps.push(s);
      this.undone = [];
    };
  }

  /** Keep what is in `el` aside, and work on a copy of it. */
  touch(el: Element) {
    this.dirt(el);
    if (this.now!.kids.some((k) => k.el === el)) return;
    const before = Array.from(el.childNodes);
    el.replaceChildren(...before.map((n) => n.cloneNode(true)));
    this.now!.kids.push({ el, before, after: [] });
  }
  add(el: Element, parent: Node, ref: Node | null) {
    parent.insertBefore(el, ref);
    this.dirt(el);
    this.now!.tree.push({ el, parent, ref, added: true });
  }
  drop(el: Element) {
    this.dirt(el);
    this.now!.tree.push({ el, parent: el.parentNode!, ref: el.nextSibling, added: false });
    el.remove();
  }
  /** A copy of `el` in its place, to change the whole of it (its attributes too). */
  copy(el: Element): Element {
    if (this.now!.tree.some((t) => t.added && t.el === el)) return el;
    const own = el.cloneNode(true) as Element;
    this.add(own, el.parentNode!, el);
    this.drop(el);
    return own;
  }
  dirt(el: Element) {
    const part = this.live.partOf(el);
    if (part) this.live.changed.add(part);
  }

  private play(s: Step, back: boolean): Element[] {
    if (s.parts) return (back ? [...s.parts].reverse() : s.parts).flatMap((p) => this.play(p, back));
    const put = (t: Moved, on: boolean) => (on ? void t.parent.insertBefore(t.el, t.ref) : t.el.remove());
    if (back) {
      for (const t of [...s.tree].reverse()) put(t, !t.added);
      for (const k of s.kids) k.el.replaceChildren(...k.before);
      s.swap?.undo();
    } else {
      for (const k of s.kids) k.el.replaceChildren(...k.after);
      for (const t of s.tree) put(t, t.added);
      s.swap?.redo();
    }
    return s.kids.map((k) => k.el);
  }
  /** The elements it changed, or null when there is nothing to take back. */
  undo(): Element[] | null {
    const s = this.steps.pop();
    if (!s) return null;
    this.undone.push(s);
    return this.play(s, true);
  }
  redo(): Element[] | null {
    const s = this.undone.pop();
    if (!s) return null;
    this.steps.push(s);
    return this.play(s, false);
  }
}
