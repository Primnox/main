import { useEffect, useState } from 'react';
import {
  Menu,
  MenuDivider,
  MenuItem,
  MenuItemRadio,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Text,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { ChevronDownRegular, SettingsRegular } from '@fluentui/react-icons';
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
    maxWidth: '200px',
    padding: `${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalXS}`,
    borderRadius: tokens.borderRadiusMedium,
    color: tokens.colorNeutralForeground2,
    fontSize: tokens.fontSizeBase200,
    cursor: 'pointer',
    ':hover': { color: tokens.colorNeutralForeground1, backgroundColor: tokens.colorSubtleBackgroundHover },
    ':focus-visible': { outline: `${tokens.strokeWidthThick} solid ${tokens.colorStrokeFocus2}` },
  },
  // A long profile name gives way before the send button does, ending in an
  // ellipsis with the full name on hover (main's fix, same aim).
  triggerLabel: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  chevron: { flex: 'none' },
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

  /* A single choice, so Fluent's radio items: the list reserves the checkmark
     column for every row and draws the check on the active one. A plain
     MenuItem given a `checkmark` indented only the active row and never drew
     the check at all. */
  return (
    <Menu
      hasCheckmarks
      checkedValues={{ model: active ? [active.name] : [] }}
      onCheckedValueChange={(_, data) => {
        const name = data.checkedItems[0];
        if (name && name !== active?.name) select(name);
      }}
    >
      <MenuTrigger disableButtonEnhancement>
        <button type="button" className={styles.trigger} title={active?.name ?? 'Model'} aria-label={`Model: ${active?.name ?? 'choose a model'}`}>
          <Text className={styles.triggerLabel}>{active?.name ?? 'Model'}</Text>
          <ChevronDownRegular fontSize={12} className={styles.chevron} />
        </button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {profiles.map((p) => (
            <MenuItemRadio
              key={p.name}
              name="model"
              value={p.name}
              disabled={busy === p.name}
              secondaryContent={<span className={styles.itemModel}>{p.model}</span>}
            >
              {p.name}
            </MenuItemRadio>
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
