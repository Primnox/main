/* Speaking instead of typing: the microphone, knowing when somebody has
 * finished, and the recording as the backend wants it (backend/primnox2/voice).
 *
 * Not the browser's own SpeechRecognition: Edge and Chrome send what was said
 * to Microsoft or Google. The recording goes to Primnox on this computer, is
 * turned into words there, and is kept by neither side.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, errorText } from '../lib/crs';
import { inTauri } from '../lib/updates';
import { isMac } from './shortcuts';

const RATE = 16_000;
/* The backend takes thirty seconds; a little less leaves room for the last word. */
const LONGEST_MS = 29_000;
const TICK_MS = 50;

/** Why this window can't listen, or null when it can. */
export function whyNotListen(): string | null {
  // A Mac app has to declare the microphone, and declaring it would also open it,
  // without a question, to every page in the built-in browser (wry says yes to all).
  if (inTauri() && isMac()) return 'Asking by voice isn’t ready on a Mac yet. Type your question instead.';
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
    return 'This window can’t use a microphone. Type your question instead.';
  }
  return null;
}

/** What a browser's refusal means for the person. */
export function micTrouble(e: unknown): string {
  const name = (e as { name?: string } | null)?.name;
  if (name === 'NotAllowedError' || name === 'SecurityError') return 'Primnox isn’t allowed to use the microphone. Allow it in this computer’s privacy settings, then press it again.';
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return 'No microphone was found. Plug one in, or type your question.';
  if (name === 'NotReadableError' || name === 'AbortError') return 'The microphone couldn’t be used. Another app may have it; close that one and try again.';
  return errorText(e, 'That couldn’t be heard. Try again, or type your question.');
}

/* When somebody has finished: they have said something, and then been quiet for
 * a while. What counts as quiet is learned from the room, since a fan or a café
 * is louder than another person's whisper. */
export class SpeechEnd {
  private floor = 0.02;
  private spoken = 0;
  private quiet = 0;
  private run = 0;
  private waited = 0;

  // A pause for thought in the middle of a question is about a second.
  constructor(private readonly pauseMs = 1800, private readonly waitMs = 8000) {}

  heard(level: number, ms: number): 'waiting' | 'speaking' | 'done' | 'nothing' {
    const loud = level > Math.max(0.01, this.floor * 2.5);
    // Down at once, up slowly: a long sentence must not become the new quiet.
    this.floor += (level - this.floor) * (level < this.floor ? 0.3 : 0.004);
    this.waited += ms;
    if (loud) {
      this.run += ms;
      this.spoken += ms;
      // One loud moment is a key or a door, and doesn't start the pause again.
      if (this.run >= 100) this.quiet = 0;
    } else {
      this.run = 0;
      this.quiet += ms;
    }
    if (this.spoken < 250) return this.waited >= this.waitMs ? 'nothing' : 'waiting';
    return this.quiet >= this.pauseMs ? 'done' : 'speaking';
  }
}

/** One channel, 16 bits a sample. */
export function wavOf(samples: Float32Array, rate = RATE): ArrayBuffer {
  const out = new ArrayBuffer(44 + samples.length * 2);
  const d = new DataView(out);
  const text = (at: number, s: string) => { for (let i = 0; i < s.length; i += 1) d.setUint8(at + i, s.charCodeAt(i)); };
  text(0, 'RIFF');
  d.setUint32(4, 36 + samples.length * 2, true);
  text(8, 'WAVEfmt ');
  d.setUint32(16, 16, true);
  d.setUint16(20, 1, true);
  d.setUint16(22, 1, true);
  d.setUint32(24, rate, true);
  d.setUint32(28, rate * 2, true);
  d.setUint16(32, 2, true);
  d.setUint16(34, 16, true);
  text(36, 'data');
  d.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i += 1) d.setInt16(44 + i * 2, Math.max(-1, Math.min(1, samples[i])) * 32767, true);
  return out;
}

/* Decoded at the rate of the context it is given to, so this also resamples. */
async function samplesOf(recording: Blob): Promise<Float32Array> {
  const heard = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await recording.arrayBuffer());
  const out = new Float32Array(Math.min(heard.length, RATE * 30));
  for (let c = 0; c < heard.numberOfChannels; c += 1) {
    const one = heard.getChannelData(c);
    for (let i = 0; i < out.length; i += 1) out[i] += one[i] / heard.numberOfChannels;
  }
  return out;
}

export type Heard = { text: string; sure: boolean };
export type Listening =
  | { state: 'off' | 'asking' | 'listening' | 'working' }
  /* The one download is still on its way; what was said waits for it. */
  | { state: 'getting'; got: number; size: number };

