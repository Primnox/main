/* The files open beside a chat, along the top of the panel: one tab each, and + for another. */
import { useEffect, useId, useRef, useState } from 'react';
import {
  Button, Input, Menu, MenuDivider, MenuGroup, MenuGroupHeader, MenuItem, MenuList, MenuPopover, MenuTrigger, Tooltip, makeStyles, mergeClasses, tokens,
} from '@fluentui/react-components';
import { PnxAdd, PnxCopy, PnxDelete, PnxDismiss, PnxEdit, PnxMore, PnxPin, PnxPinFilled, PnxUpload } from '@primnox/ui';
import { kindColor, kindIcon } from '../artifactMeta';
import { NEW_FILES, SHEET_FILES, type NewFile } from './newFiles';
import { isComposing } from '../../lib/keys';

export type TabFile = { id: string; title: string; kind: string; language?: string | null };

const useStyles = makeStyles({
  strip: { flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', gap: '2px', overflowX: 'auto', scrollbarWidth: 'none' },
  tab: {
    flex: 'none', display: 'flex', alignItems: 'center', height: '34px', maxWidth: '230px', borderRadius: '8px', border: '1px solid transparent',
    color: tokens.colorNeutralForeground2, transition: 'background-color 120ms ease-out, color 120ms ease-out',
    '@media (hover: hover)': { ':hover': { backgroundColor: 'color-mix(in srgb, currentColor 6%, transparent)' } },
  },
  on: { backgroundColor: 'color-mix(in srgb, currentColor 9%, transparent)', border: `1px solid ${tokens.colorNeutralStroke2}`, color: tokens.colorNeutralForeground1 },
  open: {
    minWidth: 0, flex: 1, display: 'flex', alignItems: 'center', gap: '8px', height: '100%', padding: '0 10px', border: 'none', backgroundColor: 'transparent', borderRadius: '8px',
    color: 'inherit', font: 'inherit', fontSize: tokens.fontSizeBase300, cursor: 'pointer',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  icon: { display: 'grid', flex: 'none', fontSize: '17px' },
  name: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  small: { minWidth: '24px', width: '24px', height: '24px', padding: 0 },
  last: { marginInlineEnd: '4px' },
  rename: { width: '150px', marginInline: '4px' },
});

export function TabStrip({ tabs, active, others, pinned, busy, onOpen, onClose, onNew, onFile, onRename, onDuplicate, onPin, onDelete }: {
  tabs: TabFile[];
  active: string;
  /** What this chat has made that isn't open. */
  others: TabFile[];
  pinned: boolean;
  busy: boolean;
  onOpen?: (id: string) => void;
  onClose: (id: string) => void;
  onNew?: (file: NewFile) => void;
  /** Opens a spreadsheet from the computer as a sheet. */
  onFile?: (f: File) => void;
  onRename: (title: string) => void;
  onDuplicate: () => void;
  onPin: () => void;
  onDelete: () => void;
}) {
  const s = useStyles();
  const own = useId();
  const tabId = (id: string) => `${own}tab-${id}`;
  const strip = useRef<HTMLDivElement>(null);
  const chooser = useRef<HTMLInputElement>(null);
  const [name, setName] = useState<string | null>(null);
  useEffect(() => {
    setName(null);
    // Only this row: scrollIntoView moves everything around it too, and on a phone the whole
    // panel slid 14 px off the screen.
    const row = strip.current;
    const on = row?.querySelector('[aria-selected="true"]')?.parentElement;
    if (!row || !on) return;
    const [r, t] = [row.getBoundingClientRect(), on.getBoundingClientRect()];
    if (t.left < r.left) row.scrollLeft -= r.left - t.left;
    else if (t.right > r.right) row.scrollLeft += t.right - r.right;
  }, [active, tabs.length]);
  const save = () => {
    if (name !== null) onRename(name.trim());
    setName(null);
  };
  return (
    <div className={s.strip} ref={strip}>
      {/* A tab list may hold only tabs, and the open one has its own menu and × beside it. So the list is this
          empty box, and names its tabs: a screen reader counts "1 of 3" and not five. */}
      <div role="tablist" aria-label="Open files" aria-owns={tabs.filter((t) => t.id !== active || name === null).map((t) => tabId(t.id)).join(' ') || undefined} />
      <div
        style={{ display: 'contents' }}
        onKeyDown={(e) => {
          const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
          if (!step || (e.target as HTMLElement).getAttribute('role') !== 'tab' || !onOpen) return;
          e.preventDefault();
          const next = tabs[(tabs.findIndex((t) => t.id === active) + step + tabs.length) % tabs.length]!;
          onOpen(next.id);
          strip.current?.querySelector<HTMLElement>(`[data-tab="${next.id}"]`)?.focus();
        }}
      >
        {tabs.map((t) => {
          const on = t.id === active;
          return (
            <div key={t.id} className={mergeClasses(s.tab, on && s.on)} onAuxClick={(e) => e.button === 1 && onClose(t.id)}>
              {on && name !== null ? (
                <Input
                  size="small" autoFocus className={s.rename} aria-label="Artifact name" value={name} maxLength={120}
                  onChange={(_, d) => setName(d.value)} onBlur={save}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !isComposing(e)) { e.preventDefault(); save(); }
                    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); setName(null); }
                  }}
                />
              ) : (
                <button type="button" role="tab" id={tabId(t.id)} data-tab={t.id} aria-selected={on} tabIndex={on ? 0 : -1} className={s.open} title={on ? `${t.title}. Double-click to rename` : t.title} onClick={() => !on && onOpen?.(t.id)} onDoubleClick={() => on && setName(t.title)}>
                  <span className={s.icon} style={{ color: kindColor(t.kind) }} aria-hidden="true">{kindIcon(t.kind)}</span>
                  <span className={s.name}>{t.title}</span>
                </button>
              )}
              {on && name === null && (
                <>
                  <Menu positioning="below-start">
                    <MenuTrigger disableButtonEnhancement>
                      <Button appearance="transparent" size="small" className={s.small} icon={<PnxMore />} aria-label={`Options for ${t.title}`} />
                    </MenuTrigger>
                    <MenuPopover><MenuList>
                      <MenuItem icon={<PnxEdit />} disabled={busy} onClick={() => setName(t.title)}>Rename</MenuItem>
                      <MenuItem icon={<PnxCopy />} disabled={busy} onClick={onDuplicate}>Duplicate</MenuItem>
                      <MenuItem icon={pinned ? <PnxPinFilled /> : <PnxPin />} onClick={onPin}>{pinned ? 'Unpin from the sidebar' : 'Pin to the sidebar'}</MenuItem>
                      <MenuDivider />
                      <MenuItem icon={<PnxDelete />} disabled={busy} onClick={onDelete}>Delete</MenuItem>
                    </MenuList></MenuPopover>
                  </Menu>
                  {tabs.length > 1 && <Button appearance="transparent" size="small" className={mergeClasses(s.small, s.last)} icon={<PnxDismiss />} aria-label={`Close ${t.title}`} onClick={() => onClose(t.id)} />}
                </>
              )}
            </div>
          );
        })}
      </div>
      {onOpen && (onNew || others.length > 0) && (
        <Menu positioning="below-start">
          <MenuTrigger disableButtonEnhancement>
            <Tooltip content="Open or make a file" relationship="label">
              <Button appearance="subtle" icon={<PnxAdd />} aria-label="Open or make a file" style={{ flex: 'none' }} />
            </Tooltip>
          </MenuTrigger>
          <MenuPopover><MenuList style={{ maxHeight: '60vh', overflowY: 'auto' }}>
            {others.length > 0 && (
              <MenuGroup>
                <MenuGroupHeader>In this chat</MenuGroupHeader>
                {others.map((o) => <MenuItem key={o.id} icon={<span style={{ color: kindColor(o.kind) }}>{kindIcon(o.kind)}</span>} onClick={() => onOpen(o.id)}>{o.title}</MenuItem>)}
              </MenuGroup>
            )}
            {others.length > 0 && onNew && <MenuDivider />}
            {onNew && (
              <MenuGroup>
                <MenuGroupHeader>New</MenuGroupHeader>
                {NEW_FILES.map((f) => <MenuItem key={f.label} icon={<span style={{ color: kindColor(f.look) }}>{f.icon}</span>} onClick={() => onNew(f)}>{f.label}</MenuItem>)}
              </MenuGroup>
            )}
            {onFile && <><MenuDivider /><MenuItem icon={<PnxUpload />} onClick={() => chooser.current?.click()}>Open Excel or CSV…</MenuItem></>}
          </MenuList></MenuPopover>
        </Menu>
      )}
      {onFile && <input ref={chooser} type="file" accept={SHEET_FILES} hidden aria-label="Open a spreadsheet" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) onFile(f); }} />}
    </div>
  );
}
