import { useEffect, useRef, useState } from 'react';
import {
  Button,
  Menu,
  MenuButton,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { PnxAdd20, PnxArrowUp20, PnxCode20, PnxDocument20, PnxGlobe20, PnxList20, PnxMemory20, PnxOptions20, PnxSearch20, PnxSlides20, PnxStopFilled20, PnxTerminal20, PnxUpload, PnxWindowNew20 } from '@primnox/ui';
import { api } from '../lib/crs';
import { IS_WEB } from '../lib/platform';
import { useElementWidth } from './useWidth';
import { kindColor, kindIcon } from './artifactMeta';
import type { TabFile } from './workspace/TabStrip';
import { NEW_FILES, SHEET_FILES, type NewFile } from './workspace/newFiles';

const useStyles = makeStyles({
  row: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS, minWidth: 0 },
  spacer: { flex: 1, minWidth: 0 },
  hiddenInput: { display: 'none' },
  // May shrink (the model name truncates); the buttons either side may not.
  extras: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, minWidth: 0, color: tokens.colorNeutralForeground3 },
  /* Too narrow for privacy + model beside Send: they take their own line under
     the buttons. Inline, they pushed Send past the composer's edge, where it
     could not be seen or clicked. */
  extrasBelow: { order: 1, flexBasis: '100%', justifyContent: 'flex-end' },
  fixed: { flexShrink: 0 },
  // The home composer's controls are the larger, rounder set from the
  // reference: 44px circles and pill-shaped outline buttons.
  circleLarge: { minWidth: '44px', width: '44px', height: '44px' },
  pillLarge: { height: '44px', paddingLeft: tokens.spacingHorizontalL, paddingRight: tokens.spacingHorizontalL, fontWeight: tokens.fontWeightRegular },
  pill: { fontWeight: tokens.fontWeightRegular, flexShrink: 0 },
  send: { flex: 'none' },
});

/* Below this width of the button row the status extras move under it. Measured
   at 390px: attach, Tools and Send take ~210px of a ~240px row, and the
   privacy badge plus model name need ~190px more. */
const EXTRAS_INLINE_MIN = 460;
/* Compact: Tools is only its icon, so the privacy badge and a model name that
   can shorten fit beside Send from about this width. At 375px a phone's row is
   ~327px; below ~300 they still take a line of their own. */
const EXTRAS_INLINE_MIN_COMPACT = 310;

/* The tools a turn can be pointed at, each mapped to the backend tool that
 * does it. An entry only appears when GET /tools lists that tool, so the menu
 * can't offer something this install can't do. Choosing one writes a lead-in
 * into the composer — it doesn't switch a mode, because Primnox still decides
 * from the request which tools to use; this just says so up front.
 */
const TOOL_PROMPTS: { tool: string; label: string; prompt: string; icon: React.ReactElement; group: 'Make' | 'Find' | 'Act' }[] = [
  { tool: 'run_python', label: 'Run Python', prompt: 'Use Python to ', icon: <PnxCode20 />, group: 'Make' },
  { tool: 'create_workspace', label: 'Write a document', prompt: 'Write a document about ', icon: <PnxDocument20 />, group: 'Make' },
  { tool: 'render_slide_json', label: 'Make a slide deck', prompt: 'Make a slide deck about ', icon: <PnxSlides20 />, group: 'Make' },
  { tool: 'search_assets', label: 'Search my files', prompt: 'Search my files for ', icon: <PnxSearch20 />, group: 'Find' },
  /* fetch_url, not read_page: read_page only reads a page inside a browser
     window Primnox already controls, so the entry was offered when nothing
     could actually open a link. fetch_url reads any public page, and the sites
     Agent Reach covers (integrations/reach.py). */
  { tool: 'fetch_url', label: 'Read a web page', prompt: 'Read this page and summarize it: ', icon: <PnxGlobe20 />, group: 'Find' },
  { tool: 'recall_memory', label: 'Ask what it remembers', prompt: 'What do you remember about ', icon: <PnxMemory20 />, group: 'Find' },
  { tool: 'run_shell', label: 'Run a shell command', prompt: 'Run a shell command to ', icon: <PnxTerminal20 />, group: 'Act' },
  { tool: 'control_window', label: 'Work in an open window', prompt: 'In the window I have open, ', icon: <PnxWindowNew20 />, group: 'Act' },
];