const wait = (ms: number) => new Promise((r) => { setTimeout(r, ms); });

/** Listen, and hand over the words. `start` again while listening ends it;
 *  otherwise it ends by itself when the person stops speaking. */
export function useListening({ hear, onHeard }: {
  hear: (wav: ArrayBuffer) => Promise<Heard>;
  onHeard: (said: Heard) => void;
}) {
  const [now, setNow] = useState<Listening>({ state: 'off' });
  const [error, setError] = useState<string | null>(null);
  /* How loud it is, written straight to the button as `--level`: twenty
     renders a second for a ring would be a waste. */
  const meter = useRef<HTMLButtonElement>(null);
  const turn = useRef(0);
  const stopNow = useRef<((keep: boolean) => void) | null>(null);
  const latest = useRef({ hear, onHeard });
  latest.current = { hear, onHeard };

  const cancel = useCallback(() => {
    turn.current += 1;
    stopNow.current?.(false);
    stopNow.current = null;
    setNow({ state: 'off' });
  }, []);
  useEffect(() => cancel, [cancel]);

  const read = async (mine: number, recording: Blob) => {
    setNow({ state: 'working' });
    const wav = wavOf(await samplesOf(recording));
    for (;;) {
      const v = await api.voice();
      if (turn.current !== mine) return;
      if (v.state === 'ready') break;
      if (v.state === 'failed') throw new Error(v.reason ?? 'Speech recognition couldn’t start. Type your question instead.');
      if (v.state === 'off') await api.prepareVoice();
      setNow(v.downloading ? { state: 'getting', got: v.got_mb, size: v.size_mb } : { state: 'working' });
      await wait(400);
      if (turn.current !== mine) return;
    }
    setNow({ state: 'working' });
    const said = await latest.current.hear(wav);
    if (turn.current !== mine) return;
    setNow({ state: 'off' });
    latest.current.onHeard(said);
  };

  const start = async () => {
    if (now.state === 'listening') { stopNow.current?.(true); return; }
    if (now.state !== 'off') return;
    const mine = turn.current + 1;
    turn.current = mine;
    const fail = (e: unknown) => {
      if (turn.current !== mine) return;
      setNow({ state: 'off' });
      setError(micTrouble(e));
    };
    setError(null);
    setNow({ state: 'asking' });
    // Fetched and loaded while they speak. Its own troubles are told when its answer is needed.
    void api.prepareVoice().catch(() => undefined);
    let mic: MediaStream;
    try {
      mic = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true, autoGainControl: true } });
    } catch (e) { fail(e); return; }
    if (turn.current !== mine) { mic.getTracks().forEach((t) => t.stop()); return; }
    try {
      const recorder = new MediaRecorder(mic);
      const parts: Blob[] = [];
      const ears = new AudioContext();
      const analyser = ears.createAnalyser();
      analyser.fftSize = 1024;
      ears.createMediaStreamSource(mic).connect(analyser);
      const wave = new Float32Array(analyser.fftSize);
      const end = new SpeechEnd();
      let lasted = 0;
      let last = performance.now();
      const tick = setInterval(() => {
        analyser.getFloatTimeDomainData(wave);
        const level = Math.sqrt(wave.reduce((sum, x) => sum + x * x, 0) / wave.length);
        meter.current?.style.setProperty('--level', Math.min(1, level * 6).toFixed(2));
        const at = performance.now();
        const said = end.heard(level, at - last);
        lasted += at - last;
        last = at;
        if (said === 'nothing') {
          stopNow.current?.(false);
          fail(new Error('Nothing was heard. Check that the right microphone is on, then press it and speak.'));
        } else if (said === 'done' || lasted >= LONGEST_MS) stopNow.current?.(true);
      }, TICK_MS);
      stopNow.current = (keep) => {
        stopNow.current = null;
        clearInterval(tick);
        recorder.onstop = () => {
          // The light by the camera goes out as soon as the listening does.
          mic.getTracks().forEach((t) => t.stop());
          void ears.close();
          if (keep) read(mine, new Blob(parts, { type: recorder.mimeType })).catch(fail);
        };
        if (recorder.state === 'inactive') recorder.onstop(new Event('stop'));
        else recorder.stop();
      };
      recorder.ondataavailable = (e) => { if (e.data.size) parts.push(e.data); };
      recorder.start();
      setNow({ state: 'listening' });
    } catch (e) {
      stopNow.current?.(false);
      mic.getTracks().forEach((t) => t.stop());
      fail(e);
    }
  };

  return { now, error, clearError: () => setError(null), start: () => void start(), cancel, meter };
}
