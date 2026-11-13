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
  engines: Record<'whisper' | 'moonshine' | 'sravaani', { available: boolean; model: string | null }>;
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

export type Recording = { stop: () => Promise<Blob>; cancel: () => void };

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
  return {
    stop: async () => {
      close();
      const all = new Float32Array(chunks.reduce((n, c) => n + c.length, 0));
      let at = 0;
      for (const c of chunks) {
        all.set(c, at);
        at += c.length;
      }
      return encodeWav(resample(all, ctx.sampleRate));
    },
    cancel: close,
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

export function stopSpeaking() {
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
  if (prefersNaturalVoice(status)) {
    try {
      const r = await fetch(`${API}/voice/speak`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
      });
      if (!r.ok) throw await failure(r);
      const url = URL.createObjectURL(await r.blob());
      playing = new Audio(url);
      playing.onended = () => URL.revokeObjectURL(url);
      await playing.play();
      return 'natural';
    } catch {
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
