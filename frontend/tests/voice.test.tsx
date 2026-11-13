/* The voice pieces of the composer: the WAV the mic produces, the review bar,
 * re-running a recording in another language, and reading replies aloud. The
 * microphone and the backend are stand-ins; the recognition itself is measured
 * against real speech on the backend (docs/VOICE.md). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';

const heard = (over: Record<string, unknown> = {}) => ({
  text: 'நாளை காலை ஒன்பது மணிக்கு நினைவூட்டு', language: 'ta', language_name: 'Tamil', confidence: 0.92,
  engine: 'sravaani', uncertain: false, picked: false, alternatives: [], seconds: 1.2, ...over,
});
const status = {
  engines: {}, reply_language: 'en', tts: { available: false, gpu: null, model: '', speakers: [] },
  languages: [
    { code: 'ta', name: 'Tamil', native: 'தமிழ்', recognised: true, detected: true },
    { code: 'ml', name: 'Malayalam', native: 'മലയാളം', recognised: true, detected: true },
    { code: 'or', name: 'Odia', native: 'ଓଡ଼ିଆ', recognised: false, detected: false },
  ],
};

const transcribe = vi.fn();
const detectMock = vi.fn(async () => ({ languages: [{ code: 'hi', name: 'Hindi', p: 0.9 }] }));
const speakMock = vi.fn(async () => 'system');
vi.mock('../src/lib/voice', async (original) => {
  const real = await original<typeof import('../src/lib/voice')>();
  return {
    ...real,
    record: vi.fn(async () => ({
      stop: async () => real.encodeWav(new Float32Array(16000)), cancel: () => undefined,
      snapshot: () => real.encodeWav(new Float32Array(48000)), seconds: () => 3,
    })),
    transcribe: (...args: unknown[]) => transcribe(...args),
    detect: (...args: unknown[]) => detectMock(...(args as [])),
    voiceStatus: vi.fn(async () => status),
    speak: (...args: unknown[]) => speakMock(...(args as [])),
  };
});

const voice = await import('../src/lib/voice');
const { HeardBar, MicButton, useReadAloud, useVoiceInput } = await import('../src/app/VoiceInput');

afterEach(() => {
  transcribe.mockReset();
  detectMock.mockClear();
  speakMock.mockClear();
  try {
    localStorage.clear();
  } catch {
    /* no storage */
  }
});

describe('the recording', () => {
  it('is 16 kHz mono 16-bit WAV', async () => {
    const v = new DataView(voice.wavBuffer(new Float32Array([0, 0.5, -0.5, 1])));
    const tag = (at: number) => String.fromCharCode(...[0, 1, 2, 3].map((i) => v.getUint8(at + i)));
    expect([tag(0), tag(8), tag(36)]).toEqual(['RIFF', 'WAVE', 'data']);
    expect([v.getUint16(22, true), v.getUint32(24, true), v.getUint16(34, true), v.getUint32(40, true)]).toEqual([1, 16000, 16, 8]);
    expect(v.getInt16(44 + 3 * 2, true)).toBe(32767);
  });

  it('a 48 kHz recording is resampled to 16 kHz', () => {
    expect(voice.resample(new Float32Array(48000), 48000).length).toBe(16000);
  });
});

describe('which voice reads replies', () => {
  const s = (tts: Record<string, unknown>) => ({ ...status, tts: { ...status.tts, ...tts } }) as never;
  it('Qwen3-TTS on a GPU by default, the system voice on a CPU unless chosen', () => {
    expect(voice.prefersNaturalVoice(s({ available: true, gpu: true }))).toBe(true);
    expect(voice.prefersNaturalVoice(s({ available: true, gpu: false }))).toBe(false);
    localStorage.setItem('primnox.voice.natural', '1');
    expect(voice.prefersNaturalVoice(s({ available: true, gpu: false }))).toBe(true);
    expect(voice.prefersNaturalVoice(s({ available: false, gpu: true }))).toBe(false);
    expect(voice.prefersNaturalVoice({} as never)).toBe(false);
  });
});

function Harness({ onText, liveEveryMs }: { onText: (t: string, prev: string | null) => void; liveEveryMs?: number }) {
  const v = useVoiceInput(onText, { liveEveryMs: liveEveryMs ?? 60_000 });
  return (
    <PrimnoxFluentProvider>
      <MicButton phase={v.phase} onClick={v.toggle} />
      <HeardBar voice={v} />
      <output data-testid="meta">{JSON.stringify(v.meta ?? null)}</output>
    </PrimnoxFluentProvider>
  );
}

