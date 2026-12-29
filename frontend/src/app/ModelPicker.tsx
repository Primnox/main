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
import { PnxChevronDown, PnxSearch, PnxSettings } from '@primnox/ui';
import { MODEL_CHANGED, modelChanged, onModelChange, shortModel, shownName } from '../lib/modelLabel';
import { IS_WEB } from '../lib/platform';
import { api, friendlyError } from '../lib/crs';
import { AllModels, modelsOf, type Pickable } from './AllModels';
import { Dialog } from './Dialog';
import { CREDIT_NAME, SETS_UP_CREDITS, onAnotherPc, useAiCredits } from './account/credits';

export { MODEL_CHANGED };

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
  popover: { maxWidth: 'min(440px, calc(100vw - 24px))', maxHeight: 'min(560px, 75vh)', overflowY: 'auto', ...shorthands.borderColor(tokens.colorNeutralStroke2) },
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

// A provider with no more than this many shows them all in the menu. Of one with more: the one it is set to and those
// chosen here lately; the rest are under "All models…".
const FEW = 6;
const LATELY = 4;
const LATELY_KEY = 'pnx.models-lately';
type Lately = Record<string, string[]>;
const lately = (): Lately => {
  try {
    const kept = JSON.parse(localStorage.getItem(LATELY_KEY) ?? '{}');
    return kept && typeof kept === 'object' ? kept : {};
  } catch {
    return {};
  }
};
const remember = (name: string, ...models: string[]) => {
  const was = lately();
  try {
    localStorage.setItem(LATELY_KEY, JSON.stringify({ ...was, [name]: [...new Set([...models, ...(was[name] ?? [])])].filter(Boolean).slice(0, LATELY) }));
  } catch { /* no storage: the menu shows fewer */ }
};
// One choice of the menu: the provider and the model. A name can hold any sign but this one.
const both = (name: string, model: string) => `${name}\n${model}`;
const isCredit = (p: Pickable) => p.name === CREDIT_NAME || shownName(p) !== p.name;

