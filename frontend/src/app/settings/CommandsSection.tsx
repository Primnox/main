import { useState } from 'react';
import { Button, Caption1, Text, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { PnxAdd, PnxDelete, PnxEdit } from '@primnox/ui';
import { errorText } from '../../lib/crs';
import { CommandDialog } from '../CommandDialog';
import { useMyCommands, type MyCommand } from '../myCommands';
import { offerUndo } from '../undo';
import { Section } from './shared';

const useStyles = makeStyles({
  list: { margin: 0, padding: 0, listStyleType: 'none', display: 'flex', flexDirection: 'column' },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalS} 0`,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  words: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  text: { color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
});

/** Settings › General: your own "/" commands. */
export function CommandsSection() {
  const s = useStyles();
  const { list, loaded, save } = useMyCommands();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<MyCommand | null>(null);
  const [error, setError] = useState<string | null>(null);
  const remove = async (c: MyCommand) => {
    setError(null);
    try {
      await save((now) => now.filter((x) => x.name !== c.name));
      offerUndo(`/${c.name} deleted.`, () => save((now) => (now.some((x) => x.name === c.name) ? now : [...now, c])));
    } catch (e) {
      setError(errorText(e, 'That command wasn’t deleted. Try again.'));
    }
  };
  return (
    <Section
      title="Your commands"
      lead="Words you write often, one / away. Type / in the message box and pick one."
      control={
        <Button icon={<PnxAdd />} disabled={!loaded} onClick={() => { setEditing(null); setOpen(true); }}>
          New command
        </Button>
      }
    >
      {list.length > 0 && (
        <ul className={s.list}>
          {list.map((c) => (
            <li key={c.name} className={s.row}>
              <div className={s.words}>
                <Text weight="semibold">/{c.name}</Text>
                <Caption1 className={s.text}>{c.text}</Caption1>
              </div>
              <Tooltip content={`Change /${c.name}`} relationship="label">
                <Button appearance="subtle" icon={<PnxEdit />} onClick={() => { setEditing(c); setOpen(true); }} />
              </Tooltip>
              <Tooltip content={`Delete /${c.name}`} relationship="label">
                <Button appearance="subtle" icon={<PnxDelete />} onClick={() => void remove(c)} />
              </Tooltip>
            </li>
          ))}
        </ul>
      )}
      {error && <Caption1 role="alert">{error}</Caption1>}
      <CommandDialog open={open} editing={editing} list={list} save={save} onClose={() => setOpen(false)} />
    </Section>
  );
}
