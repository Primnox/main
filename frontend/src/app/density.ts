import { useEffect, useState } from 'react';

/* How tightly Primnox packs things (tracker 5.8). Comfortable is Fluent's own
 * spacing; compact and spacious scale Fluent's spacing variables, so every
 * gap, padding and list row follows without each component knowing.
 * Text size is not touched: density is about room, not reading size.
 * Applied as <html data-pnx-density>, read by styles/density.css. */

export type Density = 'compact' | 'comfortable' | 'spacious';
export const DENSITIES: Density[] = ['compact', 'comfortable', 'spacious'];
const KEY = 'primnox.density';
const EVENT = 'pnx-density';

export function readDensity(): Density {
  try {
    const v = window.localStorage.getItem(KEY);
    return v === 'compact' || v === 'spacious' ? v : 'comfortable';
  } catch {
    return 'comfortable';
  }
}

export function applyDensity(d: Density) {
  if (typeof document === 'undefined') return;
  if (d === 'comfortable') delete document.documentElement.dataset.pnxDensity;
  else document.documentElement.dataset.pnxDensity = d;
}

export function setDensity(d: Density) {
  applyDensity(d);
  try {
    if (d === 'comfortable') window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, d);
  } catch {
    /* storage blocked: it holds until a reload */
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: d }));
}

export function useDensity(): [Density, (d: Density) => void] {
  const [d, setD] = useState<Density>(readDensity);
  useEffect(() => {
    const on = (e: Event) => setD((e as CustomEvent<Density>).detail);
    // Another window of the app changed it.
    const onStorage = (e: StorageEvent) => {
      if (e.key === KEY || e.key === null) {
        const next = readDensity();
        applyDensity(next);
        setD(next);
      }
    };
    window.addEventListener(EVENT, on);
    window.addEventListener('storage', onStorage);
    return () => {
      window.removeEventListener(EVENT, on);
      window.removeEventListener('storage', onStorage);
    };
  }, []);
  return [d, setDensity];
}
