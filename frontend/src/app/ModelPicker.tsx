import { useEffect, useState } from 'react';
import {
  Menu,
  MenuDivider,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Text,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { CheckmarkRegular, ChevronDownRegular, SettingsRegular } from '@fluentui/react-icons';
import { api } from '../lib/crs';

interface ModelProfile {
  name: string;
  model: string;
  active: boolean;
}

const useStyles = makeStyles({
  trigger: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXXS,
    minWidth: 0,
    maxWidth: '220px',
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
    cursor: 'pointer',
    ':hover': { color: tokens.colorNeutralForeground2 },
  },
  // A long profile name ("glm-5.3-flash via a custom gateway") ends in an
  // ellipsis with the full name on hover, rather than widening the composer.
  triggerName: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  itemModel: {
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase100,
  },
});

/* Real backend data (api.models()/activateModel — lib/crs.ts), fresh Fluent
 * build rather than the existing CRT ModelSwitcher in packages/ui: same
 * "full rewrite, not a restyle" call already made for the account menu.
 */
export function ModelPicker({ onManage }: { onManage?: () => void } = {}) {
  const styles = useStyles();
  const [profiles, setProfiles] = useState<ModelProfile[]>([]);
  const [busy, setBusy] = useState<string | null>(null);

  const refresh = async () => {
    try {
      const { profiles: list } = await api.models();
      setProfiles((list ?? []) as ModelProfile[]);
    } catch {
      setProfiles([]);
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const active = profiles.find((p) => p.active);

  const select = async (name: string) => {
    setBusy(name);
    try {
      await api.activateModel(name);
      await refresh();
    } finally {
      setBusy(null);
    }
  };

  if (profiles.length === 0) return null;

  return (
    <Menu>
      <MenuTrigger disableButtonEnhancement>
        <button type="button" className={styles.trigger} title={active?.name ?? 'Model'}>
          <Text className={styles.triggerName}>{active?.name ?? 'Model'}</Text>
          <ChevronDownRegular fontSize={12} />
        </button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {profiles.map((p) => (
            <MenuItem
              key={p.name}
              disabled={busy === p.name}
              onClick={() => select(p.name)}
              checkmark={p.active ? <CheckmarkRegular /> : null}
              secondaryContent={<span className={styles.itemModel}>{p.model}</span>}
            >
              {p.name}
            </MenuItem>
          ))}
          {onManage && (
            <>
              <MenuDivider />
              <MenuItem icon={<SettingsRegular />} onClick={onManage}>
                Manage models…
              </MenuItem>
            </>
          )}
        </MenuList>
      </MenuPopover>
    </Menu>
  );
}
