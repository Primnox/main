import { Button, Menu, MenuItem, MenuList, MenuPopover, MenuTrigger, Text, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxChat, PnxMore, PnxPinFilled, PnxPinOff } from '@primnox/ui';
import type { ArtifactRow } from '../lib/crs';
import { ACCENT, kindIcon, kindLabel } from './artifactMeta';
import { setPinned, usePins } from './data/pinnedArtifacts';
import { OverflowText } from './OverflowTooltip';
import { failed } from '../lib/notice';

const useStyles = makeStyles({
  label: {
    display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS,
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalMNudge} ${tokens.spacingVerticalXS}`,
    fontSize: tokens.fontSizeBase300, color: tokens.colorNeutralForeground3,
  },
  list: { margin: 0, padding: 0, listStyleType: 'none' },
  row: {
    position: 'relative', display: 'flex', alignItems: 'center', minHeight: '34px', borderRadius: tokens.borderRadiusLarge,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    '& .pin-more': { opacity: 0 },
    ':hover .pin-more, :focus-within .pin-more': { opacity: 1 },
    '@media (hover: none)': { '& .pin-more': { opacity: 1 } },
  },
  on: { backgroundColor: tokens.colorNeutralBackground1Selected, ':hover': { backgroundColor: tokens.colorNeutralBackground1Selected } },
  open: {
    flex: 1, minWidth: 0, alignSelf: 'stretch', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalMNudge,
    padding: `0 0 0 ${tokens.spacingHorizontalMNudge}`, border: 'none', background: 'none', cursor: 'pointer', textAlign: 'left',
    color: tokens.colorNeutralForeground1, font: 'inherit', fontSize: tokens.fontSizeBase300, borderRadius: tokens.borderRadiusLarge,
  },
  icon: { display: 'grid', flex: 'none', fontSize: '16px', color: ACCENT },
  name: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  more: { flex: 'none' },
});

/** Artifacts pinned to the sidebar: each opens on its own, filling the window, like an app. */
export function PinnedArtifacts({ activeId, onOpen, onOpenChat }: { activeId: string | null; onOpen: (id: string) => void; onOpenChat: (a: ArtifactRow) => void }) {
  const s = useStyles();
  const pins = usePins();
  if (!pins.length) return null;
  return (
    <section aria-label="Pinned artifacts">
      <Text className={s.label}><PnxPinFilled fontSize={10} /> Your artifacts</Text>
      <ul className={s.list}>
        {pins.map((a) => (
          <li key={a.id} className={mergeClasses(s.row, activeId === a.id && s.on)}>
            <button type="button" className={s.open} aria-current={activeId === a.id ? 'page' : undefined} aria-label={`${a.title}, ${kindLabel(a.kind, a.language)}`} onClick={() => onOpen(a.id)}>
              <span className={s.icon} aria-hidden="true">{kindIcon(a.kind)}</span>
              <OverflowText className={s.name} text={a.title} positioning={{ position: 'after', offset: { mainAxis: 22 } }} />
            </button>
            <Menu>
              <MenuTrigger disableButtonEnhancement>
                <Button appearance="subtle" size="small" icon={<PnxMore />} className={mergeClasses('pin-more', s.more)} aria-label={`Options for ${a.title}`} />
              </MenuTrigger>
              <MenuPopover>
                <MenuList>
                  <MenuItem icon={<PnxChat />} onClick={() => onOpenChat(a)}>Open in its chat</MenuItem>
                  <MenuItem icon={<PnxPinOff />} onClick={() => void setPinned(a, false).catch(failed('Could not unpin that artifact.'))}>Unpin</MenuItem>
                </MenuList>
              </MenuPopover>
            </Menu>
          </li>
        ))}
      </ul>
    </section>
  );
}
