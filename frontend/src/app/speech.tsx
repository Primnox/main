/* Read a reply aloud (tracker 1.12), with the voices this computer has.
 *
 * Only voices that run on the device (`localService`). Edge's and Windows'
 * "Natural" voices are online: choosing one would send the reply to
 * Microsoft, which a local-first app must not do quietly. No local voice
 * means no button rather than a cloud fallback.
 *
 * What is read is what a listener needs: the reply as plain text, code
 * blocks named rather than spelled out symbol by symbol, link addresses
 * left out. Long replies go in sentence-sized pieces: Chromium stops one
 * long utterance after about fifteen seconds.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { cardsAsText, readCards } from './cards';
import { markdownToPlain } from './plainText';

const CHUNK = 220;

/** The reply as it should sound. */
export function speakable(markdown: string): string {
  // A card is read as its words, not skipped as code.
  const noCode = markdown.replace(/```cards?[ \t]*\n([\s\S]*?)```/g, (_, c: string) => (readCards(c) ? `\n\n${cardsAsText(c)}\n\n` : '')).replace(/```[^\n]*\n[\s\S]*?(```|$)/g, '\n\n(A code block.)\n\n');
  return markdownToPlain(noCode)
    .replace(/\s*\(https?:\/\/[^)\s]+\)/g, '') // "text (url)" from links → "text"
    .replace(/https?:\/\/\S+/g, 'a link')
    .replace(/\t/g, ', ')
    .replace(/[  ]+/g, ' ')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

/** Sentence-sized pieces, none longer than `max` (a very long sentence is cut
 *  at a comma or space). */
