/* Small parts of the canvas: choosing a colour, the pages menu, the timer. */
import { useEffect, useRef, useState } from 'react';
import {
  Button, Menu, MenuDivider, MenuItem, MenuItemRadio, MenuList, MenuPopover, MenuTrigger, Popover, PopoverSurface, PopoverTrigger, Tooltip, makeStyles, tokens,
} from '@fluentui/react-components';
import { PnxAdd, PnxChevronDown, PnxCopy, PnxDelete, PnxEdit, PnxTimer } from '@primnox/ui';
import { COLOURS, paint, type Theme } from '../../lib/canvas';

const useStyles = makeStyles({
  swatches: { display: 'grid', gridTemplateColumns: 'repeat(6, 28px)', gap: '6px' },
  swatch: {
    position: 'relative', width: '28px', height: '28px', borderRadius: '8px', border: `1px solid ${tokens.colorNeutralStroke1}`, cursor: 'pointer', padding: 0, color: tokens.colorNeutralForeground2, backgroundColor: 'transparent', overflow: 'hidden',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px' }, '&[aria-pressed="true"]': { outline: `2px solid ${tokens.colorBrandStroke1}`, outlineOffset: '1px' },
  },
  own: { position: 'absolute', inset: '-6px', width: '44px', height: '44px', border: 'none', padding: 0, cursor: 'pointer' },
  dot: { width: '16px', height: '16px', borderRadius: '50%', border: `1px solid ${tokens.colorNeutralStroke1}`, display: 'block', boxSizing: 'border-box' },
  times: { display: 'flex', gap: '6px' },
  clock: { fontVariantNumeric: 'tabular-nums' },
  caret: { marginInlineStart: '4px', fontSize: '12px' },
});

