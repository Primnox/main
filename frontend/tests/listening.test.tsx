/* Asking by voice: knowing when somebody has finished, the recording as the
 * backend takes it, and what the ask bar does with the words. The microphone
 * is a stand-in whose loudness the tests set. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { AskBar } from '../src/app/views/study/StudyBars';
import { SpeechEnd, micTrouble, wavOf, whyNotListen } from '../src/app/listening';

/** What `SpeechEnd` says after each stretch of [loudness, milliseconds]. */
const through = (end: SpeechEnd, ...parts: [number, number][]) => {
  let said = 'waiting';
  for (const [level, ms] of parts) {
    for (let t = 0; t < ms; t += 50) {
      said = end.heard(level, 50);
      if (said === 'done' || said === 'nothing') return said;
    }
  }
  return said;
};

describe('when somebody has finished', () => {
  it('after they have spoken and then been quiet, not at a pause for thought', () => {
    expect(through(new SpeechEnd(), [0.002, 1000], [0.1, 900], [0.002, 1200], [0.1, 600])).toBe('speaking');
    expect(through(new SpeechEnd(), [0.002, 1000], [0.1, 900], [0.002, 1200], [0.1, 600], [0.002, 1900])).toBe('done');
  });

  it('a silent microphone is given up on, and a click isn’t a word', () => {
    expect(through(new SpeechEnd(), [0.002, 7900])).toBe('waiting');
    expect(through(new SpeechEnd(), [0.002, 8100])).toBe('nothing');
    expect(through(new SpeechEnd(), [0.002, 1000], [0.4, 100], [0.002, 7100])).toBe('nothing');
    // Nor does one start the pause again.
    expect(through(new SpeechEnd(), [0.1, 900], [0.002, 1000], [0.4, 50], [0.002, 800])).toBe('done');
  });

  it('a room with a fan in it has its own quiet', () => {
    expect(through(new SpeechEnd(), [0.03, 1500], [0.15, 1200], [0.03, 1900])).toBe('done');
    expect(through(new SpeechEnd(), [0.15, 1200], [0.03, 1900])).toBe('done');   // speaking from the first moment
  });
});

it('a recording is 16 kHz, one channel, 16 bits', () => {
  const d = new DataView(wavOf(new Float32Array([0, 1, -1, 2])));
  const text = (at: number) => String.fromCharCode(...[0, 1, 2, 3].map((i) => d.getUint8(at + i)));
  expect([text(0), text(8), text(12), text(36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data']);
  expect([d.getUint16(20, true), d.getUint16(22, true), d.getUint32(24, true), d.getUint16(34, true), d.getUint32(40, true)]).toEqual([1, 1, 16000, 16, 8]);
  expect([0, 1, 2, 3].map((i) => d.getInt16(44 + i * 2, true))).toEqual([0, 32767, -32767, 32767]);
});

it('a refusal says what to do about it', () => {
  const said = (name: string) => micTrouble(Object.assign(new Error('raw'), { name }));
  expect(said('NotAllowedError')).toMatch(/isn’t allowed to use the microphone/);
  expect(said('NotFoundError')).toMatch(/No microphone was found/);
  expect(said('NotReadableError')).toMatch(/Another app may have it/);
  expect(micTrouble(new Error('Nothing was heard.'))).toBe('Nothing was heard.');
});

// ── the ask bar ──────────────────────────────────────────────────────────────
let loud = 0;
let stopped = 0;
let voice: { state: string; downloading: boolean; got_mb: number; size_mb: number; reason: string | null };
const getUserMedia = vi.fn();

class FakeRecorder {
  state = 'inactive';
  mimeType = 'audio/webm';
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: ((e: Event) => void) | null = null;
  start() { this.state = 'recording'; }
  stop() { this.state = 'inactive'; this.ondataavailable?.({ data: new Blob(['x']) }); this.onstop?.(new Event('stop')); }
}
class FakeContext {
  createAnalyser() { return { fftSize: 1024, getFloatTimeDomainData: (a: Float32Array) => a.fill(loud) }; }
  createMediaStreamSource() { return { connect: () => undefined }; }
  close() { return Promise.resolve(); }
}
class FakeOffline {
  decodeAudioData() { return Promise.resolve({ length: 16000, numberOfChannels: 1, getChannelData: () => new Float32Array(16000) }); }
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'performance', 'requestAnimationFrame'] });
  loud = 0;
  stopped = 0;
  voice = { state: 'ready', downloading: false, got_mb: 0, size_mb: 295, reason: null };
  getUserMedia.mockReset().mockImplementation(() => Promise.resolve({ getTracks: () => [{ stop: () => { stopped += 1; } }] }));
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } });
  vi.stubGlobal('MediaRecorder', FakeRecorder);
  vi.stubGlobal('AudioContext', FakeContext);
  vi.stubGlobal('OfflineAudioContext', FakeOffline);
  Blob.prototype.arrayBuffer ??= () => Promise.resolve(new ArrayBuffer(1));
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(voice), { status: 200, headers: { 'Content-Type': 'application/json' } })));
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const mic = (name = 'Ask by voice') => screen.getByRole('button', { name });
const box = () => screen.getByRole('textbox', { name: 'Ask about what’s selected' });
const bar = (props: Partial<Parameters<typeof AskBar>[0]> = {}) => (
  <PrimnoxFluentProvider>
    <AskBar selection={[]} onRemove={vi.fn()} onAsk={vi.fn().mockResolvedValue(undefined)} disabled={false} lessonId="ls_1"
      onHear={vi.fn().mockResolvedValue({ text: 'Why two turns?', sure: true })} {...props} />
  </PrimnoxFluentProvider>
);
const speak = async () => {
  fireEvent.click(mic());
  await pass(300);
  loud = 0.1;
  await pass(900);
  loud = 0;
};

