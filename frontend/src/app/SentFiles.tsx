import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { AssetImage } from '../lib/assetUrl';
import { PICTURE } from './MadePictures';
import { FileTile } from './files/FileTiles';

const useStyles = makeStyles({
  row: { display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', gap: tokens.spacingHorizontalS, marginTop: `calc(-1 * ${tokens.spacingVerticalM})` },
  /* On the side the person's words stand on: on the other it read as a picture in Primnox's reply. */
  alone: { marginTop: 0, justifyContent: 'flex-end' },
  /* A picture is shown as itself; anything else as a small picture of what is in it, with its name. */
  picture: {
    display: 'block',
    maxWidth: 'min(100%, 380px)',
    padding: 0,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    borderRadius: tokens.borderRadiusXLarge,
    overflow: 'hidden',
    backgroundColor: tokens.colorNeutralBackground1,
    cursor: 'pointer',
    /* All of it: cut to a strip 120 px high, a screenshot was its middle and nothing in it could be read. */
    '& img': { display: 'block', width: 'auto', height: 'auto', minWidth: '48px', maxWidth: '100%', maxHeight: '240px' },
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