export function Colour({ label, now, theme, icon, ring = false, none = true, onPick }: {
  label: string;
  now: string | undefined;
  theme: Theme | null;
  icon?: JSX.Element;
  /** Shown as a ring: a line's colour, not a fill's. */
  ring?: boolean;
  none?: boolean;
  onPick: (c: string, tag?: string) => void;
}) {
  const s = useStyles();
  const [open, setOpen] = useState(false);
  const shown = paint(now, theme, 'transparent');
  const list: [string, string][] = [...(theme ? (['ink', 'soft', 'accent', 'accent2', 'bg'] as const).map((k): [string, string] => [k, theme[k]]) : [['ink', 'currentColor'] as [string, string]]), ...Object.entries(COLOURS)];
  const names: Record<string, string> = { ink: 'Text', soft: 'Quiet', accent: 'Accent', accent2: 'Light accent', bg: 'Background' };
  return (
    <Popover positioning="above" open={open} onOpenChange={(_, d) => setOpen(d.open)} trapFocus>
      <PopoverTrigger disableButtonEnhancement>
        <Button appearance="subtle" size="small" aria-label={label} title={label} icon={icon ?? <span className={s.dot} style={ring ? { borderWidth: 4, borderColor: shown === 'none' ? undefined : shown } : { background: shown === 'none' ? 'transparent' : shown }} />} />
      </PopoverTrigger>
      <PopoverSurface>
        <div className={s.swatches} role="group" aria-label={label}>
          {none && <button type="button" className={s.swatch} aria-label="None" title="None" aria-pressed={now === 'none'} onClick={() => { onPick('none'); setOpen(false); }}>×</button>}
          {list.map(([k, v]) => {
            const name = names[k] ?? k[0]!.toUpperCase() + k.slice(1);
            return <button key={k} type="button" className={s.swatch} style={{ background: v }} aria-label={name} title={name} aria-pressed={now === k} onClick={() => { onPick(k); setOpen(false); }} />;
          })}
          <span className={s.swatch} style={{ background: 'conic-gradient(#e5646a,#d6a92f,#43a860,#5b9bf0,#8e95e1,#e070a8,#e5646a)' }} title="Any colour">
            <input type="color" className={s.own} style={{ opacity: 0 }} aria-label="Any colour" value={/^#[0-9a-f]{6}$/i.test(shown) ? shown : '#8e95e1'} onChange={(e) => onPick(e.target.value, 'colour')} />
          </span>
        </div>
      </PopoverSurface>
    </Popover>
  );
}

export function PagesMenu({ pages, at, one, onGo, onAdd, onCopy, onDelete, onRename }: {
  pages: { id: string; name: string }[];
  at: number;
  /** What one is called here. */
  one: string;
  onGo: (i: number) => void;
  onAdd: () => void;
  onCopy: () => void;
  onDelete: () => void;
  onRename: () => void;
}) {
  const s = useStyles();
  return (
    <Menu positioning="below-start" checkedValues={{ page: [String(at)] }}>
      <MenuTrigger disableButtonEnhancement>
        <Button appearance="subtle" size="small">{pages[at]?.name}<PnxChevronDown className={s.caret} /></Button>
      </MenuTrigger>
      <MenuPopover><MenuList style={{ maxHeight: '50vh', overflowY: 'auto' }}>
        {pages.map((p, i) => <MenuItemRadio key={p.id} name="page" value={String(i)} onClick={() => onGo(i)}>{p.name}</MenuItemRadio>)}
        <MenuDivider />
        <MenuItem icon={<PnxAdd />} onClick={onAdd}>{`Add a ${one}`}</MenuItem>
        <MenuItem icon={<PnxEdit />} onClick={onRename}>{`Rename this ${one}`}</MenuItem>
        <MenuItem icon={<PnxCopy />} onClick={onCopy}>{`Duplicate this ${one}`}</MenuItem>
        <MenuItem icon={<PnxDelete />} disabled={pages.length < 2} onClick={onDelete}>{`Delete this ${one}`}</MenuItem>
      </MenuList></MenuPopover>
    </Menu>
  );
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
/** A quiet two-note chime: nothing to load, and nothing to fail if sound is off. */
function chime() {
  try {
    const a = new AudioContext();
    for (const [f, at] of [[660, 0], [880, 0.18]] as const) {
      const [o, g] = [a.createOscillator(), a.createGain()];
      o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, a.currentTime + at);
      g.gain.exponentialRampToValueAtTime(0.12, a.currentTime + at + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, a.currentTime + at + 0.5);
      o.connect(g).connect(a.destination);
      o.start(a.currentTime + at);
      o.stop(a.currentTime + at + 0.55);
    }
    window.setTimeout(() => void a.close(), 1200);
  } catch {
    /* No sound here. The button says it too. */
  }
}
export function Timer() {
  const s = useStyles();
  const [end, setEnd] = useState<number | null>(null);
  const [left, setLeft] = useState(0);
  const [over, setOver] = useState(false);
  const [open, setOpen] = useState(false);
  const rang = useRef(false);
  useEffect(() => {
    if (end === null) return undefined;
    const tick = () => {
      const n = Math.max(0, Math.ceil((end - Date.now()) / 1000));
      setLeft(n);
      if (!n && !rang.current) {
        rang.current = true;
        chime();
        setOver(true);
        setEnd(null);
      }
    };
    tick();
    const t = window.setInterval(tick, 250);
    return () => window.clearInterval(t);
  }, [end]);
  const start = (min: number) => {
    rang.current = false;
    setOver(false);
    setEnd(Date.now() + min * 60_000);
    setOpen(false);
  };
  return (
    <Popover open={open} onOpenChange={(_, d) => { setOpen(d.open); if (d.open) setOver(false); }} positioning="below-end" trapFocus>
      <PopoverTrigger disableButtonEnhancement>
        <Tooltip content={end ? 'Time left' : 'Timer'} relationship="label">
          <Button appearance="subtle" size="small" className={s.clock} icon={<PnxTimer />} aria-label={end ? `Timer, ${clock(left)} left` : over ? 'Time is up' : 'Timer'}>{end ? clock(left) : over ? <span role="alert">Time’s up</span> : undefined}</Button>
        </Tooltip>
      </PopoverTrigger>
      <PopoverSurface>
        <div className={s.times}>
          {[1, 3, 5, 10, 15].map((m) => <Button key={m} size="small" onClick={() => start(m)}>{`${m} min`}</Button>)}
          {end && <Button size="small" appearance="primary" onClick={() => { setEnd(null); setOpen(false); }}>Stop</Button>}
        </div>
      </PopoverSurface>
    </Popover>
  );
}
