/* Settings › Voice says what this computer can actually do, from /voice/status. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { VoiceTab } from '../src/app/settings/VoiceTab';

const languages = [
  { code: 'en', name: 'English', native: 'English', recognised: true, detected: true },
  { code: 'hi', name: 'Hindi', native: 'हिन्दी', recognised: true, detected: true },
  { code: 'kn', name: 'Kannada', native: 'ಕನ್ನಡ', recognised: true, detected: true },
  { code: 'or', name: 'Odia', native: 'ଓଡ଼ିଆ', recognised: false, detected: false },
];
function backend(over: { sravaani?: boolean; tts?: Record<string, unknown> } = {}) {
  const body = {
    engines: { whisper: { available: true, model: 'small' }, moonshine: { available: true, model: 'm' },
               sravaani: { available: !!over.sravaani, model: 'ARTPARK-IISc/SraVaani-1.0' } },
    languages: over.sravaani ? languages.map((l) => ({ ...l, recognised: true })) : languages,
    reply_language: 'en',
    tts: { available: false, gpu: null, model: 'q', speakers: [], ...(over.tts ?? {}) },
  };
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })));
}
const wrap = () => render(<PrimnoxFluentProvider><VoiceTab /></PrimnoxFluentProvider>);

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('Settings › Voice', () => {
  it('without SraVaani: says how to get it, and which languages are rough or missing', async () => {
    backend();
    wrap();
    expect(await screen.findByText(/huggingface-cli download ARTPARK-IISc\/SraVaani-1.0/)).toBeInTheDocument();
    expect(screen.getByText(/Kannada: transcribed, but mostly wrong today/)).toBeInTheDocument();
    expect(screen.getByText(/Odia: SraVaani adds all of these except Kashmiri/)).toBeInTheDocument();
    expect(screen.getByRole('switch', { name: 'Use the natural voice' })).toBeDisabled();
  });

  it('with SraVaani and a speech model on the processor: all good, natural voice off by default', async () => {
    backend({ sravaani: true, tts: { available: true, gpu: false } });
    wrap();
    expect(await screen.findByText(/English, Hindi, Kannada, Odia/)).toBeInTheDocument();
    expect(screen.getByText(/about 3.6 times slower than speaking/)).toBeInTheDocument();
    const sw = screen.getByRole('switch', { name: 'Use the natural voice' });
    expect(sw).not.toBeDisabled();
    expect(sw).not.toBeChecked();
  });
});
