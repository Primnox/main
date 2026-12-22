import { useEffect, useRef } from 'react';
import { Text, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { IS_WEB } from '../lib/platform';
import type { MyCommand } from './myCommands';
import { PnxAdd, PnxDocumentSearch, PnxLightbulb, PnxList, PnxMemory, PnxSearch, PnxTextLines, PnxWand } from '@primnox/ui';

export interface SlashCommand {
  id: string;
  label: string;
  description: string;
  icon: React.ReactElement;
  /* Text inserted into the composer in place of the "/" trigger. Omitted
   * for commands that trigger an action instead (Find opens search). */
  template?: string;
}

const ALL_COMMANDS: SlashCommand[] = [
  { id: 'explain', label: 'Explain', description: 'Explain this in detail', icon: <PnxLightbulb fontSize={18} />, template: 'Explain this in detail: ' },
  { id: 'summarize', label: 'Summarize', description: 'Make a concise summary', icon: <PnxList fontSize={18} />, template: 'Summarize: ' },
  { id: 'improve', label: 'Improve', description: 'Rewrite and improve', icon: <PnxWand fontSize={18} />, template: 'Rewrite and improve: ' },
  { id: 'find', label: 'Find', description: 'Search my files and chats', icon: <PnxSearch fontSize={18} /> },
  { id: 'research', label: 'Research', description: 'A thorough report with sources', icon: <PnxDocumentSearch fontSize={18} />, template: 'Research thoroughly and give me a report with sources on: ' },
  { id: 'remember', label: 'Remember', description: 'Save to memory', icon: <PnxMemory fontSize={18} />, template: 'Remember this: ' },
];
/** There is no memory on the web, so nothing would be remembered. */
export const SLASH_COMMANDS = IS_WEB ? ALL_COMMANDS.filter((c) => c.id !== 'remember') : ALL_COMMANDS;

/** Names the person can't take for a command of their own. */
export const BUILT_IN_NAMES = [...ALL_COMMANDS.map((c) => c.id), 'new-command'];
export const NEW_COMMAND = 'new-command';

/** What "/" offers: ours, then the person's own, then making one. */
export function commandsWith(mine: MyCommand[]): SlashCommand[] {
  return [
    ...SLASH_COMMANDS,
    ...mine.map((c) => ({
      id: `mine-${c.name}`,
      label: c.name,
      description: c.text.replace(/\s+/g, ' ').trim(),
      icon: <PnxTextLines fontSize={18} />,
      template: c.text,
    })),
    { id: NEW_COMMAND, label: 'New command', description: 'Save words you write often', icon: <PnxAdd fontSize={18} /> },
  ];
}

export const matching = (commands: SlashCommand[], filter: string) => {
  const q = filter.trim().toLowerCase();
  return q ? commands.filter((c) => c.label.toLowerCase().includes(q)) : commands;
};

const useStyles = makeStyles({
  root: {
    position: 'absolute',
    bottom: '100%',
    left: 0,
    right: 0,
    marginBottom: tokens.spacingVerticalS,
    backgroundColor: tokens.colorNeutralBackground1,
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    borderRadius: tokens.borderRadiusXLarge,
    boxShadow: tokens.shadow16,
    padding: '6px',
    maxHeight: 'min(46vh, 380px)',
    overflowY: 'auto',
    display: 'flex',
    flexDirection: 'column',
    zIndex: 10,
  },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    textAlign: 'left',
    color: tokens.colorNeutralForeground1,
  },
  rowActive: { backgroundColor: tokens.colorNeutralBackground1Hover },
  desc: { color: tokens.colorNeutralForeground3, marginLeft: 'auto', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  // On the raised row the quiet grey is 4.15 to 1, too faint to read for many; the next one up is over 7.
  descActive: { color: tokens.colorNeutralForeground2 },
  label: { flex: 'none' },
});

/* Opens when the composer's draft is exactly "/" plus a filter fragment —
 * see ChatView. Arrow keys move `active`, Enter/click selects; the parent
 * owns the draft text and closes this on selection or Escape.
 */
export function CommandPalette({
  id,
  filter,
  onSelect,
  onActiveIndexChange,
  activeIndex,
  commands = SLASH_COMMANDS,
}: {
  commands?: SlashCommand[];
  /** The listbox id the composer points at with aria-controls. */
  id?: string;
  filter: string;
  onSelect: (command: SlashCommand) => void;
  activeIndex: number;
  onActiveIndexChange: (index: number) => void;
}) {
  const styles = useStyles();
  const matches = matching(commands, filter);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (activeIndex >= matches.length) onActiveIndexChange(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter, matches.length]);
  // A long list scrolls with the arrow keys: focus never enters it to do that itself.
  useEffect(() => {
    list.current?.children[activeIndex]?.scrollIntoView?.({ block: 'nearest' });
  }, [activeIndex]);

  if (matches.length === 0) return null;

  return (
    <div ref={list} className={styles.root} id={id} role="listbox" aria-label="Commands">
      {matches.map((c, i) => (
        <button
          key={c.id}
          id={id ? `${id}-${c.id}` : undefined}
          type="button"
          role="option"
          aria-selected={i === activeIndex}
          // Focus stays in the composer; the list is navigated from there.
          tabIndex={-1}
          className={mergeClasses(styles.row, i === activeIndex && styles.rowActive)}
          onMouseEnter={() => onActiveIndexChange(i)}
          onClick={() => onSelect(c)}
        >
          {c.icon}
          <Text weight="semibold" className={styles.label}>{c.label}</Text>
          <Text size={200} className={mergeClasses(styles.desc, i === activeIndex && styles.descActive)}>
            {c.description}
          </Text>
        </button>
      ))}
    </div>
  );
}
