import { useEffect, useState } from 'react';
import { Button, Caption1, Input, ToggleButton, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxAdd, PnxArrowDown, PnxArrowUp, PnxCopy, PnxDelete, PnxDismiss, PnxExpand, PnxMinus, PnxPaintbrush, PnxSend, PnxTextT, PnxUndo, type PickedElement } from '@primnox/ui';
import type { Can, ElementChange } from '../../lib/elementEdit';

const useStyles = makeStyles({
  root: {
    display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, flex: 'none', margin: '0 8px 8px', padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}`,
    borderRadius: '16px', border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))', backgroundColor: tokens.colorNeutralBackground1, backgroundImage: 'var(--pnx-glass)', boxShadow: 'var(--pnx-lit)',
    maxHeight: '46vh', overflowY: 'auto',
  },
  row: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '2px' },
  what: { flex: '1 1 90px', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: tokens.fontWeightSemibold },
  quiet: { color: tokens.colorNeutralForeground3, flex: '1 1 160px' },
  note: { color: tokens.colorNeutralForeground3 },
  words: { flex: '1 1 180px', minWidth: 0 },
  gap: { width: '10px' },
  ask: { flex: 1, minWidth: 0 },
  swatch: {
    position: 'relative', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', width: '32px', height: '32px', borderRadius: '8px', cursor: 'pointer', fontSize: '16px',
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover },
    ':focus-within': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
    '@media (pointer: coarse)': { width: '40px', height: '40px' },
  },
  // The colour it has now, under the sign for what it colours.
  under: { position: 'absolute', left: '7px', right: '7px', bottom: '3px', height: '4px', borderRadius: '2px', boxShadow: `0 0 0 1px ${tokens.colorNeutralStroke1}` },
  input: { position: 'absolute', inset: 0, width: '100%', height: '100%', opacity: 0, cursor: 'pointer', padding: 0, border: 'none' },
  bold: { minWidth: '32px', fontWeight: 700 },
});

/** rgb(1, 2, 3) as #010203; see-through is white, which is what is under a page. */
export function asHex(css: string): string {
  const n = css.match(/[\d.]+/g)?.map(Number) ?? [];
  if (n.length < 3 || n[3] === 0) return '#ffffff';
  return `#${n.slice(0, 3).map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('')}`;
}

const NAMES: Record<string, string> = {
  a: 'Link', button: 'Button', p: 'Text', span: 'Text', h1: 'Heading', h2: 'Heading', h3: 'Heading', h4: 'Heading', img: 'Picture', svg: 'Picture', input: 'Field', textarea: 'Field', select: 'List', li: 'List item', ul: 'List', ol: 'List',
  table: 'Table', tr: 'Table row', td: 'Table cell', th: 'Table cell', nav: 'Menu', header: 'Top of the page', footer: 'Foot of the page', body: 'The whole page', label: 'Label', canvas: 'Drawing',
};
/** What was chosen, as a person would call it. */
export const nameOf = (t: PickedElement) => {
  const name = NAMES[t.tag] ?? 'Section';
  const words = t.text.replace(/\s+/g, ' ').trim();
  return words && t.tag !== 'body' ? `${name}: “${words.length > 40 ? `${words.slice(0, 39)}…` : words}”` : name;
};

/** One part of a page, changed by hand or in words. */
export function ArtifactPoint({ target, can, changes, busy, onChange, onUp, onUndo, onSave, onDiscard, onClose, onAsk }: {
  target: PickedElement | null;
  /** What can be done to it by hand; null when a script drew it, or this is an older version. */
  can: Can | null;
  /** How many changes are waiting to be saved. */
  changes: number;
  busy: boolean;
  onChange: (change: ElementChange) => void;
  onUp: () => void;
  onUndo: () => void;
  onSave: () => void;
  onDiscard: () => void;
  onClose: () => void;
  onAsk?: (what: string) => void;
}) {
  const s = useStyles();
  const [ask, setAsk] = useState('');
  const [words, setWords] = useState('');
  const [hasWords, setHasWords] = useState(false);
  const [look, setLook] = useState({ color: '#000000', background: '#ffffff', size: 16, bold: false });
  // A new part: start from how that one is.
  useEffect(() => {
    if (!target) return;
    setWords(can?.text ?? '');
    setHasWords(!!can?.text); // emptied while typing, it is still there to type in
    if (target.look) setLook({ color: asHex(target.look.color), background: asHex(target.look.background), size: target.look.size, bold: target.look.weight >= 600 });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `can` follows each edit; the box must not be refilled by its own typing
  }, [target]);

  const style = (change: Record<string, string>) => onChange({ style: change });
  const size = (by: number) => {
    const next = Math.max(8, Math.min(160, Math.round(look.size * by)));
    setLook((l) => ({ ...l, size: next }));
    style({ 'font-size': `${next}px` });
  };
  const swatch = (label: string, icon: JSX.Element, value: string, set: (v: string) => void) => (
    <Tooltip content={label} relationship="description">
      <label className={s.swatch}>
        {icon}
        <span aria-hidden="true" className={s.under} style={{ backgroundColor: value }} />
        <input type="color" className={s.input} value={value} aria-label={label} onChange={(e) => set(e.target.value)} />
      </label>
    </Tooltip>
  );
  return (
    <section className={mergeClasses('pnx-flow', s.root)} aria-label="Change part of the page">
      <div className={s.row}>
        <Caption1 className={target ? s.what : s.quiet} role="status">{target ? nameOf(target) : changes ? 'Choose another part, or save.' : 'Choose any part of the page to change it.'}</Caption1>
        {target?.up && (
          <Tooltip content="Choose the larger part around it" relationship="label"><Button size="small" appearance="subtle" icon={<PnxExpand />} onClick={onUp} /></Tooltip>
        )}
        {changes > 0 && (
          <>
            <Tooltip content="Undo the last change" relationship="label"><Button size="small" appearance="subtle" icon={<PnxUndo />} disabled={busy} onClick={onUndo} /></Tooltip>
            <Button size="small" appearance="subtle" disabled={busy} onClick={onDiscard}>Discard</Button>
            <Button size="small" appearance="primary" disabled={busy} aria-label="Save as new version" onClick={onSave}>{busy ? 'Saving…' : 'Save'}</Button>
          </>
        )}
        <Tooltip content="Stop choosing" relationship="label"><Button size="small" appearance="subtle" icon={<PnxDismiss />} onClick={onClose} /></Tooltip>
      </div>

      {target && can && (
        <div className={s.row} role="toolbar" aria-label="Change it yourself">
          {hasWords && (
            <>
              <Input size="small" className={s.words} value={words} aria-label="Its words" onChange={(_, d) => { setWords(d.value); onChange({ text: d.value }); }} />
              <span className={s.gap} />
            </>
          )}
          <Tooltip content="Smaller" relationship="label"><Button size="small" appearance="subtle" icon={<PnxMinus />} onClick={() => size(1 / 1.15)} /></Tooltip>
          <Tooltip content="Larger" relationship="label"><Button size="small" appearance="subtle" icon={<PnxAdd />} onClick={() => size(1.15)} /></Tooltip>
          <Tooltip content="Bold" relationship="label">
            <ToggleButton size="small" appearance="subtle" className={s.bold} checked={look.bold} onClick={() => { setLook((l) => ({ ...l, bold: !l.bold })); style({ 'font-weight': look.bold ? '400' : '700' }); }}>B</ToggleButton>
          </Tooltip>
          {swatch('Text colour', <PnxTextT />, look.color, (v) => { setLook((l) => ({ ...l, color: v })); style({ color: v }); })}
          {/* `background` whole: a gradient left underneath would still be what shows. */}
          {swatch('Fill colour', <PnxPaintbrush />, look.background, (v) => { setLook((l) => ({ ...l, background: v })); style({ background: v }); })}
          <span className={s.gap} />
          <Tooltip content="Move it up" relationship="label"><Button size="small" appearance="subtle" icon={<PnxArrowUp />} disabledFocusable={!can.move[0]} onClick={() => onChange({ move: -1 })} /></Tooltip>
          <Tooltip content="Move it down" relationship="label"><Button size="small" appearance="subtle" icon={<PnxArrowDown />} disabledFocusable={!can.move[1]} onClick={() => onChange({ move: 1 })} /></Tooltip>
          <Tooltip content="Make a copy of it" relationship="label"><Button size="small" appearance="subtle" icon={<PnxCopy />} disabledFocusable={!can.copy} onClick={() => onChange({ copy: true })} /></Tooltip>
          <Tooltip content="Remove it" relationship="label"><Button size="small" appearance="subtle" icon={<PnxDelete />} disabledFocusable={!can.remove} onClick={() => onChange({ remove: true })} /></Tooltip>
        </div>
      )}
      {target && !can && <Caption1 className={s.note}>{onAsk ? 'The page’s own code draws this part, so it can’t be changed by hand. Say what should change and Primnox will do it.' : 'The page’s own code draws this part, so it can’t be changed by hand here.'}</Caption1>}

      {target && onAsk && (
        <form
          className={s.row}
          onSubmit={(e) => {
            e.preventDefault();
            if (!ask.trim()) return;
            onAsk(ask.trim());
            setAsk('');
          }}
        >
          <Input size="small" className={s.ask} placeholder="Or say what should change here…" value={ask} onChange={(_, d) => setAsk(d.value)} aria-label="What should change in the chosen part" />
          <Button size="small" appearance={ask.trim() ? 'primary' : 'subtle'} type="submit" icon={<PnxSend />} disabled={!ask.trim()} aria-label="Send change" />
        </form>
      )}
    </section>
  );
}
