import { useCallback, useEffect, useState } from 'react';
import { Button, Caption1, Field, Textarea, makeStyles, tokens } from '@fluentui/react-components';
import { api, errorText } from '../../lib/crs';
import { IS_WEB } from '../../lib/platform';
import { CouldntLoad } from '../CouldntLoad';
import { Section } from './shared';

/* Instructions for every chat: how the person wants Primnox to answer, said
 * once (Claude's "Instructions for Claude"). A project's own instructions
 * come after these and can narrow them. Applied in incognito chats too: they
 * are a preference, not something remembered. */
const MAX = 4000;
const KEY = 'chat.instructions';

const useStyles = makeStyles({
  box: { width: '100%' },
  bar: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, marginTop: tokens.spacingVerticalS },
  muted: { color: tokens.colorNeutralForeground3 },
});

export function InstructionsSection() {
  const s = useStyles();
  const [saved, setSaved] = useState<string | null>(null);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  /* What couldn't be read stays closed: the box used to open empty, as if there were no instructions,
     and saving a line in it replaced the ones that were there. */
  const [unread, setUnread] = useState<string | null>(null);
  const load = useCallback(() => {
    let live = true;
    api.settings()
      .then((r) => { const v = String(r.stored?.[KEY] ?? ''); if (live) { setSaved(v); setDraft(v); setUnread(null); } })
      .catch((e) => live && setUnread(errorText(e)));
    return () => { live = false; };
  }, []);
  useEffect(load, [load]);

  const save = async () => {
    setBusy(true);
    setNote(null);
    try {
      const r = await api.writeSettings({ [KEY]: draft.trim() });
      if (r.rejected?.[KEY]) setNote(r.rejected[KEY]);
      else { setSaved(draft.trim()); setNote('Saved. Used from your next message.'); }
    } catch (e) {
      setNote(errorText(e, 'Could not save your instructions.'));
    } finally {
      setBusy(false);
    }
  };

  const changed = saved !== null && draft.trim() !== saved;
  return (
    <Section
      boxed
      title="Instructions for every chat"
      lead={`How you'd like Primnox to answer, for example the tone, the length, or what to assume about you.${IS_WEB ? '' : " A project's own instructions apply on top of these."}`}
    >
      {unread && <CouldntLoad what="your instructions" error={unread} retry={load} />}
      <Field className={s.box} label="Your instructions" hint={`${draft.length.toLocaleString()} of ${MAX.toLocaleString()} characters`}>
        <Textarea
          value={draft}
          disabled={saved === null}
          resize="vertical"
          rows={4}
          maxLength={MAX}
          placeholder="Answer briefly. Use British spelling. I'm a beginner at programming."
          onChange={(_, d) => setDraft(d.value)}
        />
      </Field>
      <div className={s.bar}>
        <Button appearance="primary" disabled={!changed || busy} onClick={() => void save()}>
          Save
        </Button>
        {changed && (
          <Button appearance="subtle" disabled={busy} onClick={() => setDraft(saved ?? '')}>
            Undo changes
          </Button>
        )}
        {note && <Caption1 role="status" className={s.muted}>{note}</Caption1>}
      </div>
    </Section>
  );
}
