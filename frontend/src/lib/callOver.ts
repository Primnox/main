/* Getting somebody's attention when Primnox isn't what they are looking at: a system notification when allowed, the
 * taskbar button lit until they come, and a mark in the window's title. And two soft notes, looking or not. */
import { inTauri } from './updates';

export function callOver(title: string, body: string, tag: string) {
  if (document.hasFocus()) return;
  if (!document.title.startsWith('● ')) document.title = `● ${document.title}`;
  window.addEventListener('focus', () => {
    if (document.title.startsWith('● ')) document.title = document.title.slice(2);
  }, { once: true });
  try {
    if ('Notification' in window && Notification.permission === 'granted') {
      const n = new Notification(title, { body, tag });
      n.onclick = () => window.focus();
    }
  } catch {
    /* no notifications here: the taskbar and the title say it */
  }
  if (inTauri()) void import('@tauri-apps/api/core').then(({ invoke }) => invoke('attention')).catch(() => undefined);
}

/** Two notes, a fourth apart, a quarter as loud as they could be. Silent where the window may not make a sound yet. */
export function chime() {
  try {
    const ctx = new AudioContext();
    const out = ctx.createGain();
    out.gain.value = 0.25;
    out.connect(ctx.destination);
    [587.33, 783.99].forEach((hz, i) => {
      const at = ctx.currentTime + i * 0.17;
      const note = ctx.createOscillator();
      const loud = ctx.createGain();
      note.frequency.value = hz;
      loud.gain.setValueAtTime(0, at);
      loud.gain.linearRampToValueAtTime(1, at + 0.015);
      loud.gain.exponentialRampToValueAtTime(0.001, at + 0.9);
      note.connect(loud).connect(out);
      note.start(at);
      note.stop(at + 0.95);
    });
    window.setTimeout(() => void ctx.close().catch(() => undefined), 1600);
  } catch {
    /* no sound here */
  }
}
