/* Voice in and out for the chat (backend/primnox2/voice/).
 *
 * In: the microphone is recorded here as 16 kHz mono 16-bit WAV, the format
 * the speech engines want, so the backend needs no ffmpeg to read it.
 * Out: replies are read aloud with Qwen3-TTS when the backend has it and a GPU
 * (or the person chose it anyway: it is slow on a CPU), otherwise with the
 * system's own voice through speechSynthesis.
 */
import { API } from './crs';

export const VOICE_RATE = 16000;

export type Heard = {
  text: string;
  language: string;
  language_name: string;
  confidence: number;
  engine: 'whisper' | 'moonshine' | 'sravaani';
  uncertain: boolean;
  picked: boolean;
  alternatives: { code: string; name: string; p: number }[];
  seconds: number;
};

export type VoiceStatus = {
  engines: Record<'whisper' | 'moonshine' | 'sravaani', { available: boolean; model: string | null }> & {
    /** Used when this build has no speech models of its own (voice/cloud.py). */
    cloud?: { available: boolean; model: string | null; host: string | null; protocol: string; in_use: boolean };
  };
  /** Live captions: only with speech models on this computer. */
  live?: boolean;
  languages: { code: string; name: string; native: string; recognised: boolean; detected: boolean }[];
  reply_language: string;
  tts: { available: boolean; gpu: boolean | null; model: string; speakers: string[] };
};

async function failure(r: Response): Promise<Error> {
  try {
    const d = await r.json();
    return new Error(typeof d?.detail === 'string' ? d.detail : `${r.status} ${r.statusText}`);
  } catch {
    return new Error(`${r.status} ${r.statusText}`);
  }
}

export async function transcribe(wav: Blob, language?: string): Promise<Heard> {
  const q = language ? `?language=${encodeURIComponent(language)}` : '';
  const r = await fetch(`${API}/voice/transcribe${q}`, { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav });
  if (!r.ok) throw await failure(r);
  return r.json();
}

/** The likeliest languages in a recording so far, best first (live captions). */
export async function detect(wav: Blob): Promise<{ languages: { code: string; name: string; p: number }[] }> {
  const r = await fetch(`${API}/voice/detect`, { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav });
  if (!r.ok) throw await failure(r);
  return r.json();
}

export async function voiceStatus(): Promise<VoiceStatus> {
  const r = await fetch(`${API}/voice/status`);
  if (!r.ok) throw await failure(r);
  return r.json();
}

/** A transcript worth a warning: an Indian language heard by Whisper, which
 *  measured near 99% character error on Bengali (docs/VOICE.md). */
export const lowAccuracy = (h: Heard) => h.engine === 'whisper' && h.language !== 'en';

/* ── recording ─────────────────────────────────────────────────────────── */
export function encodeWav(samples: Float32Array, rate = VOICE_RATE): Blob {
  return new Blob([wavBuffer(samples, rate)], { type: 'audio/wav' });
}

export function wavBuffer(samples: Float32Array, rate = VOICE_RATE): ArrayBuffer {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buffer);
  const text = (at: number, s: string) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
  text(0, 'RIFF');
  v.setUint32(4, 36 + samples.length * 2, true);
  text(8, 'WAVE');
  text(12, 'fmt ');
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true);            // PCM
  v.setUint16(22, 1, true);            // mono
  v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true);
  v.setUint16(34, 16, true);
  text(36, 'data');
  v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return buffer;
}

/** Linear resampling, for a webview that would not open a 16 kHz context. */
export function resample(input: Float32Array, from: number, to = VOICE_RATE): Float32Array {
  if (from === to) return input;
  const out = new Float32Array(Math.round((input.length * to) / from));
  const step = (input.length - 1) / Math.max(1, out.length - 1);
  for (let i = 0; i < out.length; i++) {
    const x = i * step;
    const j = Math.floor(x);
    out[i] = input[j] + (input[Math.min(j + 1, input.length - 1)] - input[j]) * (x - j);
  }
  return out;
}

export type Recording = {
  stop: () => Promise<Blob>;
  cancel: () => void;
  /** The recording so far, as WAV, without stopping it (live captions). */
  snapshot: () => Blob;
  seconds: () => number;
};

