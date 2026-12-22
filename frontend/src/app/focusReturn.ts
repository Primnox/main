/* A closing dialog gives focus back to what opened it.
 *
 * Fluent does this only for a dialog opened by its own DialogTrigger. Nearly every one here is opened from a
 * menu or by state, and those dropped focus on the page itself: someone working by keyboard started again from
 * the top after every Rename, and on a phone the open sidebar stayed hidden from a screen reader.
 *
 * One listener for the whole app. It keeps the last few places focus was. When a dialog that held focus leaves
 * the page and nothing else took focus, it goes to the latest of those still there; if that is gone too (the
 * chat was deleted), to its neighbour. */

const SURFACE = '[role="dialog"], [role="alertdialog"]';
const STOP = 'button:not([disabled]), a[href], input:not([disabled]):not([type="hidden"]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';
const WRITES = 'textarea, input:not([type]), input[type="text"], input[type="search"], input[type="email"], input[type="password"], input[type="number"], [contenteditable="true"]';
/** The neighbour is looked for no further out than this. */
const EDGE = 'nav, main, aside, [role="navigation"], [role="main"], [role="dialog"], [role="alertdialog"]';
const KEPT = 12;

type Step = { was: Element; next: Element | null; before: Element | null; parent: Element };

const usable = (e: Element): e is HTMLElement =>
  e.isConnected && e instanceof HTMLElement && !e.matches(':disabled') && !e.closest('[inert]') && (e.checkVisibility?.({ visibilityProperty: true }) ?? true);

const firstStop = (e: Element | null): HTMLElement | null =>
  !e?.isConnected ? null : e.matches(STOP) && usable(e) ? e : ([...e.querySelectorAll(STOP)].find(usable) as HTMLElement | undefined) ?? null;

/** The way out from an element, with who stood beside each step, taken while it is still on the page. */
function wayOut(from: Element): Step[] {
  const steps: Step[] = [];
  for (let e = from; e.parentElement && !e.matches(EDGE); e = e.parentElement)
    steps.push({ was: e, next: e.nextElementSibling, before: e.previousElementSibling, parent: e.parentElement });
  return steps;
}

function neighbour(steps: Step[]): HTMLElement | null {
  for (const s of steps) {
    if (s.was.isConnected) return firstStop(s.was);
    const found = firstStop(s.next) ?? firstStop(s.before) ?? firstStop(s.parent);
    if (found) return found;
  }
  return null;
}

export function keepFocus(doc: Document = document): () => void {
  let trail: WeakRef<Element>[] = [];
  let touch = false;
  /** The dialogs focus has been in, each with how to stop waiting for it to close. */
  const open = new Map<Element, () => void>();
  let stopLanded = () => {};

  /** Calls back once `e` is off the page. Only its own ancestors are watched: a reply streaming in elsewhere costs nothing. */
  const whenGone = (e: Element, then: () => void) => {
    const watch = new MutationObserver(() => {
      if (e.isConnected) return;
      watch.disconnect();
      // After Fluent's own return (a timer of 0) and whatever the app does on closing.
      setTimeout(then, 20);
    });
    for (let p = e.parentElement; p; p = p.parentElement) watch.observe(p, { childList: true });
    return () => watch.disconnect();
  };

  const land = (places: Element[], steps: Step[]) => {
    if (doc.activeElement && doc.activeElement !== doc.body) return;
    // Another dialog still open keeps focus inside itself.
    const modal = [...doc.querySelectorAll<HTMLElement>('[aria-modal="true"]')].filter(usable).pop();
    const fits = (e: HTMLElement | null): e is HTMLElement =>
      // A text box would bring a phone's keyboard up over what the person is looking at.
      !!e && usable(e) && (!modal || modal.contains(e)) && !(touch && e.matches(WRITES));
    const direct = places[0] && usable(places[0]) ? places[0] : null;
    const to = [direct, neighbour(steps), ...places.slice(1)].find((e) => fits(e as HTMLElement | null)) as HTMLElement | undefined;
    if (!to) return;
    const after = wayOut(to);
    to.focus({ preventScroll: true });
    // Deleting a chat closes the question first and takes the row away a moment later.
    stopLanded = whenGone(to, () => land([], after));
  };

  const onFocus = (ev: FocusEvent) => {
    const e = ev.target as Element;
    if (!(e instanceof Element)) return;
    stopLanded();
    const surface = e.closest(SURFACE);
    if (surface && !open.has(surface)) {
      const places = trail.map((r) => r.deref()).filter((x): x is Element => !!x?.isConnected && !surface.contains(x) && !x.closest('[role="menu"]')).reverse();
      const steps = places[0] ? wayOut(places[0]) : [];
      open.set(surface, whenGone(surface, () => {
        open.delete(surface);
        land(places, steps);
      }));
    }
    // One place for each dialog, or a long form in one would push out what opened it.
    trail = [...trail.filter((r) => {
      const x = r.deref();
      return x && x !== e && !(surface && surface.contains(x));
    }), new WeakRef(e)].slice(-KEPT);
  };
  const onPointer = (ev: PointerEvent) => { touch = ev.pointerType === 'touch'; };
  const onKey = () => { touch = false; };

  doc.addEventListener('focusin', onFocus);
  doc.addEventListener('pointerdown', onPointer, true);
  doc.addEventListener('keydown', onKey, true);
  return () => {
    stopLanded();
    open.forEach((stop) => stop());
    doc.removeEventListener('focusin', onFocus);
    doc.removeEventListener('pointerdown', onPointer, true);
    doc.removeEventListener('keydown', onKey, true);
  };
}
