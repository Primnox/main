import { useEffect, useState } from 'react';
import { Button, Caption1, Field, MessageBar, MessageBarBody, Textarea, makeStyles, tokens } from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import type { Instructions } from '../../lib/crs';

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, maxWidth: '72ch' },
  area: { minHeight: '140px' },
  foot: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM },
  count: { color: tokens.colorNeutralForeground3, marginLeft: 'auto' },
  over: { color: tokens.colorPaletteRedForeground1, marginLeft: 'auto' },
});

/* One box of instructions: load, edit, save, and say what happened.
 *
 * Over the limit is shown as you type and Save is disabled, because the
 * backend refuses rather than cuts — saving and then finding the end missing
 * would be worse. "Saved" stays until the text changes again, so it is never
 * ambiguous whether what is on screen is what Primnox will use. */
export function InstructionsEditor({
  label,
  hint,
  placeholder,
  load,
  save,
}: {
  label: string;
  hint: string;
  placeholder: string;
  load: () => Promise<Instructions>;
  save: (text: string) => Promise<Instructions>;
}) {
  const styles = useStyles();
  const [stored, setStored] = useState<string | null>(null);
  const [text, setText] = useState('');
  const [max, setMax] = useState(4000);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    load()
      .then((d) => {
        if (!live) return;
        setStored(d?.text ?? '');
        setText(d?.text ?? '');
        setMax(d?.max_chars ?? 4000);
      })
      .catch((e: unknown) => {
        if (!live) return;
        setStored('');
        setError(e instanceof Error ? e.message : 'Could not load the instructions.');
      });
    return () => {
      live = false;
    };
  }, [load]);

  if (stored === null) return <GooSpinner size="small" />;

  const length = text.trim().length;
  const tooLong = length > max;
  const dirty = text.trim() !== stored;

  const onSave = async () => {
    setSaving(true);
    setError(null);
    try {
      const d = await save(text);
      setStored(d?.text ?? '');
      setText(d?.text ?? '');
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Could not save the instructions.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className={styles.root}>
      <Field label={label} hint={hint} validationState={tooLong ? 'error' : 'none'}
        validationMessage={tooLong ? `That is ${length} characters; the limit is ${max}.` : undefined}>
        <Textarea
          className={styles.area}
          resize="vertical"
          value={text}
          placeholder={placeholder}
          onChange={(_, d) => setText(d.value)}
        />
      </Field>
      {error && (
        <MessageBar intent="error">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      <div className={styles.foot}>
        <Button appearance="primary" disabled={!dirty || tooLong || saving} onClick={onSave}>
          {saving ? 'Saving…' : 'Save'}
        </Button>
        {dirty && stored !== '' && (
          <Button appearance="subtle" disabled={saving} onClick={() => setText(stored)}>
            Undo changes
          </Button>
        )}
        {!dirty && stored !== '' && <Caption1>Saved. Applies from your next message.</Caption1>}
        <Caption1 className={tooLong ? styles.over : styles.count}>
          {length} / {max}
        </Caption1>
      </div>
    </div>
  );
}