export function pieces(text: string, max = CHUNK): string[] {
  const out: string[] = [];
  const sentences = text.match(/[^.!?\n]+[.!?]*["')\]]*[ \t]*|\n+/g) ?? [text];
  let cur = '';
  const push = () => {
    if (cur.trim()) out.push(cur.trim());
    cur = '';
  };
  for (const s of sentences) {
    if (!s.trim()) {
      push();
      continue;
    }
    if ((cur + s).length <= max) {
      cur += s;
      continue;
    }
    push();
    let rest = s;
    while (rest.length > max) {
      const cut = Math.max(rest.lastIndexOf(', ', max), rest.lastIndexOf(' ', max));
      const at = cut > max / 3 ? cut + 1 : max;
      out.push(rest.slice(0, at).trim());
      rest = rest.slice(at);
    }
    cur = rest;
  }
  push();
  return out;
}

type VoiceLike = { lang: string; localService: boolean; default?: boolean; name: string };

/** A voice on this device for the language, else any voice on this device. */
export function pickVoice<V extends VoiceLike>(voices: V[], lang: string): V | null {
  const local = voices.filter((v) => v.localService);
  if (!local.length) return null;
  const base = lang.toLowerCase().split('-')[0];
  const same = (v: V) => v.lang.toLowerCase() === lang.toLowerCase();
  const family = (v: V) => v.lang.toLowerCase().split(/[-_]/)[0] === base;
  return local.find((v) => same(v) && v.default) ?? local.find(same) ?? local.find(family) ?? local.find((v) => v.default) ?? local[0];
}

const synth = (): SpeechSynthesis | null => (typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null);

const language = () => navigator.language || 'en';

/** Whether this computer has a voice of its own. */
function useLocalVoice(): boolean {
  const [available, setAvailable] = useState(false);
  useEffect(() => {
    const s = synth();
    if (!s) return;
    const check = () => setAvailable(!!pickVoice(s.getVoices(), language()));
    check();
    // Voices load late in Chromium.
    s.addEventListener?.('voiceschanged', check);
    return () => s.removeEventListener?.('voiceschanged', check);
  }, []);
  return available;
}

/* What a voice skips or spells out, in words: "30 → 20" was read "30 20". */
const SAID: [RegExp, string][] = [
  [/\s*(→|⟶|➜)\s*/g, ' to '], [/\s*(←)\s*/g, ' from '], [/\s*(↔|⇌)\s*/g, ' to and from '],
  [/(^|[\s(=])[−-](?=\d)/g, '$1minus '], [/\s*−\s*/g, ' minus '], [/(^|[\s(])\+(?=\d)/g, '$1plus '],
  [/\s*≤\s*/g, ' at most '], [/\s*≥\s*/g, ' at least '], [/\s*≠\s*/g, ' is not '], [/\s*≈\s*/g, ' about '], [/\s*×\s*/g, ' times '], [/\s*÷\s*/g, ' divided by '],
  [/²/g, ' squared'], [/³/g, ' cubed'], [/√\s*/g, 'the square root of '], [/[“”"`*_]/g, ''],
];

/** A lesson's words as a voice should say them. */
export const asSpoken = (text: string): string => SAID.reduce((t, [from, to]) => t.replace(from, to), text).replace(/ {2,}/g, ' ').trim();

/** Say one thing with this computer's own voice, then call `done`. The one
 *  before it stops, and what comes back stops this one (`done` then never comes). */
export function sayAloud(text: string, done: () => void): () => void {
  const s = synth();
  const voice = s && pickVoice(s.getVoices(), language());
  let live = true;
  let late: number | undefined;
  const end = () => {
    window.clearTimeout(late);
    if (live) { live = false; done(); }
  };
  const parts = pieces(asSpoken(text));
  if (!s || !voice || !parts.length) {
    late = window.setTimeout(end, 0);
    return () => { live = false; window.clearTimeout(late); };
  }
  s.cancel();
  try {
    parts.forEach((part, i) => {
      const u = new SpeechSynthesisUtterance(part);
      u.voice = voice as SpeechSynthesisVoice;
      u.lang = voice.lang;
      // A piece that fails is passed over: a lesson must not stop for its voice.
      if (i === parts.length - 1) u.onend = u.onerror = end;
      s.speak(u);
    });
    // Some engines never say that they are done. Twice as long as a slow
    // reader needs is long enough to wait.
    late = window.setTimeout(end, 4000 + text.length * 160);
  } catch {
    late = window.setTimeout(end, 0);
  }
  return () => {
    window.clearTimeout(late);
    if (live) { live = false; s.cancel(); }
  };
}

const ALOUD = 'primnox.study-aloud';

/** Lessons read aloud: whether there is a voice, and whether the person
 *  switched it on, which holds for the next lesson too. */
export function useLessonVoice() {
  const available = useLocalVoice();
  const [on, setOn] = useState(() => { try { return localStorage.getItem(ALOUD) === '1'; } catch { return false; } });
  const toggle = useCallback((next: boolean) => {
    setOn(next);
    try { localStorage.setItem(ALOUD, next ? '1' : '0'); } catch { /* it is only remembered for now */ }
  }, []);
  return { available, on: available && on, toggle };
}

/** Which reply is being read, and the controls. One at a time; stopped when
 *  the view goes away. `available` is false without a local voice. */
export function useReadAloud(scope: string) {
  const [reading, setReading] = useState<string | null>(null);
  const available = useLocalVoice();
  const run = useRef(0);

  const stop = useCallback(() => {
    run.current += 1;
    synth()?.cancel();
    setReading(null);
  }, []);

  // Another conversation, or leaving the view: stop reading this one.
  useEffect(() => stop, [scope, stop]);

  const read = useCallback(
    (id: string, markdown: string) => {
      const s = synth();
      if (!s) return;
      const voice = pickVoice(s.getVoices(), language());
      if (!voice) return;
      s.cancel();
      const mine = ++run.current;
      const parts = pieces(speakable(markdown));
      if (!parts.length) return;
      setReading(id);
      try {
        parts.forEach((text, i) => {
          const u = new SpeechSynthesisUtterance(text);
          u.voice = voice as SpeechSynthesisVoice;
          u.lang = voice.lang;
          if (i === parts.length - 1) u.onend = () => run.current === mine && setReading(null);
          u.onerror = () => run.current === mine && setReading(null);
          s.speak(u);
        });
      } catch {
        // The engine refused: never leave "Stop reading" up over silence.
        s.cancel();
        setReading(null);
      }
    },
    [],
  );

  const toggle = useCallback((id: string, markdown: string) => (reading === id ? stop() : read(id, markdown)), [reading, read, stop]);
  return { reading, available, toggle, stop };
}
