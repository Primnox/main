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
import { cardsInWords } from './cards';
import { markdownToPlain } from './plainText';

const CHUNK = 220;

/** The reply as it should sound. */
export function speakable(markdown: string): string {
  // A card is read as its words, not skipped as code.
  const noCode = cardsInWords(markdown).replace(/```[^\n]*\n[\s\S]*?(```|$)/g, '\n\n(A code block.)\n\n');
  return markdownToPlain(noCode)
    .replace(/\s*\(https?:\/\/[^)\s]+\)/g, '') // "text (url)" from links → "text"
    .replace(/https?:\/\/\S+/g, 'a link')
    .replace(/☑\s*/g, 'Done: ')
    .replace(/☐\s*/g, 'To do: ') // left out, one still to do sounded like any other line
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

/** Which reply is being read, and the controls. One at a time; stopped when
 *  the view goes away. `available` is false without a local voice. */
export function useReadAloud(scope: string) {
  const [reading, setReading] = useState<string | null>(null);
  const [available, setAvailable] = useState(false);
  const run = useRef(0);

  useEffect(() => {
    const s = synth();
    if (!s) return;
    const check = () => setAvailable(!!pickVoice(s.getVoices(), navigator.language || 'en'));
    check();
    // Voices load late in Chromium.
    s.addEventListener?.('voiceschanged', check);
    return () => s.removeEventListener?.('voiceschanged', check);
  }, []);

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
      const voice = pickVoice(s.getVoices(), navigator.language || 'en');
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