export async function record(): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  let ctx: AudioContext;
  try {
    ctx = new AudioContext({ sampleRate: VOICE_RATE });
  } catch {
    ctx = new AudioContext();
  }
  const source = ctx.createMediaStreamSource(stream);
  // ScriptProcessor is deprecated but present in every Chromium webview, and
  // needs no separate worklet file in the bundle.
  const node = ctx.createScriptProcessor(4096, 1, 1);
  const chunks: Float32Array[] = [];
  node.onaudioprocess = (e) => chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
  source.connect(node);
  node.connect(ctx.destination);
  const close = () => {
    node.disconnect();
    source.disconnect();
    stream.getTracks().forEach((t) => t.stop());
    ctx.close().catch(() => undefined);
  };
  const collect = () => {
    const all = new Float32Array(chunks.reduce((n, c) => n + c.length, 0));
    let at = 0;
    for (const c of chunks) {
      all.set(c, at);
      at += c.length;
    }
    return encodeWav(resample(all, ctx.sampleRate));
  };
  return {
    stop: async () => {
      close();
      return collect();
    },
    cancel: close,
    snapshot: collect,
    seconds: () => chunks.reduce((n, c) => n + c.length, 0) / ctx.sampleRate,
  };
}

/* ── reading replies aloud ─────────────────────────────────────────────── */
const NATURAL_KEY = 'primnox.voice.natural';

/** Whether to use Qwen3-TTS: on a GPU by default; on a CPU only when chosen. */
export function prefersNaturalVoice(status: VoiceStatus | null): boolean {
  if (!status?.tts?.available) return false;
  try {
    const chosen = localStorage.getItem(NATURAL_KEY);
    if (chosen !== null) return chosen === '1';
  } catch {
    /* storage blocked: fall through to the default */
  }
  return status.tts?.gpu === true;
}

let playing: HTMLAudioElement | null = null;
let speaking = 0;          // bumped to abandon a reply still being spoken

/** A reply in pieces of about a sentence (never cutting a word), so the first
 *  can play while the next is made. */
export function sentences(text: string, max = 220): string[] {
  const clean = text.replace(/```[\s\S]*?```/g, ' ').replace(/\s+/g, ' ').trim();
  const parts = clean.match(/[^.!?।]+[.!?।]+["')\]]*|[^.!?।]+$/g) ?? [];
  const out: string[] = [];
  for (const raw of parts.map((p) => p.trim()).filter(Boolean)) {
    let rest = raw;
    while (rest.length > max) {
      const cut = rest.lastIndexOf(' ', max);
      out.push(rest.slice(0, cut > 0 ? cut : max).trim());
      rest = rest.slice(cut > 0 ? cut : max).trim();
    }
    if (rest) out.push(rest);
  }
  return out;
}

async function fetchSpeech(text: string): Promise<string> {
  const r = await fetch(`${API}/voice/speak`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
  });
  if (!r.ok) throw await failure(r);
  return URL.createObjectURL(await r.blob());
}

function play(url: string): Promise<void> {
  return new Promise((resolve, reject) => {
    playing = new Audio(url);
    playing.onended = () => {
      URL.revokeObjectURL(url);
      resolve();
    };
    playing.onerror = () => reject(new Error('playback failed'));
    playing.play().catch(reject);
  });
}

export function stopSpeaking() {
  speaking += 1;
  playing?.pause();
  playing = null;
  try {
    window.speechSynthesis?.cancel();
  } catch {
    /* nothing was speaking */
  }
}

export async function speak(text: string, status: VoiceStatus | null): Promise<'natural' | 'system' | 'none'> {
  stopSpeaking();
  const mine = speaking;
  if (prefersNaturalVoice(status)) {
    const parts = sentences(text);
    try {
      // Make the next piece while the current one plays.
      let next = parts.length ? fetchSpeech(parts[0]) : null;
      for (let i = 0; next && i < parts.length; i++) {
        const url = await next;
        if (speaking !== mine) return 'natural';
        next = i + 1 < parts.length ? fetchSpeech(parts[i + 1]) : null;
        await play(url);
        if (speaking !== mine) return 'natural';
      }
      return 'natural';
    } catch {
      if (speaking !== mine) return 'natural';
      /* fall back to the system voice below */
    }
  }
  try {
    if (!window.speechSynthesis || typeof SpeechSynthesisUtterance === 'undefined') return 'none';
    const u = new SpeechSynthesisUtterance(text.replace(/```[\s\S]*?```/g, ' ').replace(/[*_#`>]/g, ' ').slice(0, 1200));
    u.lang = 'en-IN';
    const voices = window.speechSynthesis.getVoices();
    u.voice = voices.find((v) => v.lang === 'en-IN') ?? voices.find((v) => v.lang.startsWith('en')) ?? null;
    window.speechSynthesis.speak(u);
    return 'system';
  } catch {
    return 'none';
  }
}