describe('the microphone in the ask bar', () => {
  it('asks what was said once they stop speaking, and lets go of the microphone', async () => {
    const onAsk = vi.fn().mockResolvedValue(undefined);
    const onHear = vi.fn().mockResolvedValue({ text: 'Why two turns?', sure: true });
    render(bar({ onAsk, onHear }));
    await speak();
    expect(screen.getByRole('status')).toHaveTextContent('Listening.');
    expect(onHear).not.toHaveBeenCalled();
    await pass(2500);
    expect(onHear).toHaveBeenCalledTimes(1);
    expect((onHear.mock.calls[0][0] as ArrayBuffer).byteLength).toBe(44 + 32000);
    expect(onAsk).toHaveBeenCalledWith('Why two turns?');
    expect(stopped).toBe(1);
    expect(box()).toHaveValue('');
    expect(mic()).toBeEnabled();
  });

  it('pressing it again asks at once', async () => {
    const onAsk = vi.fn().mockResolvedValue(undefined);
    render(bar({ onAsk }));
    await speak();
    fireEvent.click(mic('Stop and ask'));
    await pass(50);
    expect(onAsk).toHaveBeenCalledWith('Why two turns?');
  });

  it('words it isn’t sure of are left to be looked at, and so are words after typed ones', async () => {
    const onAsk = vi.fn().mockResolvedValue(undefined);
    const view = render(bar({ onAsk, onHear: vi.fn().mockResolvedValue({ text: 'why too burns', sure: false }) }));
    await speak();
    await pass(2500);
    expect(box()).toHaveValue('why too burns');
    expect(box()).toHaveFocus();
    expect(screen.getByRole('status')).toHaveTextContent('Check the words, then send.');
    fireEvent.change(box(), { target: { value: 'At node 30:' } });
    expect(screen.queryByRole('status')).toBeNull();
    view.rerender(bar({ onAsk }));
    await speak();
    await pass(2500);
    expect(box()).toHaveValue('At node 30: Why two turns?');
    expect(onAsk).not.toHaveBeenCalled();
  });

  it('Escape, another lesson and leaving each stop it, and nothing is asked', async () => {
    const onHear = vi.fn();
    const view = render(bar({ onHear }));
    await speak();
    fireEvent.keyDown(mic('Stop and ask'), { key: 'Escape' });
    expect(stopped).toBe(1);
    await speak();
    view.rerender(bar({ onHear, lessonId: 'ls_2' }));
    expect(stopped).toBe(2);
    expect(mic()).toBeInTheDocument();
    await speak();
    view.unmount();
    expect(stopped).toBe(3);
    await pass(5000);
    expect(onHear).not.toHaveBeenCalled();
  });

  it('the first time, the question waits for the download, which says how far it is', async () => {
    voice = { ...voice, state: 'getting', downloading: true, got_mb: 120 };
    const onHear = vi.fn().mockResolvedValue({ text: 'Why two turns?', sure: true });
    render(bar({ onHear }));
    await speak();
    await pass(2500);
    expect(screen.getByRole('status')).toHaveTextContent('only this once: 120 of 295 MB. Your question waits.');
    expect(onHear).not.toHaveBeenCalled();
    voice = { ...voice, state: 'ready', downloading: false };
    await pass(500);
    expect(onHear).toHaveBeenCalledTimes(1);
  });

  it('a download that fails, a refusal, a silent microphone and an unheard question each say so', async () => {
    voice = { ...voice, state: 'failed', reason: 'Speech recognition couldn’t be downloaded.' };
    const view = render(bar());
    await speak();
    await pass(2500);
    expect(screen.getByRole('alert')).toHaveTextContent('couldn’t be downloaded');
    voice = { ...voice, state: 'ready', reason: null };
    getUserMedia.mockRejectedValueOnce(Object.assign(new Error('raw'), { name: 'NotAllowedError' }));
    fireEvent.click(mic());
    await pass(50);
    expect(screen.getByRole('alert')).toHaveTextContent('isn’t allowed to use the microphone');
    fireEvent.click(mic());
    await pass(8200);
    expect(screen.getByRole('alert')).toHaveTextContent('Nothing was heard.');
    expect(stopped).toBe(2);
    view.rerender(bar({ onHear: vi.fn().mockRejectedValue(new Error('That was longer than 30 seconds. Ask it in fewer words.')) }));
    await speak();
    await pass(2500);
    expect(screen.getByRole('alert')).toHaveTextContent('Ask it in fewer words.');
    expect(mic()).toBeEnabled();
  });

  it('a window with no microphone says why it can’t, and one that can’t turn speech into words has no button', () => {
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: undefined });
    expect(whyNotListen()).toMatch(/can’t use a microphone/);
    const view = render(bar());
    expect(mic()).toBeDisabled();
    view.rerender(bar({ onHear: undefined }));
    expect(screen.queryByRole('button', { name: 'Ask by voice' })).toBeNull();
  });
});
