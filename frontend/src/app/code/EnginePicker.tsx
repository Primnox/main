import { useEffect, useRef, useState } from 'react';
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
import { PnxChevronDown12, PnxMemory16, PnxSettings, PnxPrimnox16, PnxTerminal16 } from '@primnox/ui';
import { api, type CodeEngine, type CodeEngineId, type EngineOption } from '../../lib/crs';
import { codeError } from './errors';

/* Who does the work in a Code session (backend coding/engines.py): Primnox with whatever model it is set to, or
   another maker's agent as itself: Antigravity on the person's own Google plan, Claude Code on their own API key. */

const useStyles = makeStyles({
  chip: { minWidth: 0 },
  text: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  hint: { display: 'block', color: tokens.colorNeutralForeground3 },
  list: { maxHeight: 'min(420px, 60vh)', overflowY: 'auto', maxWidth: 'min(360px, calc(100vw - 24px))' },
  failed: { display: 'block', padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`, color: tokens.colorNeutralForeground2 },
});

/** Primnox's own commands that are about its own model and prompt. In another agent's session the word goes to that
 *  agent: Antigravity has a /goal and a /compact of its own. */
export const NOT_FOR_ENGINES: ReadonlySet<string> = new Set(['agents', 'btw', 'check', 'compact', 'context', 'goal', 'mcp', 'output-style', 'recap']);

export const ENGINE_NAMES: Record<CodeEngineId, string> = { primnox: 'Primnox', antigravity: 'Antigravity', claude: 'Claude Code' };

const READY_HINT: Record<CodeEngine['id'], string> = {
  antigravity: 'On your own Google plan',
  claude: 'On your own Claude API key',
};
const STATE_HINT: Record<Exclude<CodeEngine['state'], 'ready'>, string> = {
  needs_sign_in: 'Not signed in',
  needs_key: 'Needs your Claude API key',
  not_installed: 'Not installed',
  problem: 'Not working',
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
        <Button appearance="subtle" size="small" icon={value === 'primnox' ? <PnxPrimnox16 /> : <PnxTerminal16 />} className={s.chip} disabled={disabled} aria-label={`Coding agent: ${ENGINE_NAMES[value]}`}>
          <span className={s.text}>{ENGINE_NAMES[value]}</span>
          <PnxChevronDown12 />
        </Button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          <MenuGroup>
            <MenuGroupHeader>Coding agent</MenuGroupHeader>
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

/** Its models and thinking levels as menus. Only it knows them, so they are asked of it: `ask` starts it. */
function EngineMenus({ engine, options, asking, failed, ask, choose, disabled }: {
  engine: CodeEngine['id'];
  options: EngineOption[];
  asking: boolean;
  failed: string | null;
  ask: () => void;
  choose: (option: string, value: string) => void;
  disabled?: boolean;
}) {
  const s = useStyles();
  const name = ENGINE_NAMES[engine];
  const model = options.find((o) => o.id === 'model') ?? { id: 'model', name: 'Model', value: null, choices: [] };
  const thinking = options.find((o) => o.id === 'thought_level');
  const nameOf = (o: EngineOption) => o.choices.find((c) => c.value === o.value)?.name ?? o.value ?? 'default';
  const menu = (o: EngineOption, label: string, icon?: JSX.Element) => (
    <Menu
      key={o.id}
      checkedValues={{ [o.id]: o.value ? [o.value] : [] }}
      onOpenChange={(_, d) => d.open && !o.choices.length && !asking && ask()}
      onCheckedValueChange={(_, d) => d.checkedItems[0] && d.checkedItems[0] !== o.value && choose(o.id, d.checkedItems[0])}
    >
      <MenuTrigger disableButtonEnhancement>
        <Tooltip content={o.id === 'model' ? `The model ${name} uses` : `${name}’s thinking effort`} relationship="description">
          <Button appearance="subtle" size="small" className={s.chip} icon={icon} disabled={disabled} aria-label={`${label}: ${nameOf(o)}`}>
            <span className={s.text}>{o.id === 'model' && (!o.value || o.value === 'default') ? `${name}’s default` : o.value === 'default' ? 'Thinking' : nameOf(o)}</span>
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
          ) : asking || !failed ? (
            <MenuItem disabled>Asking {name} for its models…</MenuItem>
          ) : (
            // It said "Asking Antigravity…" for ever.
            <>
              <Caption1 className={s.failed} role="status">{failed}</Caption1>
              <MenuItem persistOnClick onClick={ask}>Try again</MenuItem>
            </>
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

/** What it offers, read with `read`, which may start it to ask. */
function useOffered(read: (ask: boolean) => Promise<{ options?: EngineOption[] } | undefined> | undefined, again: readonly unknown[], atOnce: boolean) {
  const [options, setOptions] = useState<EngineOption[]>([]);
  const [asking, setAsking] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const turn = useRef(0);
  const load = async (ask: boolean): Promise<void> => {
    const mine = ++turn.current;
    if (ask) {
      setAsking(true);
      setFailed(null);
    }
    try {
      const got = (await read(ask))?.options ?? [];
      if (mine !== turn.current) return;
      setOptions(got);
      const none = !got.some((o) => o.choices.length);
      if (!ask && atOnce && none) return await load(true);
      if (ask && none) setFailed('It didn’t list any models.');
    } catch (e) {
      if (mine === turn.current && ask) setFailed(codeError(e));
    }
    if (mine === turn.current) setAsking(false);
  };
  useEffect(() => {
    void load(false);
    return () => { turn.current++; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, again);
  return { options, setOptions, asking, failed, ask: () => void load(true) };
}

/** On the start screen: its model could only be chosen once the session had begun, so the first message always went to
 *  its own choice. `chosen` is what was picked here; until then it shows what it had last time. */
export function EngineStart({ engine, chosen, onChange, disabled }: {
  engine: CodeEngine['id'];
  chosen: { model?: string; thinking?: string };
  onChange: (v: { model?: string; thinking?: string }) => void;
  disabled?: boolean;
}) {
  const o = useOffered((ask) => api.codeEngineOptions?.(engine, ask), [engine], true);
  const field = (id: string) => (id === 'model' ? 'model' : 'thinking') as 'model' | 'thinking';
  return (
    <EngineMenus
      engine={engine}
      options={o.options.map((x) => ({ ...x, value: chosen[field(x.id)] ?? x.value }))}
      asking={o.asking}
      failed={o.failed}
      ask={o.ask}
      choose={(id, value) => onChange({ ...chosen, [field(id)]: value })}
      disabled={disabled}
    />
  );
}

/** In a session: the engine's own models and thinking levels, as it lists them. */
export function EngineOptions({ sessionId, engine, settled, onError }: { sessionId: string; engine: CodeEngine['id']; settled: number; onError: (message: string) => void }) {
  // Before the first message it may not have said what it has. Opening the menu asks it.
  const o = useOffered((ask) => api.codeSessionEngine?.(sessionId, ask), [sessionId, settled], false);
  const choose = async (option: string, value: string) => {
    try {
      o.setOptions((await api.setCodeSessionEngine(sessionId, option, value)).options);
    } catch (e) {
      onError(codeError(e));
    }
  };
  return <EngineMenus engine={engine} options={o.options} asking={o.asking} failed={o.failed} ask={o.ask} choose={(id, v) => void choose(id, v)} />;
}
