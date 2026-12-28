/* The files that go with a message, each as a small picture of what is in it, its name and its size: in the box before it
 * is sent and under your words after. They were an icon and half a name, and in Code the name alone, so of two
 * screenshots nobody could say which was which. */
import { useEffect, useRef } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner, PnxDismiss12, PnxWarning } from '@primnox/ui';
import { FilePicture } from './FilePicture';
import { fileItem } from './shelfItems';

export type TileFile = {
  /** What it is told apart by before the service has named it. */
  localId?: string;
  id: string | null;
  name: string;
  kind?: string;
  bytes?: number;
  status?: 'uploading' | 'ready' | 'failed';
  error?: string;
};

const W = 136;
const H = 84;

const useStyles = makeStyles({
  // One row, scrolled sideways: nine of them in two pushed the place you type in off the screen.
  row: { display: 'flex', alignItems: 'stretch', gap: tokens.spacingHorizontalS, minWidth: 0, maxWidth: '100%', overflowX: 'auto', scrollbarWidth: 'thin', padding: '2px 2px 6px' },
  tile: {
    position: 'relative',
    display: 'flex',
    width: `${W}px`,
    flex: 'none',
    borderRadius: tokens.borderRadiusLarge,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    backgroundColor: tokens.colorNeutralBackground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  failed: { border: `1px solid ${tokens.colorPaletteRedBorder2}` },
  open: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'stretch',
    width: '100%',
    minWidth: 0,
    padding: 0,
    border: 'none',
    borderRadius: 'inherit',
    overflow: 'hidden',
    backgroundColor: 'transparent',
    color: tokens.colorNeutralForeground1,
    fontFamily: 'inherit',
    textAlign: 'start',
    cursor: 'pointer',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
    '&[aria-disabled="true"]': { cursor: 'default' },
  },
  picture: { position: 'relative', display: 'block', flex: 'none', height: `${H}px`, overflow: 'hidden' },
  over: { position: 'absolute', inset: 0, zIndex: 4, display: 'grid', placeItems: 'center', backgroundColor: 'rgb(12 12 20 / 0.45)', color: '#fff', fontSize: '20px' },
  words: { display: 'flex', flexDirection: 'column', gap: '1px', padding: '6px 8px 7px' },
  // Two lines: screenshots are told apart by the end of their names.
  name: { display: '-webkit-box', WebkitBoxOrient: 'vertical', WebkitLineClamp: 2, overflow: 'hidden', overflowWrap: 'anywhere', fontSize: tokens.fontSizeBase200, lineHeight: '15px', fontWeight: tokens.fontWeightMedium },
  about: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: tokens.fontSizeBase100, lineHeight: '14px', color: tokens.colorNeutralForeground3 },
  aboutFailed: { color: tokens.colorPaletteRedForeground1 },
  remove: {
    position: 'absolute',
    zIndex: 5,
    top: '4px',
    right: '4px',
    display: 'grid',
    placeItems: 'center',
    width: '24px',
    height: '24px',
    padding: 0,
    border: 'none',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: 'rgb(12 12 20 / 0.72)',
    color: '#fff',
    cursor: 'pointer',
    ':hover': { backgroundColor: 'rgb(12 12 20 / 0.92)' },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '1px' },
  },
});

export function FileTile({ file, onOpen, onRemove }: { file: TileFile; onOpen?: (id: string, name: string) => void; onRemove?: (from: HTMLElement) => void }) {
  const s = useStyles();
  const { id, name, status = 'ready', error } = file;
  const item = fileItem({ id: id ?? file.localId ?? name, name, kind: file.kind ?? '', bytes: file.bytes });
  const failed = status === 'failed';
  const opens = !!id && status === 'ready' && !!onOpen;
  return (
    <div
      className={mergeClasses(s.tile, failed && s.failed)}
      onKeyDown={(e) => {
        if (!onRemove || (e.key !== 'Delete' && e.key !== 'Backspace')) return;
        e.preventDefault();
        onRemove(e.currentTarget);
      }}
    >
      <button type="button" className={s.open} title={failed ? error ?? name : name} aria-label={failed ? `${name} didn’t upload. ${error ?? ''}`.trim() : status === 'uploading' ? `${name} is uploading` : `Open ${name}`} aria-disabled={!opens} onClick={() => opens && onOpen!(id!, name)}>
        <span className={s.picture}>
          <FilePicture item={item} ready={status === 'ready' && !!id} turn={0} w={W} h={H} small />
          {status !== 'ready' && <span className={s.over}>{failed ? <PnxWarning /> : <GooSpinner size="tiny" />}</span>}
        </span>
        <span className={s.words}>
          <span className={s.name} dir="auto">{name}</span>
          <span className={mergeClasses(s.about, failed && s.aboutFailed)}>{failed ? 'Didn’t upload' : status === 'uploading' ? 'Uploading…' : item.about}</span>
        </span>
      </button>
      {onRemove && (
        <button type="button" data-remove className={s.remove} aria-label={`Remove ${name}`} title="Remove" onClick={(e) => onRemove(e.currentTarget.parentElement!)}>
          <PnxDismiss12 />
        </button>
      )}
    </div>
  );
}

/** The ones in the box, not sent yet. `onEmpty`: the last was taken off, and the keyboard needs somewhere to be. */
export function FileTiles<T extends TileFile & { localId: string }>({ files, onOpen, onRemove, onEmpty }: { files: T[]; onOpen: (id: string, name: string) => void; onRemove: (file: T) => void; onEmpty?: () => void }) {
  const s = useStyles();
  const row = useRef<HTMLDivElement>(null);
  // One just added stands at the end, which may be out of sight.
  const count = useRef(0);
  useEffect(() => {
    if (files.length > count.current && row.current) row.current.scrollLeft = row.current.scrollWidth;
    count.current = files.length;
  }, [files.length]);
  const remove = (file: T, tile: HTMLElement) => {
    const all = [...(row.current?.children ?? [])];
    const at = all.indexOf(tile);
    const next = (all[at + 1] ?? all[at - 1])?.querySelector<HTMLElement>('[data-remove]');
    onRemove(file);
    if (next) next.focus();
    else onEmpty?.();
  };
  return (
    <div ref={row} className={mergeClasses('pnx-attached', s.row)} role="group" aria-label="Attached files">
      {files.map((f) => <FileTile key={f.localId} file={f} onOpen={onOpen} onRemove={(tile) => remove(f, tile)} />)}
    </div>
  );
}
