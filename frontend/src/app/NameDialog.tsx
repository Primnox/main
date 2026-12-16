import { useState } from 'react';
import {
  Button,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { errorText } from '../lib/crs';

/* One dialog for every "give it a name" action — new folder, rename folder,
 * rename conversation — so they validate and report failure the same way.
 *
 * `onSubmit` throwing keeps the dialog open with the server's reason under
 * the field (a folder name the backend rejects says why), instead of closing
 * on a change that never happened.
 */
export function NameDialog({
  open,
  title,
  label,
  initial = '',
  submitLabel = 'Save',
  onSubmit,
  onClose,
}: {
  open: boolean;
  title: string;
  label: string;
  initial?: string;
  submitLabel?: string;
  onSubmit: (name: string) => Promise<unknown>;
  onClose: () => void;
}) {
  const [value, setValue] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Reset while rendering the opening frame, not in an effect after it: the
  // input mounts and autofocuses holding the name, so its select-on-focus
  // selects the name. An effect filled it in after focus, leaving the caret
  // at the end and typing appending to the old title.
  const [shownOpen, setShownOpen] = useState(false);
  if (open !== shownOpen) {
    setShownOpen(open);
    if (open) {
      setValue(initial);
      setError(null);
    }
  }

  const submit = async () => {
    const name = value.trim();
    if (!name) {
      setError('A name is required.');
      return;
    }
    // Nothing changed: nothing to write. A chat's automatic title is its first
    // message cut short with "…", and opening Rename only to read it and
    // pressing Enter used to save that cut-short text as a chosen name.
    if (name === initial.trim()) {
      onClose();
      return;
    }
    setBusy(true);
    try {
      await onSubmit(name);
      onClose();
    } catch (e) {
      setError(errorText(e, 'That did not work.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <DialogBody>
            <DialogTitle>{title}</DialogTitle>
            <DialogContent>
              <Field label={label} validationMessage={error ?? undefined} validationState={error ? 'error' : 'none'}>
                {/* Selected on open, so typing replaces the old name
                    rather than appending to a title that may be cut short. */}
                <Input value={value} onChange={(_, d) => setValue(d.value)} onFocus={(e) => e.currentTarget.select()} autoFocus />
              </Field>
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button appearance="primary" type="submit" disabled={busy}>
                {submitLabel}
              </Button>
            </DialogActions>
          </DialogBody>
        </form>
      </DialogSurface>
    </Dialog>
  );
}
