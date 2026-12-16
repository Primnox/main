import { useState } from 'react';
import {
  Button, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Field, Input, Textarea,
  makeStyles, tokens,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { errorText } from '../lib/crs';
import { BUILT_IN_NAMES } from './CommandPalette';
import { COMMANDS_KEY, NAME_MAX, TEXT_MAX, commandProblem, tidyName, withCommand, type MyCommand } from './myCommands';

const useStyles = makeStyles({
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, paddingTop: tokens.spacingVerticalS },
});

/** Make or change one of your own "/" commands. `editing` is the one being changed. */
export function CommandDialog({
  open,
  editing,
  startText = '',
  list,
  save,
  onClose,
}: {
  open: boolean;
  editing?: MyCommand | null;
  /** Words to begin with: a message being turned into a command. */
  startText?: string;
  list: MyCommand[];
  save: (change: (now: MyCommand[]) => MyCommand[]) => Promise<void>;
  onClose: () => void;
}) {
  const s = useStyles();
  const [name, setName] = useState('');
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Filled while rendering the opening frame, as NameDialog does.
  const [shown, setShown] = useState(false);
  if (open !== shown) {
    setShown(open);
    if (open) {
      setName(editing?.name ?? '');
      setText(editing?.text ?? startText.slice(0, TEXT_MAX));
      setError(null);
    }
  }
  const submit = async () => {
    const next = { name, text };
    const why = commandProblem(list, next, BUILT_IN_NAMES, editing?.name);
    if (why) return setError(why);
    setBusy(true);
    try {
      // Changed or deleted elsewhere meanwhile: it is kept as it was written here.
      await save((now) => withCommand(now.filter((c) => editing?.name === c.name || c.name !== tidyName(name)), next, now.some((c) => c.name === editing?.name) ? editing?.name : undefined));
      onClose();
    } catch (e) {
      setError(errorText(e, 'Your command wasn’t saved. Try again.'));
    } finally {
      setBusy(false);
    }
  };
  const typed = tidyName(name);
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface data-setting={COMMANDS_KEY}>
        <form onSubmit={(e) => { e.preventDefault(); e.stopPropagation(); void submit(); }}>
          <DialogBody>
            <DialogTitle>{editing ? 'Change command' : 'New command'}</DialogTitle>
            <DialogContent className={s.form}>
              <Field label="Name" hint={typed ? `Type /${typed} in the message box to use it.` : 'What you’ll type after /'}>
                <Input value={name} maxLength={NAME_MAX} autoFocus contentBefore="/" placeholder="standup" onChange={(_, d) => setName(d.value)} />
              </Field>
              <Field
                label="What it writes"
                hint="It fills the message box, so you can add to it before sending."
                validationMessage={error ?? undefined}
                validationState={error ? 'error' : 'none'}
              >
                <Textarea
                  value={text}
                  maxLength={TEXT_MAX}
                  rows={4}
                  resize="vertical"
                  placeholder="Turn these notes into a standup update with yesterday, today and blockers: "
                  onChange={(_, d) => setText(d.value)}
                />
              </Field>
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" type="button" onClick={onClose}>Cancel</Button>
              <Button appearance="primary" type="submit" disabled={busy}>Save</Button>
            </DialogActions>
          </DialogBody>
        </form>
      </DialogSurface>
    </Dialog>
  );
}
