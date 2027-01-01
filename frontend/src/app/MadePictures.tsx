/* The pictures a reply made or took: a chart, a screenshot of a window. Each was a link with its name until 2027-01-01, so what was in it
 * couldn't be seen without opening it. Whole, never cut: the edge of a screenshot is as much of it as its middle. */
import { useState } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { AssetImage } from '../lib/assetUrl';

export const PICTURE = /\.(png|jpe?g|gif|webp|avif|bmp)$/i;

const useStyles = makeStyles({
  row: { display: 'flex', flexWrap: 'wrap', alignItems: 'flex-start', gap: tokens.spacingHorizontalS, marginTop: tokens.spacingVerticalS },
  picture: {
    display: 'block',
    maxWidth: '100%',
    minWidth: '48px',
    minHeight: '48px',
    padding: 0,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    borderRadius: tokens.borderRadiusLarge,
    overflow: 'hidden',
    backgroundColor: tokens.colorNeutralBackground1,
    cursor: 'zoom-in',
    '& img': { display: 'block', width: 'auto', height: 'auto', maxWidth: '100%', maxHeight: '240px' },
    ':hover': { border: `1px solid ${tokens.colorNeutralStroke1Hover}` },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px' },
  },
  /* By itself it has the width of the reply. */
  one: { '& img': { maxHeight: '440px' } },
  /* One that can't be drawn is its name, which still opens it. */
  name: { display: 'block', padding: '12px 14px', overflowWrap: 'anywhere', color: tokens.colorNeutralForeground2, fontSize: tokens.fontSizeBase200 },
});

function Picture({ id, name, alone, onOpen }: { id: string; name: string; alone: boolean; onOpen: (id: string, name: string) => void }) {
  const s = useStyles();
  const [broken, setBroken] = useState(false);
  return (
    <button type="button" className={mergeClasses(s.picture, alone && s.one)} aria-label={`Open ${name}`} title={name} onClick={() => onOpen(id, name)}>
      {broken ? <span className={s.name}>{name}</span> : <AssetImage assetId={id} alt="" loading="lazy" onError={() => setBroken(true)} />}
    </button>
  );
}

export function MadePictures({ files, onOpen }: { files: { id: string; name: string }[]; onOpen: (id: string, name: string) => void }) {
  const s = useStyles();
  if (!files.length) return null;
  return (
    <div className={s.row} role="group" aria-label="Pictures in this reply">
      {files.map((f) => <Picture key={f.id} {...f} alone={files.length === 1} onOpen={onOpen} />)}
    </div>
  );
}
