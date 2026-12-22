/* Under a request whose project check still fails after two tries to fix it: go on with another model.
   The person picks which. Primnox can't tell which of theirs is the stronger, and it may cost more or
   belong to another company, so nothing is asked of it unless they press. */
import { useEffect, useState } from 'react';
import { Button, Menu, MenuItem, MenuList, MenuPopover, MenuTrigger } from '@fluentui/react-components';
import { PnxChevronDown16 } from '@primnox/ui';
import { api, type ModelProfileRow } from '../../lib/crs';

export const FIX_CHECK_PROMPT =
  'The project\u2019s check still fails after the last changes. Run it, find out why, and fix it. Another model made those changes: don\u2019t take its explanation for granted.';

export function StrongerModel({ onChoose }: { onChoose: (profile: string) => void }) {
  const [others, setOthers] = useState<{ name: string; model: string }[]>([]);
  useEffect(() => {
    let live = true;
    api.models().then(
      (d) => live && setOthers((d.profiles ?? []).filter((p: ModelProfileRow) => !p.active && p.model).map((p: ModelProfileRow) => ({ name: p.name, model: p.model }))),
      () => undefined, // no offer, then
    );
    return () => {
      live = false;
    };
  }, []);
  if (!others.length) return null;
  if (others.length === 1)
    return (
      <Button size="small" onClick={() => onChoose(others[0]!.name)}>
        Try with {others[0]!.name}
      </Button>
    );
  return (
    <Menu>
      <MenuTrigger disableButtonEnhancement>
        <Button size="small" icon={<PnxChevronDown16 />} iconPosition="after">
          Try another model
        </Button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {others.map((m) => (
            <MenuItem key={m.name} secondaryContent={m.model === m.name ? undefined : m.model} onClick={() => onChoose(m.name)}>
              {m.name}
            </MenuItem>
          ))}
        </MenuList>
      </MenuPopover>
    </Menu>
  );
}
