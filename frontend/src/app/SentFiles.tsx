import { makeStyles, tokens } from '@fluentui/react-components';
import { AssetImage } from '../lib/assetUrl';
import { fileIcon } from './fileIcons';

const PICTURE = /\.(png|jpe?g|gif|webp|avif|bmp)$/i;

const useStyles = makeStyles({
  row: { display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', alignItems: 'flex-end', gap: tokens.spacingHorizontalS, marginTop: `calc(-1 * ${tokens.spacingVerticalM})` },
  /* A picture is shown as itself; anything else by its icon and name. */
  picture: {
    display: 'block',
    padding: 0,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    borderRadius: tokens.borderRadiusXLarge,
    overflow: 'hidden',
    backgroundColor: tokens.colorNeutralBackground1,
    cursor: 'pointer',
    '& img': { display: 'block', height: '120px', minWidth: '80px', maxWidth: '240px', objectFit: 'cover' },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
  },
  file: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    maxWidth: 'min(280px, 100%)',
    minHeight: '40px',
    padding: `0 ${tokens.spacingHorizontalM}`,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    color: tokens.colorNeutralForeground1,
    fontSize: tokens.fontSizeBase200,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
  },
  name: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
});

/** What a file looks like at a glance: a picture is itself once it is stored. */
export function FileFace({ id, name, size }: { id: string | null; name: string; size: number }) {
  const box = { width: size, height: size, borderRadius: 4, objectFit: 'cover' as const, flex: 'none' };
  return id && PICTURE.test(name) ? (
    <AssetImage assetId={id} alt="" aria-hidden="true" style={box} />
  ) : (
    <img src={fileIcon('', name)} alt="" aria-hidden="true" style={{ ...box, objectFit: 'contain' }} />
  );
}

/** The files a message was sent with, under your words: a message that asked about a
 *  picture used to stand there with no picture. */
export function SentFiles({ files, onOpen }: { files: { id: string; name: string; kind: string }[]; onOpen: (id: string, name: string) => void }) {
  const s = useStyles();
  return (
    <div className={s.row} role="group" aria-label="Files you sent">
      {files.map((f) =>
        PICTURE.test(f.name) ? (
          <button key={f.id} type="button" className={s.picture} aria-label={`Open ${f.name}`} onClick={() => onOpen(f.id, f.name)}>
            <AssetImage assetId={f.id} alt="" loading="lazy" />
          </button>
        ) : (
          <button key={f.id} type="button" className={s.file} aria-label={`Open ${f.name}`} title={f.name} onClick={() => onOpen(f.id, f.name)}>
            <FileFace id={f.id} name={f.name} size={18} />
            <span className={s.name}>{f.name}</span>
          </button>
        ),
      )}
    </div>
  );
}
