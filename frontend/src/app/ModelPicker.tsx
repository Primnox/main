import { useEffect, useState } from 'react';
import {
  Button,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Menu,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuItemRadio,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Text,
  makeStyles,
  shorthands,
  tokens,
} from '@fluentui/react-components';
import { PnxChevronDown, PnxSettings } from '@primnox/ui';
import { shownName } from '../lib/modelLabel';
import { IS_WEB } from '../lib/platform';
import { api } from '../lib/crs';
import { Dialog } from './Dialog';
import { CREDIT_NAME, SETS_UP_CREDITS, onAnotherPc, useAiCredits } from './account/credits';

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
  // Fluent stops a menu at 300px, and a model's name beside its provider's broke both over two lines.
  // The edge: it opens over the message box, which in the dark is the same colour.
  popover: { maxWidth: 'min(440px, calc(100vw - 24px))', ...shorthands.borderColor(tokens.colorNeutralStroke2) },
  itemName: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  // The provider gives way first: the model is what is being chosen.
  itemModel: {
    minWidth: '4em',
    flexShrink: 1000,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
  },
});

/* Real backend data (api.models()/activateModel — lib/crs.ts), fresh Fluent
 * build rather than the existing CRT ModelSwitcher in packages/ui: same
 * "full rewrite, not a restyle" call already made for the account menu.
 */
const EFFORTS = [
  ['auto', 'Auto'],
  ['low', 'Low'],
  ['medium', 'Medium'],
  ['high', 'High'],
] as const;

/** Fired on window when the model in use changes; `detail` is the profile's name. */
export const MODEL_CHANGED = 'pnx:model-changed';

export function ModelPicker({ onManage, withEffort = false }: { onManage?: () => void; withEffort?: boolean } = {}) {
  const styles = useStyles();
  const [profiles, setProfiles] = useState<ModelProfile[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const ai = useAiCredits(null, SETS_UP_CREDITS);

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

  const [effort, setEffort] = useState('auto');
  useEffect(() => {
    if (!withEffort) return;
    let live = true;
    Promise.resolve(api.settings?.())
      .then((s) => live && s?.stored?.['chat.effort'] && setEffort(s.stored['chat.effort']))
      .catch(() => undefined);
    return () => { live = false; };
  }, [withEffort]);

  const chooseEffort = (value: string) => {
    const before = effort;
    setEffort(value);
    api.writeSettings({ 'chat.effort': value })
      .then((r) => r?.rejected?.['chat.effort'] && setEffort(before))
      .catch(() => setEffort(before));
  };

  const active = profiles.find((p) => p.active);
  const shown = (p?: { name: string; model: string }) => (p ? shownName(p) : undefined);
  // For the credits, who pays: the model's long id left "Primnox AI credi…" of their name.
  const beside = (p: ModelProfile) => (p.name === CREDIT_NAME ? 'Primnox pays' : shown(p) === p.name ? p.model : p.name);

  /* Not `activateModel`: the first time there is no key for them here yet, and later another PC may have taken them. What
     went wrong is said in a dialog, as the menu has closed by then. */
  const useCredits = async (instead = false) => {
    setBusy(CREDIT_NAME);
    if (await ai.use(instead)) window.dispatchEvent(new CustomEvent(MODEL_CHANGED, { detail: CREDIT_NAME }));
    await refresh();
    setBusy(null);
  };

  const select = async (name: string) => {
    if (SETS_UP_CREDITS && name === CREDIT_NAME) return useCredits();
    setBusy(name);
    try {
      await api.activateModel(name);
      /* Said, so what depends on the model can look again: Code's context meter
         kept the last reply's window, the old model's, until another reply came. */
      window.dispatchEvent(new CustomEvent(MODEL_CHANGED, { detail: name }));
    } catch {
      /* A switch that failed was an unhandled rejection: the menu showed nothing
         and the check stayed where you put it. The list is read again, so it
         shows the model actually in use. */
    } finally {
      await refresh();
      setBusy(null);
    }
  };

  // Somebody who has them is offered them before they are set up here.
  const offered = !!ai.credits?.has && !profiles.some((p) => p.name === CREDIT_NAME);
  const listed = offered ? [...profiles, { name: CREDIT_NAME, model: '', active: false }] : profiles;
  const canAsk = !!ai.credits && !ai.credits.has && ai.credits.can_ask;
  const elsewhere = onAnotherPc(ai.error);
  if (listed.length === 0) return null;

  /* A single choice, so Fluent's radio items: the list reserves the checkmark
     column for every row and draws the check on the active one. A plain
     MenuItem given a `checkmark` indented only the active row and never drew
     the check at all. */
  return (
    <>
    <Menu
      hasCheckmarks
      onOpenChange={(_, d) => d.open && ai.look()}
      positioning={{ overflowBoundaryPadding: 8 }}
      checkedValues={{ model: active ? [active.name] : [], effort: [effort] }}
      onCheckedValueChange={(_, data) => {
        if (data.name === 'effort') {
          if (data.checkedItems[0]) chooseEffort(data.checkedItems[0]);
          return;
        }
        const name = data.checkedItems[0];
        // The credits can be chosen while they are: another PC has taken them, and this takes them back.
        if (name && (name !== active?.name || (name === CREDIT_NAME && ai.credits?.has && !ai.credits.in_use))) select(name);
      }}
    >
      <MenuTrigger disableButtonEnhancement>
        <button type="button" className={styles.trigger} title={shown(active) ?? 'Model'} aria-label={`Model: ${shown(active) ?? 'choose a model'}`}>
          <Text className={styles.triggerLabel}>{shown(active) ?? 'Model'}</Text>
          <PnxChevronDown fontSize={12} className={styles.chevron} />
        </button>
      </MenuTrigger>
      <MenuPopover className={styles.popover}>
        <MenuList>
          {listed.map((p) => (
            <MenuItemRadio
              key={p.name}
              name="model"
              value={p.name}
              disabled={busy === p.name}
              title={`${shown(p)}, ${beside(p)}`}
              content={{ className: styles.itemName }}
              secondaryContent={{ className: styles.itemModel, children: beside(p) }}
            >
              {shown(p)}
            </MenuItemRadio>
          ))}
          {withEffort && !IS_WEB && (
            <>
              <MenuDivider />
              <MenuGroup>
                <MenuGroupHeader>Thinking effort</MenuGroupHeader>
                {EFFORTS.map(([value, label]) => (
                  <MenuItemRadio key={value} name="effort" value={value}>
                    {label}
                  </MenuItemRadio>
                ))}
              </MenuGroup>
            </>
          )}
          {onManage && (
            <>
              <MenuDivider />
              {canAsk && <MenuItem onClick={onManage}>Ask for AI credits…</MenuItem>}
              <MenuItem icon={<PnxSettings />} onClick={onManage}>
                Manage models…
              </MenuItem>
            </>
          )}
        </MenuList>
      </MenuPopover>
    </Menu>
    <Dialog open={!!ai.error} onOpenChange={(_, d) => !d.open && ai.forgetError()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{elsewhere ? 'Use your AI credits here?' : 'Your AI credits couldn’t be used'}</DialogTitle>
          <DialogContent>{ai.error}</DialogContent>
          <DialogActions>
            <Button appearance="secondary" disabled={ai.busy !== null} onClick={ai.forgetError}>{elsewhere ? 'Cancel' : 'Close'}</Button>
            {elsewhere && (
              <Button appearance="primary" disabled={ai.busy !== null} onClick={() => void useCredits(true)}>Use them here</Button>
            )}
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
    </>
  );
}
