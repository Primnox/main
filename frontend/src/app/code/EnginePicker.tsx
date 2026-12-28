import { useCallback, useEffect, useState } from 'react';
import {
  Button,
  Caption1,
  Menu,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuItemRadio,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Tooltip,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { PnxChevronDown12, PnxMemory16, PnxSettings, PnxSparkle16 } from '@primnox/ui';
import { api, type CodeEngine, type CodeEngineId, type EngineOption } from '../../lib/crs';
import { codeError } from './errors';

/* Who does the work in a Code session (backend coding/engines.py): Primnox with whatever model it is set to, or
   another maker's agent as itself: Antigravity on the person's own Google plan, Claude Code on their own API key. */

const useStyles = makeStyles({
  chip: { minWidth: 0 },
  text: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  hint: { display: 'block', color: tokens.colorNeutralForeground3 },
  list: { maxHeight: 'min(420px, 60vh)', overflowY: 'auto' },
});

/** Primnox's own commands that are about its own model and prompt. In another agent's session the word goes to that
 *  agent: Antigravity has a /goal and a /compact of its own. */
export const NOT_FOR_ENGINES: ReadonlySet<string> = new Set(['agents', 'btw', 'check', 'compact', 'context', 'goal', 'mcp', 'output-style', 'recap']);

export const ENGINE_NAMES: Record<CodeEngineId, string> = { primnox: 'Primnox', antigravity: 'Antigravity', claude: 'Claude Code' };

const READY_HINT: Record<CodeEngine['id'], string> = {
  antigravity: 'As itself, on your own Google plan',
  claude: 'As itself, on your own Claude API key',
};
const STATE_HINT: Record<Exclude<CodeEngine['state'], 'ready'>, string> = {
  needs_sign_in: 'Not signed in',
  needs_key: 'Needs your Claude API key',
  not_installed: 'Not installed',
  problem: 'Something is wrong with it',
};

/** The start screen's choice. Not there for somebody with neither agent: Settings › Models has them. */
export function WhoWorks({ value, onChange, onManage, disabled }: { value: CodeEngineId; onChange: (v: CodeEngineId) => void; onManage?: () => void; disabled?: boolean }) {
  const s = useStyles();
  const [engines, setEngines] = useState<CodeEngine[]>([]);
  useEffect(() => {
    let live = true;
    Promise.resolve(api.codeEngines?.()).then((r) => live && setEngines(r?.engines ?? []), () => undefined);
    return () => {
      live = false;
    };
  }, []);
  const there = engines.filter((e) => e.state !== 'not_installed');
  if (!there.length) return null;
  const broken = there.some((e) => e.state !== 'ready');
  return (
    <Menu checkedValues={{ engine: [value] }} onCheckedValueChange={(_, d) => d.checkedItems[0] && onChange(d.checkedItems[0] as CodeEngineId)}>
      <MenuTrigger disableButtonEnhancement>
        <Button appearance="subtle" size="small" icon={<PnxSparkle16 />} className={s.chip} disabled={disabled} aria-label={`Who works: ${ENGINE_NAMES[value]}`}>
          <span className={s.text}>{ENGINE_NAMES[value]}</span>
          <PnxChevronDown12 />
        </Button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          <MenuGroup>
            <MenuGroupHeader>Who does the work</MenuGroupHeader>
            <MenuItemRadio name="engine" value="primnox">
              Primnox
              <Caption1 className={s.hint}>With the model you choose</Caption1>
            </MenuItemRadio>
            {there.map((e) => (
              <MenuItemRadio key={e.id} name="engine" value={e.id} disabled={e.state !== 'ready'}>
                {e.name}
                <Caption1 className={s.hint}>{e.state === 'ready' ? READY_HINT[e.id] : STATE_HINT[e.state]}</Caption1>
              </MenuItemRadio>
            ))}
          </MenuGroup>
          {broken && onManage && (
            <>
              <MenuDivider />
              <MenuItem icon={<PnxSettings />} onClick={onManage}>
                Set it up in Settings…
              </MenuItem>
            </>
          )}
        </MenuList>
      </MenuPopover>
    </Menu>
  );
}

/** In a session: the engine's own models and thinking levels, as it lists them. */
export function EngineOptions({ sessionId, engine, settled, onError }: { sessionId: string; engine: CodeEngine['id']; settled: number; onError: (message: string) => void }) {
  const s = useStyles();
  const name = ENGINE_NAMES[engine];
  const [options, setOptions] = useState<EngineOption[]>([]);
  const load = useCallback(
    (ask: boolean) =>
      Promise.resolve(api.codeSessionEngine?.(sessionId, ask)).then(
        (r) => setOptions(r?.options ?? []),
        (e) => {
          if (ask) onError(codeError(e));
        },
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [sessionId],
  );
  useEffect(() => {
    void load(false);
  }, [load, settled]);

  const choose = async (option: string, value: string) => {
    try {
      setOptions((await api.setCodeSessionEngine(sessionId, option, value)).options);
    } catch (e) {
      onError(codeError(e));
    }
  };

  // Before the first message it hasn't said what it has. Opening the menu asks it.
  const model = options.find((o) => o.id === 'model') ?? { id: 'model', name: 'Model', value: null, choices: [] };
  const thinking = options.find((o) => o.id === 'thought_level');
  const nameOf = (o: EngineOption) => o.choices.find((c) => c.value === o.value)?.name ?? o.value ?? 'its own choice';
  const menu = (o: EngineOption, label: string, icon?: JSX.Element) => (
    <Menu
      key={o.id}
      checkedValues={{ [o.id]: o.value ? [o.value] : [] }}
      onOpenChange={(_, d) => d.open && !o.choices.length && void load(true)}
      onCheckedValueChange={(_, d) => d.checkedItems[0] && d.checkedItems[0] !== o.value && void choose(o.id, d.checkedItems[0])}
    >
      <MenuTrigger disableButtonEnhancement>
        <Tooltip content={o.id === 'model' ? `The model ${name} uses` : `How hard ${name} thinks`} relationship="description">
          <Button appearance="subtle" size="small" className={s.chip} icon={icon} aria-label={`${label}: ${nameOf(o)}`}>
            <span className={s.text}>{o.id === 'model' && (!o.value || o.value === 'default') ? name : o.value === 'default' ? 'Thinking' : nameOf(o)}</span>
            <PnxChevronDown12 />
          </Button>
        </Tooltip>
      </MenuTrigger>
      <MenuPopover className={s.list}>
        <MenuList>
          {o.choices.length ? (
            o.choices.map((c) => (
              <MenuItemRadio key={c.value} name={o.id} value={c.value}>
                {c.name}
              </MenuItemRadio>
            ))
          ) : (
            <MenuItem disabled>Asking {name}…</MenuItem>
          )}
        </MenuList>
      </MenuPopover>
    </Menu>
  );
  // The labels are how the /model and /effort commands and their shortcuts find these.
  return (
    <>
      {thinking && menu(thinking, 'Effort', <PnxMemory16 />)}
      {menu(model, 'Model')}
    </>
  );
}