/* Attach, tools, and send.
 *
 * Attach uploads through POST /assets. In an incognito chat it is disabled and
 * says why: an uploaded file is bytes on disk, which is exactly what an
 * incognito conversation promises not to write, and the server refuses it
 * anyway.
 *
 * The reference's microphone and web-search pill are not here: speech is only
 * wired to a lesson's questions so far (listening.ts), web search is reached by
 * asking for it, and a control that looks live but does nothing is worse than
 * its absence.
 *
 * While a turn is running the send button becomes Stop, because that is the
 * one thing worth doing with it then.
 */
export function ComposerActions({
  canSend,
  onSend,
  onAttach,
  attachDisabledReason,
  running,
  onStop,
  onInsert,
  onOpenToolSettings,
  onNewFile,
  onOpenSheet,
  filesHere,
  onOpenFile,
  memoryOff,
  onToggleMemory,
  extras,
  size = 'medium',
  compact = false,
}: {
  canSend: boolean;
  onSend: () => void;
  onAttach: (files: File[]) => void;
  /** Set when attaching is not possible; shown as the button's tooltip. */
  attachDisabledReason?: string;
  running: boolean;
  onStop: () => void;
  /** Writes a lead-in into the composer. */
  onInsert: (text: string) => void;
  onOpenToolSettings?: () => void;
  /** Starts a blank document, sheet or board beside this chat. */
  onNewFile?: (f: NewFile) => void;
  /** Opens a spreadsheet from the computer as a sheet. */
  onOpenSheet?: (f: File) => void;
  /** The files this chat has already, asked for as the menu opens. */
  filesHere?: () => Promise<TabFile[]>;
  onOpenFile?: (id: string) => void;
  /** This chat is started with memory off. Shown in the menu; only switchable
      (onToggleMemory) while the chat has no messages. */
  memoryOff?: boolean;
  onToggleMemory?: () => void;
  /** Status controls shown beside Send (privacy, model). */
  extras?: React.ReactNode;
  size?: 'medium' | 'large';
  /** Very narrow composer: Tools shows as its icon, so the model name keeps some room. */
  compact?: boolean;
}) {
  const styles = useStyles();
  const inputRef = useRef<HTMLInputElement>(null);
  const sheetRef = useRef<HTMLInputElement>(null);
  const [here, setHere] = useState<TabFile[]>([]);
  const [available, setAvailable] = useState<Set<string> | null>(null);
  const large = size === 'large';
  const rowRef = useRef<HTMLDivElement>(null);
  const extrasBelow = useElementWidth(rowRef) < (compact ? EXTRAS_INLINE_MIN_COMPACT : EXTRAS_INLINE_MIN);

  useEffect(() => {
    api
      .tools()
      .then((d) => setAvailable(new Set((d.tools ?? []).map((t) => t.name))))
      .catch(() => setAvailable(new Set()));
  }, []);

  const offered = TOOL_PROMPTS.filter((t) => available?.has(t.tool));
  const groups = (['Make', 'Find', 'Act'] as const).map((g) => [g, offered.filter((t) => t.group === g)] as const).filter(([, items]) => items.length);

  return (
    <div className={styles.row} ref={rowRef}>
      <input
        ref={inputRef}
        type="file"
        multiple
        className={styles.hiddenInput}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          // Cleared so choosing the same file again still fires onChange.
          e.target.value = '';
          if (files.length) onAttach(files);
        }}
      />
      {onOpenSheet && <input ref={sheetRef} type="file" accept={SHEET_FILES} className={styles.hiddenInput} aria-label="Open a spreadsheet" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) onOpenSheet(f); }} />}
      {/* Below: above it lay over the words being typed. */}
      <Tooltip content={attachDisabledReason ?? 'Attach files'} relationship="label" positioning="below-start">
        <Button
          appearance="subtle"
          shape="circular"
          icon={<PnxAdd20 />}
          className={mergeClasses(styles.fixed, large && styles.circleLarge)}
          disabledFocusable={!!attachDisabledReason}
          onClick={() => inputRef.current?.click()}
          aria-label="Attach files"
        />
      </Tooltip>

      {onNewFile && (
        <Menu onOpenChange={(_, d) => { if (d.open) filesHere?.().then((f) => setHere(f.slice(0, 8)), () => setHere([])); }}>
          <MenuTrigger disableButtonEnhancement>
            <Tooltip content="New file" relationship="label">
              <Button appearance="subtle" shape="circular" icon={<PnxDocument20 />} className={mergeClasses(styles.fixed, large && styles.circleLarge)} aria-label="New file" />
            </Tooltip>
          </MenuTrigger>
          <MenuPopover><MenuList>
            {here.length > 0 && onOpenFile && (
              <>
                <MenuGroup>
                  <MenuGroupHeader>In this chat</MenuGroupHeader>
                  {here.map((f) => <MenuItem key={f.id} icon={<span style={{ color: kindColor(f.kind) }}>{kindIcon(f.kind)}</span>} onClick={() => onOpenFile(f.id)}>{f.title}</MenuItem>)}
                </MenuGroup>
                <MenuDivider />
              </>
            )}
            {NEW_FILES.map((f) => <MenuItem key={f.label} icon={<span style={{ color: kindColor(f.look) }}>{f.icon}</span>} onClick={() => onNewFile(f)}>{f.label}</MenuItem>)}
            {onOpenSheet && <><MenuDivider /><MenuItem icon={<PnxUpload />} onClick={() => sheetRef.current?.click()}>Open Excel or CSV…</MenuItem></>}
          </MenuList></MenuPopover>
        </Menu>
      )}

      {/* Tools are the desktop's: on the web this was a button that could never be pressed. */}
      {!IS_WEB && <Menu>
        <MenuTrigger disableButtonEnhancement>
          {compact ? (
            <Tooltip content="Tools" relationship="label">
              <Button
                appearance="subtle"
                shape="circular"
                icon={<PnxOptions20 />}
                className={mergeClasses(large && styles.circleLarge)}
                disabled={!available || offered.length === 0}
                aria-label="Tools"
              />
            </Tooltip>
          ) : (
            <MenuButton
              appearance="outline"
              shape="circular"
              icon={<PnxOptions20 />}
              className={mergeClasses(styles.pill, large && styles.pillLarge)}
              disabled={!available || offered.length === 0}
            >
              Tools
            </MenuButton>
          )}
        </MenuTrigger>
        <MenuPopover>
          <MenuList>
            {groups.map(([group, items], i) => (
              <div key={group}>
                {i > 0 && <MenuDivider />}
                <MenuGroup>
                  <MenuGroupHeader>{group}</MenuGroupHeader>
                  {items.map((t) => (
                    <MenuItem key={t.tool} icon={t.icon} onClick={() => onInsert(t.prompt)}>
                      {t.label}
                    </MenuItem>
                  ))}
                </MenuGroup>
              </div>
            ))}
            {(memoryOff || onToggleMemory) && (
              <>
                {groups.length > 0 && <MenuDivider />}
                <MenuItem
                  icon={<PnxMemory20 />}
                  disabled={!onToggleMemory}
                  onClick={onToggleMemory}
                  secondaryContent={memoryOff ? 'Off for this chat' : 'On'}
                >
                  Memory
                </MenuItem>
              </>
            )}
            {onOpenToolSettings && (
              <>
                <MenuDivider />
                <MenuItem icon={<PnxList20 />} onClick={onOpenToolSettings}>
                  All tools…
                </MenuItem>
              </>
            )}
          </MenuList>
        </MenuPopover>
      </Menu>}

      <div className={styles.spacer} />
      {extras && <div className={mergeClasses(styles.extras, extrasBelow && styles.extrasBelow)}>{extras}</div>}

      {/* Stop stays while a reply runs, even once a follow-up is being typed —
          it used to turn back into Send at the first keystroke, and then
          nothing on screen could stop a long generation. */}
      {running && (
        <Tooltip content="Stop" relationship="label">
          <Button
            appearance="secondary"
            shape="circular"
            icon={<PnxStopFilled20 />}
            className={mergeClasses('pnx-jelly', 'pnx-stop', styles.send, large && styles.circleLarge)}
            onClick={onStop}
            aria-label="Stop"
          />
        </Tooltip>
      )}
      {(!running || canSend) && (
        <Tooltip content="Send" relationship="label">
          <Button
            appearance="primary"
            shape="circular"
            icon={<PnxArrowUp20 />}
            className={mergeClasses('pnx-jelly', 'pnx-send', styles.send, large && styles.circleLarge)}
            disabled={!canSend}
            onClick={onSend}
            aria-label="Send message"
          />
        </Tooltip>
      )}
    </div>
  );
}
