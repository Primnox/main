import { useCallback, useEffect, useState } from 'react';
import {
  Badge, Button, Caption1, Field, Input, Link, MessageBar, MessageBarBody, Select, Spinner, Switch, Text, Title2,
} from '@fluentui/react-components';
import { api } from '../../lib/crs';
import { prefersNaturalVoice, speak, voiceStatus, type VoiceStatus } from '../../lib/voice';
import { Section, StatusDot, useSettingsStyles } from './shared';

const NATURAL_KEY = 'primnox.voice.natural';
const SRAVAANI_URL = 'https://huggingface.co/ARTPARK-IISc/SraVaani-1.0';

/* Speech recognition by a cloud service, shown only when Whisper is not on
 * this computer: where recordings go (only a service named here, never the
 * chat provider by default), which model, how it is asked, and its key. */
function CloudSpeech({ status, onSaved }: { status: VoiceStatus; onSaved: () => void }) {
  const s = useSettingsStyles();
  const cloud = status.engines.cloud;
  const [url, setUrl] = useState('');
  const [model, setModel] = useState('');
  const [protocol, setProtocol] = useState('transcriptions');
  const [key, setKey] = useState('');
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    api.describeSettings()
      .then((d) => {
        const stored = (d?.stored ?? {}) as Record<string, string>;
        setUrl(stored['voice.cloud_url'] ?? '');
        setModel(stored['voice.cloud_model'] ?? '');
        setProtocol(stored['voice.cloud_protocol'] || 'transcriptions');
      })
      .catch(() => undefined);
  }, []);

  const save = async () => {
    setSaving(true);
    try {
      const res = await api.writeVoiceCloud(
        { 'voice.cloud_url': url.trim(), 'voice.cloud_model': model.trim(), 'voice.cloud_protocol': protocol },
        key.trim() || undefined,
      );
      const rejected = Object.values(res?.rejected ?? {});
      setNote(rejected.length ? { ok: false, text: rejected.join(' ') } : { ok: true, text: 'Saved. The next recording uses it.' });
      setKey('');
      onSaved();
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <Section
      title="Speech recognition in the cloud"
      lead="Whisper isn't installed on this computer. A speech service you name here can transcribe instead: what you say is sent to it when you stop recording, and nowhere until you set one."
    >
      <div className={s.row}>
        <div className={s.rowText}>
          <Text weight="semibold">{cloud?.available ? `Recordings go to ${cloud.host ?? 'your speech service'}` : 'Not set up'}</Text>
          <Caption1 className={s.sub}>
            {cloud?.available
              ? 'A service that does not offer speech recognition says so on the first recording.'
              : 'Name one below: any OpenAI-compatible speech service (OpenAI, Groq and others) and its key.'}
          </Caption1>
        </div>
        <span className={s.status}>
          <StatusDot tone={cloud?.available ? 'ok' : 'warn'} />
          {cloud?.available ? 'Cloud' : 'Needs a service'}
        </span>
      </div>
      <Field label="Address" hint="e.g. https://api.groq.com/openai/v1. Empty: recordings go nowhere.">
        <Input value={url} onChange={(_, d) => setUrl(d.value)} placeholder="https://…" />
      </Field>
      <Field label="Model" hint="whisper-1 for OpenAI, whisper-large-v3 for Groq, a Gemini model for audio chat.">
        <Input value={model} onChange={(_, d) => setModel(d.value)} placeholder="whisper-1" />
      </Field>
      <Field label="How it is asked">
        <Select value={protocol} onChange={(_, d) => setProtocol(d.value)}>
          <option value="transcriptions">Speech-to-text (audio/transcriptions)</option>
          <option value="chat-audio">A chat model that hears audio</option>
        </Select>
      </Field>
      <Field label="Key" hint="Empty: your chat provider's key is used. Kept on this computer.">
        <Input type="password" value={key} onChange={(_, d) => setKey(d.value)} placeholder="Unchanged" />
      </Field>
      <div>
        <Button appearance="primary" disabled={saving} onClick={save}>{saving ? 'Saving…' : 'Save'}</Button>
      </div>
      {note && (
        <MessageBar intent={note.ok ? 'success' : 'error'}>
          <MessageBarBody>{note.text}</MessageBarBody>
        </MessageBar>
      )}
    </Section>
  );
}

/* Voice: which engines are on this computer, what each language gets, and
 * which voice reads replies. Everything here is read from /voice/status, so it
 * says what the backend can actually do, not what it was meant to. */
