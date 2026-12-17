/* Data: choose what it should become, hand over the numbers, and Primnox builds the page. What it
 * builds is an ordinary web page artifact, so everything that works on those works on this. */
import { useRef, useState } from 'react';
import { Button, Caption1, Textarea, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner, PnxAttach, PnxDismiss, PnxSparkle } from '@primnox/ui';

/** What a Data file holds until something has been built in it. */
const MARK = '<!-- primnox:data -->';
export const BLANK_DATA = `<!doctype html>\n${MARK}\n<html lang="en"><head><title>Data</title></head><body><p>Nothing built yet. Open this in Primnox to choose a format.</p></body></html>\n`;
export const isBlankData = (html: string) => html.slice(0, 200).includes(MARK);

const bar = (x: number, h: number, c = 'currentColor', o = 1) => <rect key={x} x={x} y={62 - h} width="9" height={h} rx="2" fill={c} opacity={o} />;
const FORMATS = [
  {
    name: 'Dashboard', ask: 'a dashboard',
    brief: '3 to 5 headline numbers, each with what changed; then 2 to 4 charts that answer different questions; filters that change all of them together; and a table that can be sorted and searched.',
    art: <><rect x="14" y="14" width="46" height="58" rx="5" fill="currentColor" opacity=".16" />{bar(21, 16, 'currentColor', 0.55)}{bar(33, 26, 'currentColor', 0.75)}{bar(45, 38)}<rect x="66" y="14" width="40" height="26" rx="5" fill="currentColor" opacity=".16" /><rect x="72" y="24" width="22" height="7" rx="3" fill="currentColor" opacity=".8" /><rect x="66" y="46" width="40" height="26" rx="5" fill="currentColor" opacity=".16" /><rect x="72" y="56" width="14" height="7" rx="3" fill="currentColor" opacity=".8" /></>,
  },
  {
    name: 'Visual analysis', ask: 'a visual analysis',
    brief: 'a short written analysis. The headline says the main finding. One large chart for each finding, 3 at most, with the point marked on the chart itself; a plain paragraph under each; and at the end, what these numbers cannot tell you.',
    art: <><rect x="32" y="8" width="56" height="70" rx="5" fill="currentColor" opacity=".16" /><path d="M38 48 C48 46 52 32 62 28 S76 40 82 36" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" /><circle cx="62" cy="28" r="3.5" fill="currentColor" /><rect x="50" y="13" width="24" height="8" rx="4" fill="currentColor" opacity=".75" /><rect x="38" y="58" width="28" height="4" rx="2" fill="currentColor" opacity=".7" /><rect x="38" y="66" width="44" height="4" rx="2" fill="currentColor" opacity=".35" /></>,
  },
  {
    name: 'Scrollyteller', ask: 'a story told by scrolling',
    brief: 'a chart that stays in view while 4 to 6 short steps scroll past it, each step changing what the chart shows or marks. It also works with the keyboard, and without movement for people who turned motion off.',
    art: <><rect x="18" y="16" width="44" height="54" rx="5" fill="currentColor" opacity=".16" />{[24, 36, 48].map((y, i) => <rect key={y} x="26" y={y} width={[14, 20, 28][i]} height="7" rx="2" fill="currentColor" opacity={i === 2 ? 1 : 0.5} />)}<rect x="70" y="6" width="34" height="74" rx="4" fill="currentColor" opacity=".08" /><rect x="76" y="30" width="20" height="4" rx="2" fill="currentColor" opacity=".8" /><rect x="76" y="38" width="14" height="4" rx="2" fill="currentColor" opacity=".4" /><rect x="99" y="46" width="3" height="18" rx="1.5" fill="currentColor" opacity=".8" /></>,
  },
  {
    name: 'Visual short', ask: 'a short animated story',
    brief: '20 to 40 seconds, 4 to 6 scenes with one idea each, the charts drawing themselves; with play, pause, replay and a progress bar. It shows its last scene, still, for people who turned motion off.',
    art: <><rect x="14" y="16" width="92" height="52" rx="5" fill="currentColor" opacity=".16" />{bar(24, 10, 'currentColor', 0.4)}{bar(38, 18, 'currentColor', 0.4)}{bar(74, 22, 'currentColor', 0.4)}{bar(88, 30, 'currentColor', 0.4)}<circle cx="60" cy="38" r="12" fill="currentColor" /><path d="M56.5 32 L66 38 L56.5 44 Z" fill="var(--colorNeutralBackground2)" /><rect x="22" y="64" width="20" height="3" rx="1.5" fill="currentColor" opacity=".9" /></>,
  },
];
/** Enough for a few thousand rows. More than this and most models stop reading carefully. */
export const MOST = 60_000;

export function dataRequest(title: string, format: number, data: string, note = ''): string {
  const f = FORMATS[format]!;
  return `In the artifact "${title}", build ${f.ask} from the data below. Replace all of what is in it now.\n\nWhat it is: ${f.brief}\n\nUse only these numbers and never make one up; if something is missing, leave it out and say so on the page. Put the data in the page itself. Say the units. Make it work at phone width, in light and dark.${note ? `\n\n${note}` : ''}\n\nThe data:\n\n\`\`\`\n${data}\n\`\`\``;
}

