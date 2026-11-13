import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Caption1, MessageBar, MessageBarBody, Select, Spinner, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { Dismiss20Regular, Mic20Filled, Mic20Regular, Speaker220Regular, SpeakerOff20Regular } from '@fluentui/react-icons';
import { lowAccuracy, record, speak, stopSpeaking, transcribe, voiceStatus, type Heard, type Recording, type VoiceStatus } from '../lib/voice';

const useStyles = makeStyles({
  recording: {
    backgroundColor: tokens.colorPaletteRedBackground3,
    color: tokens.colorNeutralForegroundOnBrand,
    ':hover': { backgroundColor: tokens.colorPaletteRedBackground3 },
  },
  large: { minWidth: '40px', height: '40px' },
  bar: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    color: tokens.colorNeutralForeground2,
  },
  spacer: { flex: 1 },
});

export type VoiceMeta = { language: string; uncertain: boolean };

/* Speech into the composer. The transcript is put in the message box, not sent:
 * speech recognition makes mistakes, and on some languages a lot of them, so
 * the person reads it, fixes it, or re-runs the same recording in the language
 * they actually spoke, before anything reaches the model. */
export function useVoiceInput(onText: (text: string, previous: string | null) => void) {
  const [phase, setPhase] = useState<'idle' | 'recording' | 'hearing'>('idle');
  const [heard, setHeard] = useState<Heard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<VoiceStatus | null>(null);
  const recording = useRef<Recording | null>(null);
  const lastAudio = useRef<Blob | null>(null);

  useEffect(() => {
    voiceStatus().then(setStatus).catch(() => setStatus(null));
  }, []);

  const hear = useCallback(async (audio: Blob, language?: string) => {
    setPhase('hearing');
    setError(null);
    try {
      const result = await transcribe(audio, language);
      setHeard((prev) => {
        onText(result.text, prev?.text ?? null);
        return result;
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setPhase('idle');
    }
  }, [onText]);

  const toggle = useCallback(async () => {
    if (phase === 'recording') {
      const r = recording.current;
      recording.current = null;
      if (!r) return;
      const audio = await r.stop();
      lastAudio.current = audio;
      await hear(audio);
      return;
    }
    if (phase !== 'idle') return;
    setError(null);
    try {
      recording.current = await record();
      setPhase('recording');
    } catch (e) {
      setError(e instanceof Error && e.name === 'NotAllowedError'
        ? 'Microphone access was refused. Allow it for Primnox to speak to it.'
        : `The microphone couldn't be opened: ${e instanceof Error ? e.message : String(e)}`);
    }
  }, [phase, hear]);

  useEffect(() => () => recording.current?.cancel(), []);

  const repick = (language: string) => lastAudio.current && hear(lastAudio.current, language);
  const clear = () => {
    setHeard(null);
    setError(null);
    lastAudio.current = null;
  };
  const meta: VoiceMeta | undefined = heard ? { language: heard.language, uncertain: heard.uncertain } : undefined;
  return { phase, heard, error, status, toggle, repick, clear, meta };
}

export function MicButton({ phase, onClick, large, disabled }: {
  phase: 'idle' | 'recording' | 'hearing';
  onClick: () => void;
  large?: boolean;
  disabled?: boolean;
}) {
  const styles = useStyles();
  const label = phase === 'recording' ? 'Stop and transcribe' : phase === 'hearing' ? 'Listening…' : 'Speak (any Indian language or English)';
  return (
    <Tooltip content={label} relationship="label">
      <Button
        appearance="outline"
        shape="circular"
        aria-label={label}
        aria-pressed={phase === 'recording'}
        disabled={disabled || phase === 'hearing'}
        className={mergeClasses(phase === 'recording' && styles.recording, large && styles.large)}
        icon={phase === 'hearing' ? <Spinner size="extra-tiny" /> : phase === 'recording' ? <Mic20Filled /> : <Mic20Regular />}
        onClick={onClick}
      />
    </Tooltip>
  );
}

/** What was heard, in which language, and a way to say it was another one. */
export function HeardBar({ voice }: { voice: ReturnType<typeof useVoiceInput> }) {
  const styles = useStyles();
  const { heard, error, status, phase } = voice;
  if (error) {
    return (
      <MessageBar intent="error" layout="multiline">
        <MessageBarBody>{error}</MessageBarBody>
      </MessageBar>
    );
  }
  if (!heard) return null;
  const pct = Math.round(heard.confidence * 100);
  const languages = status?.languages ?? [];
  return (
    <div className={styles.bar} role="status" aria-live="polite" aria-label="What was heard">
      <Caption1>
        Heard in <strong>{heard.language_name}</strong>
        {heard.picked ? ' (chosen)' : ` · ${pct}% sure`}
        {heard.uncertain && heard.alternatives.length > 0 && ` · or ${heard.alternatives.map((a) => a.name).join(', ')}?`}
      </Caption1>
      <Select
        size="small"
        aria-label="The language that was spoken"
        value={heard.language}
        disabled={phase === 'hearing'}
        onChange={(_, d) => voice.repick(d.value)}
      >
        {languages.map((l) => (
          <option key={l.code} value={l.code} disabled={!l.recognised}>
            {l.name} · {l.native}{l.recognised ? '' : ' (needs SraVaani)'}
          </option>
        ))}
      </Select>
      <div className={styles.spacer} />
      <Tooltip content="Forget this recording" relationship="label">
        <Button size="small" appearance="subtle" icon={<Dismiss20Regular />} onClick={voice.clear} />
      </Tooltip>
      {lowAccuracy(heard) && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>
            {heard.language_name} was transcribed by Whisper, which gets much of it wrong. Check the text before sending.
            The SraVaani model hears Indian languages properly once it is on this computer.
          </MessageBarBody>
        </MessageBar>
      )}
    </div>
  );
}

const READ_KEY = 'primnox.voice.read-aloud';

/** Reads each finished reply aloud while on; remembered per window. */
export function useReadAloud(turns: { id: string; status: string; assistantText: string }[], status: VoiceStatus | null) {
  const [on, setOn] = useState(() => {
    try {
      return localStorage.getItem(READ_KEY) === '1';
    } catch {
      return false;
    }
  });
  const spoken = useRef(new Set<string>());
  const primed = useRef(false);

  useEffect(() => {
    // The replies already on screen when it is switched on are not read.
    if (!primed.current || !on) {
      turns.forEach((t) => t.status === 'completed' && spoken.current.add(t.id));
      primed.current = true;
      return;
    }
    for (const t of turns) {
      if (t.status === 'completed' && t.assistantText && !spoken.current.has(t.id)) {
        spoken.current.add(t.id);
        void speak(t.assistantText, status);
      }
    }
  }, [turns, on, status]);

  const toggle = () =>
    setOn((v) => {
      try {
        localStorage.setItem(READ_KEY, v ? '0' : '1');
      } catch {
        /* not remembered */
      }
      if (v) stopSpeaking();
      return !v;
    });
  return { on, toggle };
}

export function ReadAloudButton({ on, onToggle, large }: { on: boolean; onToggle: () => void; large?: boolean }) {
  const styles = useStyles();
  const label = on ? 'Stop reading replies aloud' : 'Read replies aloud';
  return (
    <Tooltip content={label} relationship="label">
      <Button
        appearance={on ? 'primary' : 'outline'}
        shape="circular"
        aria-label={label}
        aria-pressed={on}
        className={mergeClasses(large && styles.large)}
        icon={on ? <Speaker220Regular /> : <SpeakerOff20Regular />}
        onClick={onToggle}
      />
    </Tooltip>
  );
}
