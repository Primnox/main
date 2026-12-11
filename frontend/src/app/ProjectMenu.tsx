import { useState } from 'react';
import {
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Textarea,
} from '@fluentui/react-components';
import { DeleteRegular, MoreHorizontalRegular, RenameRegular, TextBulletListSquareEditRegular } from '@fluentui/react-icons';
import { errorText } from '../lib/crs';
import { NameDialog } from './NameDialog';

/* A project's "…" menu: what its chats should follow, its name, and removing
 * it. Removing a project keeps its chats. */
export function ProjectMenu({
  project,
  onRename,
  onInstructions,
  onDelete,
}: {
  project: { id: string; name: string; instructions?: string };
  onRename: (name: string) => Promise<unknown>;
  onInstructions: (text: string) => Promise<unknown>;
  onDelete: () => Promise<unknown>;
}) {
  const [open, setOpen] = useState<'instructions' | 'rename' | 'delete' | null>(null);
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const close = () => {
    setOpen(null);
    setError(null);
  };
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await action();
      close();
    } catch (e) {
      setError(errorText(e, 'That did not work.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Menu>
        <MenuTrigger disableButtonEnhancement>
          <Button size="small" appearance="subtle" icon={<MoreHorizontalRegular />} aria-label={`Options for project ${project.name}`} />
        </MenuTrigger>
        <MenuPopover>
          <MenuList>
            <MenuItem
              icon={<TextBulletListSquareEditRegular />}
              onClick={() => {
                setText(project.instructions ?? '');
                setOpen('instructions');
              }}
            >
              Instructions
            </MenuItem>
            <MenuItem icon={<RenameRegular />} onClick={() => setOpen('rename')}>
              Rename project
            </MenuItem>
            <MenuItem icon={<DeleteRegular />} onClick={() => setOpen('delete')}>
              Delete project
            </MenuItem>
          </MenuList>
        </MenuPopover>
      </Menu>

      <Dialog open={open === 'instructions'} onOpenChange={(_, d) => !d.open && close()}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Instructions for {project.name}</DialogTitle>
            <DialogContent>
              <Field
                label="Every chat in this project follows these"
                validationMessage={error ?? undefined}
                validationState={error ? 'error' : 'none'}
              >
                <Textarea
                  rows={8}
                  resize="vertical"
                  autoFocus
                  maxLength={8000}
                  placeholder="For example: I'm preparing for a DBMS exam. Explain with short examples."
                  value={text}
                  onChange={(_, d) => setText(d.value)}
                />
              </Field>
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={close}>
                Cancel
              </Button>
              <Button appearance="primary" disabled={busy} onClick={() => run(() => onInstructions(text))}>
                Save
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>

      <NameDialog open={open === 'rename'} title="Rename project" label="Name" initial={project.name} onSubmit={onRename} onClose={close} />

      <Dialog open={open === 'delete'} onOpenChange={(_, d) => !d.open && close()}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Delete the project "{project.name}"?</DialogTitle>
            <DialogContent>
              {error ?? 'Its chats are kept and move back to the main list. Its instructions are removed.'}
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={close}>
                Cancel
              </Button>
              <Button appearance="primary" disabled={busy} onClick={() => run(onDelete)}>
                Delete project
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </>
  );
}