export function ModelPicker({ onManage, withEffort = false }: { onManage?: () => void; withEffort?: boolean } = {}) {
  const styles = useStyles();
  const [profiles, setProfiles] = useState<Pickable[]>([]);
  // null: not read yet. False: it couldn't be, which made the whole menu go until the app was started again.
  const [read, setRead] = useState<boolean | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const ai = useAiCredits(null, SETS_UP_CREDITS);

  const refresh = async () => {
    try {
      const { profiles: list } = await api.models();
      setProfiles((list ?? []) as Pickable[]);
      setRead(true);
    } catch {
      // What was read before stands: a menu that is a moment old is better than none.
      setRead((was) => was ?? false);
    }
  };

  /* Read once, it went on showing the old model after a switch in Settings, on the phone or in the terminal. */
  useEffect(() => {
    void refresh();
    return onModelChange(() => void refresh());
  }, []);
  useEffect(() => {
    if (read !== false) return;
    const again = setInterval(() => void refresh(), 4000);
    return () => clearInterval(again);
  }, [read]);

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

  const active = profiles.find((p) => p.active && (p.model || isCredit(p)));
  // Of a provider with several, which model it is says more than who runs it.
  const shown = (p?: Pickable) => (!p ? undefined : isCredit(p) || modelsOf(p).length < 2 ? shownName(p) : shortModel(p.model));
  // For the credits, who pays: the model's long id left "Primnox AI credi…" of their name.
  const beside = (p: Pickable) => (p.name === CREDIT_NAME ? 'Primnox pays' : shownName(p) === p.name ? p.model : p.name);

  /* Not `activateModel`: the first time there is no key for them here yet, and later another PC may have taken them. What
     went wrong is said in a dialog, as the menu has closed by then. */
  const useCredits = async (instead = false) => {
    setBusy(CREDIT_NAME);
    if (await ai.use(instead)) modelChanged(CREDIT_NAME);
    await refresh();
    setBusy(null);
  };

  const select = async (name: string, model: string) => {
    if (SETS_UP_CREDITS && name === CREDIT_NAME) return useCredits();
    setBusy(name);
    const p = profiles.find((x) => x.name === name);
    try {
      if (model && model !== p?.model) await api.useModel(name, model);
      if (!p?.active) await api.activateModel(name);
      remember(name, model, p?.model ?? '');
      /* Said, so what depends on the model can look again: Code's context meter
         kept the last reply's window, the old model's, until another reply came. */
      modelChanged(name);
    } catch (e) {
      /* A switch that failed was an unhandled rejection, and then nothing at all:
         the menu had closed, and the next message went to the old model. The list
         is read again, so it shows the model actually in use. */
      setProblem(friendlyError(e, 'Try again.'));
    } finally {
      await refresh();
      setBusy(null);
    }
  };

  // Somebody who has them is offered them before they are set up here.
  const offered = !!ai.credits?.has && !profiles.some((p) => p.name === CREDIT_NAME);
  const listed: Pickable[] = offered ? [...profiles, { name: CREDIT_NAME, model: '', active: false }] : profiles;
  const usable = listed.filter((p) => isCredit(p) || modelsOf(p).length);
  // Chosen, one without a model only repeats what is typed. It is set up first.
  const empty = listed.filter((p) => !usable.includes(p));
  // More than the menu shows, or a provider nobody has asked yet.
  const more = usable.some((p) => !isCredit(p) && (modelsOf(p).length > FEW || (modelsOf(p).length < 2 && p.kind !== 'ollama')));
  const rowsOf = (p: Pickable) => {
    const has = modelsOf(p);
    return has.length <= FEW ? has : [p.model || has[0], ...(lately()[p.name] ?? []).filter((m) => m !== p.model && has.includes(m))];
  };
  const canAsk = !!ai.credits && !ai.credits.has && ai.credits.can_ask;
  const elsewhere = onAnotherPc(ai.error);
  if (listed.length === 0 && (read === null || !onManage)) return null;

  /* A single choice, so Fluent's radio items: the list reserves the checkmark
     column for every row and draws the check on the active one. A plain
     MenuItem given a `checkmark` indented only the active row and never drew
     the check at all. */
  return (
    <>
    <Menu
      hasCheckmarks
      onOpenChange={(_, d) => {
        if (!d.open) return;
        ai.look();
        void refresh();
      }}
      positioning={{ overflowBoundaryPadding: 8 }}
      checkedValues={{ model: active ? [both(active.name, active.model)] : [], effort: [effort] }}
      onCheckedValueChange={(_, data) => {
        if (data.name === 'effort') {
          if (data.checkedItems[0]) chooseEffort(data.checkedItems[0]);
          return;
        }
        const [name, model = ''] = (data.checkedItems[0] ?? '').split('\n');
        // The credits can be chosen while they are: another PC has taken them, and this takes them back.
        if (name && (name !== active?.name || model !== active.model || (name === CREDIT_NAME && ai.credits?.has && !ai.credits.in_use))) void select(name, model);
      }}
    >
      <MenuTrigger disableButtonEnhancement>
        <button type="button" className={styles.trigger} title={active ? [shown(active), beside(active)].filter((x, i, a) => a.indexOf(x) === i).join(', ') : 'Model'} aria-label={`Model: ${shown(active) ?? 'choose a model'}`}>
          <Text className={styles.triggerLabel}>{shown(active) ?? 'Model'}</Text>
          <PnxChevronDown fontSize={12} className={styles.chevron} />
        </button>
      </MenuTrigger>
      <MenuPopover className={styles.popover}>
        <MenuList>
          {read === false && !listed.length && <MenuItem disabled>Your models couldn’t be read. Trying again…</MenuItem>}
          {usable.map((p) =>
            isCredit(p) || modelsOf(p).length < 2 ? (
              <MenuItemRadio
                key={p.name}
                name="model"
                value={both(p.name, p.model || modelsOf(p)[0] || '')}
                disabled={busy !== null}
                title={`${shownName(p)}, ${beside(p) || modelsOf(p)[0]}`}
                content={{ className: styles.itemName }}
                secondaryContent={{ className: styles.itemModel, children: beside(p) || modelsOf(p)[0] }}
              >
                {shownName(p)}
              </MenuItemRadio>
            ) : (
              <MenuGroup key={p.name}>
                <MenuGroupHeader>{p.name}</MenuGroupHeader>
                {rowsOf(p).map((m) => (
                  <MenuItemRadio key={m} name="model" value={both(p.name, m)} disabled={busy !== null} title={`${m}, ${p.name}`} content={{ className: styles.itemName }}>
                    {m}
                  </MenuItemRadio>
                ))}
              </MenuGroup>
            ),
          )}
          {onManage && empty.map((p) => (
            <MenuItem key={p.name} onClick={onManage} title={`${p.name} has no model yet`} content={{ className: styles.itemName }} secondaryContent={{ className: styles.itemModel, children: 'Choose a model for it…' }}>
              {p.name}
            </MenuItem>
          ))}
          {more && <MenuItem icon={<PnxSearch />} onClick={() => setAll(true)}>All models…</MenuItem>}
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
    <AllModels open={all} onClose={() => setAll(false)} profiles={usable.filter((p) => !isCredit(p))} onFound={() => void refresh()} onChoose={(name, model) => void select(name, model)} />
    <Dialog open={!!problem} onOpenChange={(_, d) => !d.open && setProblem(null)}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>The model wasn’t changed</DialogTitle>
          <DialogContent>{problem}</DialogContent>
          <DialogActions>
            <Button appearance="primary" onClick={() => setProblem(null)}>Close</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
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