export function VoiceTab() {
  const s = useSettingsStyles();
  const [status, setStatus] = useState<VoiceStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [natural, setNatural] = useState<boolean>(false);
  const [testing, setTesting] = useState(false);

  const load = useCallback(async () => {
    try {
      const st = await voiceStatus();
      setStatus(st);
      setNatural(prefersNaturalVoice(st));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  if (error) {
    return (
      <MessageBar intent="error">
        <MessageBarBody>Couldn't read the voice setup: {error}</MessageBarBody>
      </MessageBar>
    );
  }
  if (!status) return <Spinner size="small" label="Reading the voice setup…" />;

  const e = status.engines;
  const inCloud = !!e.cloud?.in_use;
  const sravaani = e.sravaani?.available;
  const full = status.languages.filter((l) => l.code !== 'en' && l.recognised && (sravaani || ['hi', 'ta'].includes(l.code)));
  const rough = status.languages.filter((l) => l.code !== 'en' && l.recognised && !full.includes(l));
  const none = status.languages.filter((l) => !l.recognised);

  const engineRow = (name: string, ok: boolean, what: string, missing: React.ReactNode) => (
    <div className={s.row} key={name}>
      <div className={s.rowText}>
        <Text weight="semibold">{name}</Text>
        <Caption1 className={s.sub}>{ok ? what : missing}</Caption1>
      </div>
      <span className={s.status}>
        <StatusDot tone={ok ? 'ok' : 'warn'} />
        {ok ? 'On this computer' : 'Not installed'}
      </span>
    </div>
  );

  return (
    <>
      <Title2>Voice</Title2>
      <Caption1 className={s.lead}>
        Speak in any of India's 22 scheduled languages or English with the microphone button in a chat.
        Primnox always replies in English.{inCloud ? '' : ' Everything runs on this computer.'}
      </Caption1>
      <br />

      {inCloud && <CloudSpeech status={status} onSaved={load} />}

      {!inCloud && (
      <>
      <Section title="Speech recognition">
        {engineRow('Whisper', !!e.whisper?.available, `Names the language you spoke; transcribes when nothing better is here (${e.whisper?.model ?? 'small'}).`,
          'Run scripts/setup_voice.py to install it.')}
        {engineRow('Moonshine', !!e.moonshine?.available, 'Transcribes English, fast.', 'Needs transformers 5 or newer in the backend.')}
        {engineRow('SraVaani', !!sravaani, 'Transcribes Indian languages properly: 20 scheduled languages and 45 more.', (
          <>
            Indian languages other than Hindi and Tamil are mostly wrong without it. Its download needs a free Hugging Face
            account: accept its terms at <Link href={SRAVAANI_URL} target="_blank">{SRAVAANI_URL}</Link>, then run{' '}
            <span className={s.mono}>huggingface-cli download ARTPARK-IISc/SraVaani-1.0</span>. Primnox uses it from the next recording.
          </>
        ))}
      </Section>

      <Section title="Languages" lead="Measured on public recordings; details in docs/VOICE.md.">
        <div className={s.rowText}>
          <Text>
            <Badge appearance="tint" color="success">Good</Badge> English
            {full.length > 0 && `, ${full.map((l) => l.name).join(', ')}`}
            {!sravaani && full.length > 0 && ' (Hindi and Tamil: readable, check before sending)'}
          </Text>
          {rough.length > 0 && (
            <Text>
              <Badge appearance="tint" color="warning">Needs SraVaani</Badge> {rough.map((l) => l.name).join(', ')}: transcribed, but mostly wrong today
            </Text>
          )}
          {none.length > 0 && (
            <Text>
              <Badge appearance="tint" color="danger">Not yet</Badge> {none.map((l) => l.name).join(', ')}
              {sravaani ? '' : ': SraVaani adds all of these except Kashmiri'}
            </Text>
          )}
        </div>
      </Section>
      </>
      )}

      <Section title="Spoken replies">
        <div className={s.row}>
          <div className={s.rowText}>
            <Text weight="semibold">Natural voice (Qwen3-TTS)</Text>
            <Caption1 className={s.sub}>
              {!status.tts.available
                ? 'Not set up: run scripts/setup_voice.py. The system voice is used meanwhile.'
                : status.tts.gpu === false
                  ? 'Runs on the processor here: about 3.6 times slower than speaking, so replies start late. Off by default.'
                  : status.tts.gpu
                    ? 'Runs on the graphics card.'
                    : 'Starts with the first reply read aloud.'}
            </Caption1>
          </div>
          <Switch
            checked={natural}
            disabled={!status.tts.available}
            aria-label="Use the natural voice"
            onChange={(_, d) => {
              try {
                localStorage.setItem(NATURAL_KEY, d.checked ? '1' : '0');
              } catch {
                /* not remembered */
              }
              setNatural(d.checked);
            }}
          />
        </div>
        <div>
          <Button
            disabled={testing}
            onClick={async () => {
              setTesting(true);
              try {
                await speak('This is how Primnox sounds when it reads a reply aloud.', status);
              } finally {
                setTesting(false);
              }
            }}
          >
            {testing ? 'Speaking…' : 'Try it'}
          </Button>
        </div>
      </Section>
    </>
  );
}