const useStyles = makeStyles({
  root: { flex: 1, minHeight: 0, overflowY: 'auto', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'safe center', gap: '16px', padding: '24px 20px', textAlign: 'center' },
  title: { fontWeight: tokens.fontWeightSemibold },
  quiet: { color: tokens.colorNeutralForeground3 },
  // Four across or two by two: never three and one left over.
  picks: { display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 140px))', justifyContent: 'center', gap: '12px', width: '100%', '@media (max-width: 600px)': { gridTemplateColumns: 'repeat(2, 124px)' } },
  pick: {
    display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px', padding: 0, border: 'none', backgroundColor: 'transparent', font: 'inherit', cursor: 'pointer', color: tokens.colorNeutralForeground3, borderRadius: '12px',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '4px' },
    '& svg': { width: '100%', height: 'auto', aspectRatio: '7 / 5', boxSizing: 'border-box', borderRadius: '12px', border: `1.5px solid ${tokens.colorNeutralStroke2}`, transition: 'border-color 140ms ease-out, background-color 140ms ease-out, color 140ms ease-out' },
    '@media (hover: hover)': { ':hover': { color: tokens.colorNeutralForeground1 } },
  },
  on: { color: `${tokens.colorNeutralForeground1} !important`, '& svg': { color: '#e5646a', border: '1.5px solid #e5646a', backgroundColor: 'color-mix(in srgb, #e5646a 14%, transparent)' } },
  form: { width: '100%', maxWidth: '620px', display: 'flex', flexDirection: 'column', gap: '10px', textAlign: 'start' },
  area: { width: '100%', '& textarea': { minHeight: '116px', maxHeight: '30vh', fontFamily: tokens.fontFamilyMonospace, fontSize: '13px' }, '@media (pointer: coarse)': { '& textarea': { fontSize: '16px' } } },
  row: { display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' },
  grow: { flex: 1, minWidth: 0 },
});

export function DataStart({ title, working, onAsk }: { title: string; working: boolean; onAsk?: (text: string) => void }) {
  const s = useStyles();
  const [format, setFormat] = useState(0);
  const [text, setText] = useState('');
  const [file, setFile] = useState<{ name: string; text: string; all: number } | null>(null);
  const [trouble, setTrouble] = useState('');
  const input = useRef<HTMLInputElement>(null);
  const take = async (f: File | undefined) => {
    if (!f) return;
    setTrouble('');
    try {
      let words: string;
      if (/\.xls[xm]$/i.test(f.name)) {
        const { officeText } = await import('../../web/office');
        words = await officeText('xlsx', new Uint8Array(await f.arrayBuffer()));
      } else if (/\.(csv|tsv|txt|json|md)$/i.test(f.name) || f.type.startsWith('text/')) words = await f.text();
      else throw new Error('kind');
      if (!words.trim()) throw new Error('empty');
      // Cut at the end of a row, never in the middle of a number.
      const cut = words.length > MOST ? words.slice(0, words.lastIndexOf('\n', MOST) > 0 ? words.lastIndexOf('\n', MOST) : MOST) : words;
      setFile({ name: f.name, text: cut, all: words.length });
    } catch (e) {
      setTrouble((e as Error).message === 'kind' ? 'Choose a CSV, Excel, JSON or text file.' : (e as Error).message === 'empty' ? 'That file is empty.' : 'That file could not be read. Try saving it as CSV.');
    }
  };
  const data = [file?.text, text.trim()].filter(Boolean).join('\n\n');
  const lines = file ? file.text.trim().split('\n').length : 0;
  if (working) return <div className={s.root} role="status"><GooSpinner size="small" /><span className={s.title}>Primnox is building it</span><Caption1 className={s.quiet}>It shows here when it’s ready.</Caption1></div>;
  return (
    <div className={s.root} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); e.stopPropagation(); void take(e.dataTransfer.files[0]); }}>
      <div><div className={s.title}>Nothing here yet</div><Caption1 className={s.quiet}>Choose a format.</Caption1></div>
      <div className={s.picks} role="radiogroup" aria-label="Format">
        {FORMATS.map((f, i) => (
          <button key={f.name} type="button" role="radio" aria-checked={format === i} className={mergeClasses(s.pick, format === i && s.on)} onClick={() => setFormat(i)}>
            <svg viewBox="0 0 120 86" aria-hidden="true">{f.art}</svg><span>{f.name}</span>
          </button>
        ))}
      </div>
      <form className={s.form} onSubmit={(e) => {
        e.preventDefault();
        if (!data || !onAsk) return;
        onAsk(dataRequest(title, format, data.slice(0, MOST * 1.2), file && file.all > file.text.length ? `These are the first ${lines.toLocaleString()} lines of ${file.name}, which is longer. Say on the page that it shows part of the file.` : ''));
      }}>
        <Textarea className={s.area} resize="vertical" aria-label="Your data" placeholder="Paste rows here: from a spreadsheet, a CSV, or written out." value={text} onChange={(_, d) => setText(d.value)} />
        {file && <div className={s.row}><PnxAttach /><span className={s.grow}>{file.name}, {lines.toLocaleString()} lines{file.all > file.text.length ? ` (the first part of it: the file is too long to send whole)` : ''}</span><Button size="small" appearance="subtle" icon={<PnxDismiss />} aria-label={`Remove ${file.name}`} onClick={() => setFile(null)} /></div>}
        {trouble && <Caption1 role="alert" style={{ color: tokens.colorPaletteRedForeground1 }}>{trouble}</Caption1>}
        <div className={s.row}>
          <Button icon={<PnxAttach />} onClick={() => input.current?.click()}>Choose a file</Button>
          <span className={s.grow} />
          <Button appearance="primary" type="submit" icon={<PnxSparkle />} disabled={!data || !onAsk}>Build it</Button>
        </div>
      </form>
      <input ref={input} type="file" accept=".csv,.tsv,.txt,.json,.xlsx,.xlsm,.md" hidden aria-label="Choose a data file" onChange={(e) => { void take(e.target.files?.[0]); e.target.value = ''; }} />
    </div>
  );
}
