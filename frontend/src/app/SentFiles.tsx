import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { AssetImage } from '../lib/assetUrl';
import { FileTile } from './files/FileTiles';

const PICTURE = /\.(png|jpe?g|gif|webp|avif|bmp)$/i;

const useStyles = makeStyles({
  row: { display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', gap: tokens.spacingHorizontalS, marginTop: `calc(-1 * ${tokens.spacingVerticalM})` },
  /* On the side the person's words stand on: on the other it read as a picture in Primnox's reply. */
  alone: { marginTop: 0, justifyContent: 'flex-end' },
  /* A picture is shown as itself; anything else as a small picture of what is in it, with its name. */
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
});

/** The files a message was sent with, under your words: a message that asked about a
 *  picture used to stand there with no picture. */
export function SentFiles({ files, alone = false, onOpen }: { files: { id: string; name: string; kind: string; bytes?: number }[]; /** Sent with no words: these are the message. */ alone?: boolean; onOpen: (id: string, name: string) => void }) {
  const s = useStyles();
  return (
    <div className={mergeClasses(s.row, alone && s.alone)} role="group" aria-label="Files you sent" data-jump={alone ? 'prompt' : undefined}>
      {files.map((f) =>
        PICTURE.test(f.name) ? (
          <button key={f.id} type="button" className={s.picture} aria-label={`Open ${f.name}`} title={f.name} onClick={() => onOpen(f.id, f.name)}>
            <AssetImage assetId={f.id} alt="" loading="lazy" />
          </button>
        ) : (
          <FileTile key={f.id} file={f} onOpen={onOpen} />
        ),
      )}
    </div>
  );
}
