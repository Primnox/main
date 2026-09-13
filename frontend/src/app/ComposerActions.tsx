import {
  Button,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Tooltip,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import {
  AddRegular,
  ArrowUpRegular,
  ChevronDownRegular,
  CodeRegular,
  DataBarVerticalRegular,
  GlobeRegular,
  OptionsRegular,
} from '@fluentui/react-icons';
import { SLASH_COMMANDS, type SlashCommand } from './CommandPalette';

const useStyles = makeStyles({
  row: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS },
  spacer: { flex: 1 },
  pill: { borderRadius: tokens.borderRadiusCircular },
});

/* The pill row from the reference composer. Every control here does something
 * real: the prompt pills seed the composer the same way the suggestion cards
 * and slash commands do, Search opens the Ctrl+K overlay, and Tools is the
 * same SLASH_COMMANDS list the "/" palette drives — one source, two ways in.
 *
 * The reference also shows a microphone. There is no speech capture in this
 * app, and a mic button that does nothing is worse than no mic button, so it
 * is deliberately absent rather than decorative.
 */
export function ComposerActions({
  disabled,
  canSend,
  onSeed,
  onOpenSearch,
  onRunCommand,
  onSend,
}: {
  disabled?: boolean;
  canSend: boolean;
  onSeed: (prompt: string) => void;
  onOpenSearch: () => void;
  onRunCommand: (command: SlashCommand) => void;
  onSend: () => void;
}) {
  const styles = useStyles();

  return (
    <div className={styles.row}>
      {/* Disabled rather than inert-but-clickable: lib/crs.ts has no upload
          endpoint, so the control says so instead of swallowing a file. */}
      <Tooltip content="Attachments aren't available yet" relationship="label">
        <Button appearance="subtle" shape="circular" icon={<AddRegular />} disabled aria-label="Attach a file" />
      </Tooltip>

      <Button
        appearance="outline"
        shape="circular"
        size="small"
        icon={<GlobeRegular />}
        className={styles.pill}
        onClick={onOpenSearch}
      >
        Search
      </Button>

      <Menu>
        <MenuTrigger disableButtonEnhancement>
          <Button
            appearance="outline"
            shape="circular"
            size="small"
            icon={<OptionsRegular />}
            className={styles.pill}
            disabled={disabled}
          >
            Tools
            <ChevronDownRegular fontSize={12} style={{ marginLeft: tokens.spacingHorizontalXXS }} />
          </Button>
        </MenuTrigger>
        <MenuPopover>
          <MenuList>
            {SLASH_COMMANDS.map((c) => (
              <MenuItem key={c.id} icon={c.icon} onClick={() => onRunCommand(c)}>
                {c.label}
              </MenuItem>
            ))}
          </MenuList>
        </MenuPopover>
      </Menu>

      <Button
        appearance="outline"
        shape="circular"
        size="small"
        icon={<CodeRegular />}
        className={styles.pill}
        disabled={disabled}
        onClick={() => onSeed('Write code that ')}
      >
        Code
      </Button>

      <Button
        appearance="outline"
        shape="circular"
        size="small"
        icon={<DataBarVerticalRegular />}
        className={styles.pill}
        disabled={disabled}
        onClick={() => onSeed('Analyze this and explain what stands out: ')}
      >
        Analyze
      </Button>

      <div className={styles.spacer} />

      <Tooltip content="Send" relationship="label">
        <Button
          appearance="primary"
          shape="circular"
          icon={<ArrowUpRegular />}
          disabled={!canSend}
          onClick={onSend}
          aria-label="Send message"
        />
      </Tooltip>
    </div>
  );
}
