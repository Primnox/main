/* Two display choices that live on <html> as data attributes, so a stylesheet
 * can read them and nothing has to re-render:
 *   data-pnx-reply-font="serif"  replies are set in a serif face (density.css)
 *   data-pnx-motion="reduced"    animations and transitions are cut to nothing,
 *                                whatever the system's own setting says
 * Both are remembered in localStorage and applied at startup (main.tsx). */

type Pref = { key: string; attr: 'pnxReplyFont' | 'pnxMotion'; value: string };

const REPLY_FONT: Pref = { key: 'primnox.replyFont', attr: 'pnxReplyFont', value: 'serif' };
const MOTION: Pref = { key: 'primnox.reduceMotion', attr: 'pnxMotion', value: 'reduced' };

const read = (p: Pref): boolean => {
  try {
    return window.localStorage.getItem(p.key) === 'on';
  } catch {
    return false;
  }
};

const apply = (p: Pref, on: boolean) => {
  if (typeof document === 'undefined') return;
  if (on) document.documentElement.dataset[p.attr] = p.value;
  else delete document.documentElement.dataset[p.attr];
};

const set = (p: Pref, on: boolean) => {
  apply(p, on);
  try {
    if (on) window.localStorage.setItem(p.key, 'on');
    else window.localStorage.removeItem(p.key);
  } catch {
    /* storage blocked: it holds until a reload */
  }
};

export const readSerifReplies = () => read(REPLY_FONT);
export const setSerifReplies = (on: boolean) => set(REPLY_FONT, on);
export const readReduceMotion = () => read(MOTION);
export const setReduceMotion = (on: boolean) => set(MOTION, on);

export function applyDisplayPrefs() {
  apply(REPLY_FONT, read(REPLY_FONT));
  apply(MOTION, read(MOTION));
}
