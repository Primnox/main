import { useEffect, useRef, useState } from 'react';
import { Button, Caption1, Input } from '@fluentui/react-components';
import { errorText } from '../../lib/crs';
import { isComposing } from '../../lib/keys';
import { IS_REMOTE } from '../../lib/platform';
import { keepCalled, NAME_MAX, showCalled, useCalled } from '../called';
import { showSetup } from '../setup/state';
import { Section, useSettingsStyles } from './shared';

/* What the first screens asked (setup/Setup.tsx) and has no place of its own in Settings, and the way back to them. */
export function FirstStepsSection() {
  const s = useSettingsStyles();
  const called = useCalled();
  const [text, setText] = useState(called);
  const [note, setNote] = useState<string | null>(null);
  const typing = useRef(false);
  // Read a moment after the page is there, or changed on the first screens meanwhile.
  useEffect(() => { if (!typing.current) setText(called); }, [called]);

  const keep = async () => {
    typing.current = false;
    if (text.trim() === called) return;
    const before = called;
    try {
      await keepCalled(text);
      setNote(text.trim() ? 'Saved.' : 'Saved. Home uses the name of your account.');
    } catch (e) {
      showCalled(before);
      setText(before);
      setNote(`Your name wasn\u2019t saved. ${errorText(e, 'Try again.')}`);
    }
  };
  return (
    <>
      <Section
        title="Your name"
        lead="What Primnox calls you, on Home and in a chat."
        control={<Input
          aria-label="Your name" value={text} maxLength={NAME_MAX} autoComplete="given-name" placeholder="As on your account"
          onChange={(_, d) => { typing.current = true; setText(d.value); setNote(null); }}
          onBlur={() => void keep()}
          onKeyDown={(e) => e.key === 'Enter' && !isComposing(e) && void keep()}
        />}
      >
        {note && <Caption1 role="status" className={s.sub}>{note}</Caption1>}
      </Section>
      {/* From a browser, a PC's first screens are the PC's. */}
      {!IS_REMOTE && (
        <Section
          title="First steps"
          lead="The screens you began with: what you use Primnox for, how it looks and what it does by itself."
          control={<Button onClick={() => showSetup(true)}>Go through them again</Button>}
        />
      )}
    </>
  );
}