describe('speaking into the composer', () => {
  it('records, shows what was heard and in which language, and keeps it for the message', async () => {
    transcribe.mockResolvedValueOnce(heard());
    const onText = vi.fn();
    render(<Harness onText={onText} />);
    fireEvent.click(screen.getByRole('button', { name: /Speak/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Stop and transcribe' }));
    expect(await screen.findByText('Tamil')).toBeInTheDocument();
    expect(screen.getByRole('status', { name: 'What was heard' })).toHaveTextContent('92% sure');
    expect(onText).toHaveBeenCalledWith(heard().text, null);
    expect(screen.getByTestId('meta')).toHaveTextContent('{"language":"ta","uncertain":false}');
    // A language no engine here can transcribe is shown but cannot be picked.
    expect(screen.getByRole('option', { name: /Odia .*needs SraVaani/ })).toBeDisabled();
  });

  it('re-runs the same recording in the language picked, replacing the text', async () => {
    transcribe.mockResolvedValueOnce(heard({ uncertain: true, confidence: 0.48, alternatives: [{ code: 'ml', name: 'Malayalam', p: 0.4 }] }));
    transcribe.mockResolvedValueOnce(heard({ text: 'മലയാളം', language: 'ml', language_name: 'Malayalam', picked: true, confidence: 1 }));
    const onText = vi.fn();
    render(<Harness onText={onText} />);
    fireEvent.click(screen.getByRole('button', { name: /Speak/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Stop and transcribe' }));
    expect(await screen.findByRole('status', { name: 'What was heard' })).toHaveTextContent('or Malayalam?');
    fireEvent.change(screen.getByLabelText('The language that was spoken'), { target: { value: 'ml' } });
    await waitFor(() => expect(transcribe).toHaveBeenCalledTimes(2));
    expect(transcribe.mock.calls[1][1]).toBe('ml');
    await waitFor(() => expect(onText).toHaveBeenLastCalledWith('മലയാളം', heard().text));
    expect(screen.getByRole('status', { name: 'What was heard' })).toHaveTextContent('(chosen)');
  });

  it('warns when an Indian language came from the low-accuracy engine', async () => {
    transcribe.mockResolvedValueOnce(heard({ engine: 'whisper' }));
    render(<Harness onText={() => undefined} />);
    fireEvent.click(screen.getByRole('button', { name: /Speak/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Stop and transcribe' }));
    expect(await screen.findByText(/transcribed by Whisper, which gets much of it wrong/)).toBeInTheDocument();
  });

  it('says why when nothing could be heard', async () => {
    transcribe.mockRejectedValueOnce(new Error('That recording is too short to hear anything in.'));
    render(<Harness onText={() => undefined} />);
    fireEvent.click(screen.getByRole('button', { name: /Speak/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Stop and transcribe' }));
    expect(await screen.findByText('That recording is too short to hear anything in.')).toBeInTheDocument();
  });

  it('puts nothing in the message box when no words were heard', async () => {
    transcribe.mockResolvedValueOnce(heard({ text: '' }));
    const onText = vi.fn();
    render(<Harness onText={onText} />);
    fireEvent.click(screen.getByRole('button', { name: /Speak/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Stop and transcribe' }));
    expect(await screen.findByText(/Didn't catch any words/)).toBeInTheDocument();
    expect(onText).not.toHaveBeenCalled();
  });
});

describe('live captions', () => {
  it('names the language once, then shows what has been said so far; Stop runs the full transcript', async () => {
    transcribe.mockImplementation(async (_wav: Blob, language?: string) =>
      language ? heard({ text: 'मुझे कल', language: 'hi', language_name: 'Hindi', picked: true })
               : heard({ text: 'मुझे कल याद दिलाना', language: 'hi', language_name: 'Hindi' }));
    render(<Harness onText={() => undefined} liveEveryMs={15} />);
    fireEvent.click(screen.getByRole('button', { name: /Speak/ }));
    const caption = await screen.findByRole('status', { name: 'Live caption' });
    expect(caption).toHaveTextContent('Listening · Hindi');
    await waitFor(() => expect(screen.getByRole('status', { name: 'Live caption' })).toHaveTextContent('मुझे कल'));
    expect(detectMock).toHaveBeenCalledTimes(1);                         // named once, not every step
    fireEvent.click(screen.getByRole('button', { name: 'Stop and transcribe' }));
    expect(await screen.findByRole('status', { name: 'What was heard' })).toHaveTextContent('Hindi');
    expect(transcribe.mock.calls.at(-1)?.[1]).toBeUndefined();          // the final pass detects on its own
    expect(screen.queryByRole('status', { name: 'Live caption' })).toBeNull();
  });
});

describe('reading replies aloud', () => {
  const turn = (id: string, s: string, text = `reply ${id}`) => ({ id, status: s, assistantText: text });

  it('reads each new finished reply once, and none of the ones already there', () => {
    localStorage.setItem('primnox.voice.read-aloud', '1');
    const { rerender } = renderHook(({ turns }) => useReadAloud(turns, null), { initialProps: { turns: [turn('a', 'completed')] } });
    rerender({ turns: [turn('a', 'completed'), turn('b', 'running', '')] });
    expect(speakMock).not.toHaveBeenCalled();
    rerender({ turns: [turn('a', 'completed'), turn('b', 'completed')] });
    rerender({ turns: [turn('a', 'completed'), turn('b', 'completed')] });
    expect(speakMock).toHaveBeenCalledTimes(1);
    expect(speakMock.mock.calls[0][0]).toBe('reply b');
  });

  it('is off by default', () => {
    const { result, rerender } = renderHook(({ turns }) => useReadAloud(turns, null), { initialProps: { turns: [] as ReturnType<typeof turn>[] } });
    expect(result.current.on).toBe(false);
    rerender({ turns: [turn('c', 'completed')] });
    expect(speakMock).not.toHaveBeenCalled();
  });
});

describe('speaking a reply in pieces', () => {
  it('splits at sentence ends, including the Devanagari danda, and never mid-word', () => {
    expect(voice.sentences('Done. Your reminder is set for 9! Anything else?')).toEqual(['Done.', 'Your reminder is set for 9!', 'Anything else?']);
    expect(voice.sentences('Code: ```print(1)``` then this.')).toEqual(['Code: then this.']);
    const long = voice.sentences(`${'word '.repeat(80)}end.`, 50);
    expect(long.every((p) => p.length <= 50 && !p.startsWith(' '))).toBe(true);
    expect(long.join(' ')).toBe(`${'word '.repeat(80)}end.`.trim());
  });
});
