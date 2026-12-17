import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Button, Caption1, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner, PnxDismiss, PnxSend, PnxSparkle } from '@primnox/ui';

const useStyles = makeStyles({
  /* One small bar in the middle of the foot. Over a page being worked on it floats, so the page
     keeps its whole height; under a web page it has its own row, or it would cover that page's own foot. */
  root: { flex: 'none', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px', padding: '8px', boxSizing: 'border-box', maxWidth: '100%' },
  over: { position: 'absolute', left: 0, right: 0, bottom: '6px', zIndex: 6, pointerEvents: 'none', '& > *': { pointerEvents: 'auto' } },
  lift: { bottom: '42px' },
  bar: {
    display: 'flex', alignItems: 'center', gap: '4px', maxWidth: '100%', boxSizing: 'border-box', padding: '4px', borderRadius: '12px', overflowX: 'auto', scrollbarWidth: 'none',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))', backgroundColor: tokens.colorNeutralBackground1, boxShadow: 'var(--pnx-lit), 0 8px 24px -10px rgba(0,0,0,.55)',
    '& > *': { flex: 'none' },
  },
  tools: { display: 'flex', alignItems: 'center', gap: '2px' },
  ask: { fontWeight: tokens.fontWeightSemibold, borderRadius: '8px', backgroundColor: 'color-mix(in srgb, currentColor 10%, transparent)', whiteSpace: 'nowrap' },
  // On a phone the tools need the room; the mark alone is enough.
  word: { '@media (max-width: 600px)': { display: 'none' } },
  form: {
    display: 'flex', alignItems: 'center', gap: '4px', width: '460px', maxWidth: '100%', boxSizing: 'border-box', padding: '5px 6px', borderRadius: '16px',
    border: '1px solid color-mix(in srgb, var(--pnx-main, #8e95e1) 60%, transparent)', backgroundColor: tokens.colorNeutralBackground1, boxShadow: 'var(--pnx-lit), 0 12px 32px -10px rgba(0,0,0,.6)',
  },
  input: {
    flex: 1, minWidth: 0, height: '32px', padding: '0 6px', border: 'none', outlineStyle: 'none', backgroundColor: 'transparent', color: 'inherit', font: 'inherit', fontSize: tokens.fontSizeBase300,
    '::placeholder': { color: tokens.colorNeutralForeground4 },
  },
  part: { flex: 'none', maxWidth: '40%', minWidth: 0, borderRadius: '8px', fontWeight: 400, backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 22%, transparent)' },
  partName: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  working: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3, paddingInline: tokens.spacingHorizontalS, height: '32px', whiteSpace: 'nowrap' },
});

/** The tools for what is open, and a place to ask for a change without going back to the chat. */
export function ArtifactDock({ title, tools, lead, working = false, over = false, lift = false, about, onAsk }: {
  title: string;
  tools: ReactNode;
  /** Sits inside the ask box, before the words. */
  lead?: ReactNode;
  /** A reply is being written: asking again waits for it. */
  working?: boolean;
  /** Floats over what it is for. */
  over?: boolean;
  /** There is a row of its own under it: it sits above that. */
  lift?: boolean;
  /** What is chosen in the file: the change asked for is to that, unless it is taken off. */
  about?: { label: string; what: string } | null;
  onAsk?: (text: string) => void;
}) {
  const s = useStyles();
  const [text, setText] = useState('');
  const [asking, setAsking] = useState(false);
  const [whole, setWhole] = useState(false);
  useEffect(() => setWhole(false), [about?.what]);
  const part = whole ? null : about;
  const opener = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (working) setAsking(false); }, [working]);
  const shut = () => {
    setAsking(false);
    requestAnimationFrame(() => opener.current?.focus());
  };
  return (
    <div className={mergeClasses(s.root, over && s.over, over && lift && s.lift)} role="group" aria-label="Artifact tools">
      {onAsk && asking && !working && (
        <form
          className={mergeClasses(s.form, 'pnx-reply-in')}
          onKeyDown={(e) => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); e.stopPropagation(); shut(); } }}
          onSubmit={(e) => {
            e.preventDefault();
            const what = text.trim();
            if (!what) return;
            setText('');
            setAsking(false);
            onAsk(`In the artifact "${title}"${part ? `, about ${part.what}` : ''}: ${what}`);
          }}
        >
          {lead}
          {part && <Button type="button" size="small" appearance="subtle" className={s.part} icon={<PnxDismiss />} iconPosition="after" aria-label={`About ${part.label}. Ask about the whole file instead`} onClick={() => setWhole(true)}><span className={s.partName}>{part.label}</span></Button>}
          <input className={s.input} type="text" autoFocus value={text} placeholder="Ask for a change…" aria-label="Ask for a change to this artifact" onChange={(e) => setText(e.target.value)} />
          <Tooltip content="Send" relationship="label">
            <Button type="submit" appearance={text.trim() ? 'primary' : 'subtle'} shape="circular" size="small" icon={<PnxSend />} disabled={!text.trim()} aria-label="Send this change" />
          </Tooltip>
          <Button appearance="subtle" shape="circular" size="small" icon={<PnxDismiss />} aria-label="Close the ask box" onClick={shut} />
        </form>
      )}
      <div className={s.bar}>
        <div className={s.tools}>{tools}</div>
        {onAsk && (working ? (
          <div className={s.working} role="status"><GooSpinner size="tiny" /><Caption1>Primnox is working on it…</Caption1></div>
        ) : (
          <Button ref={opener} appearance="subtle" className={s.ask} icon={<PnxSparkle />} aria-label="Ask Primnox" aria-expanded={asking} onClick={() => setAsking((a) => !a)}><span className={s.word}>Ask Primnox</span></Button>
        ))}
      </div>
    </div>
  );
}
