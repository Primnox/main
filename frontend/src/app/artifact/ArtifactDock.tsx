import { useState, type ReactNode } from 'react';
import { Button, Caption1, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { GooSpinner, PnxSend } from '@primnox/ui';

const useStyles = makeStyles({
  /* The same kind of island as the message box: what you do to the thing sits at its foot,
     and the header is left to say what it is. */
  root: {
    flex: 'none',
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: '4px 8px',
    margin: '8px',
    padding: '5px 6px',
    borderRadius: '16px',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    backgroundColor: tokens.colorNeutralBackground1,
    backgroundImage: 'var(--pnx-glass)',
    boxShadow: 'var(--pnx-lit), 0 8px 24px -14px rgba(0,0,0,.5)',
    transition: 'border-color .3s',
    // The field draws no box of its own, so the bar shows the focus, as the message box does.
    ':has(input:focus)': { border: '1px solid color-mix(in srgb, var(--pnx-main, #8e95e1) 70%, transparent)' },
  },
  tools: { display: 'flex', alignItems: 'center', gap: '2px', flexWrap: 'wrap' },
  form: { flex: '1 1 220px', minWidth: 0, display: 'flex', alignItems: 'center', gap: '4px' },
  input: {
    flex: 1,
    minWidth: 0,
    height: '32px',
    padding: '0 6px',
    border: 'none',
    outlineStyle: 'none',
    backgroundColor: 'transparent',
    color: 'inherit',
    font: 'inherit',
    fontSize: tokens.fontSizeBase300,
    '::placeholder': { color: tokens.colorNeutralForeground4 },
  },
  working: { flex: '1 1 160px', display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3, paddingRight: tokens.spacingHorizontalS },
});

/** The tools for what is open, and a place to ask for a change without going back to the chat. */
export function ArtifactDock({ title, tools, lead, working = false, onAsk }: {
  title: string;
  tools: ReactNode;
  /** Sits inside the ask box, before the words. */
  lead?: ReactNode;
  /** A reply is being written: asking again waits for it. */
  working?: boolean;
  onAsk?: (text: string) => void;
}) {
  const s = useStyles();
  const [text, setText] = useState('');
  return (
    <div className={s.root} role="group" aria-label="Artifact tools">
      <div className={s.tools}>{tools}</div>
      {onAsk && (working ? (
        <div className={s.working} role="status">
          <GooSpinner size="tiny" />
          <Caption1>Primnox is working on it…</Caption1>
        </div>
      ) : (
        <form
          className={s.form}
          onSubmit={(e) => {
            e.preventDefault();
            const what = text.trim();
            if (!what) return;
            setText('');
            onAsk(`In the artifact "${title}": ${what}`);
          }}
        >
          {lead}
          <input
            className={s.input}
            type="text"
            value={text}
            placeholder="Ask for a change…"
            aria-label="Ask for a change to this artifact"
            onChange={(e) => setText(e.target.value)}
          />
          <Tooltip content="Send" relationship="label">
            <Button type="submit" appearance={text.trim() ? 'primary' : 'subtle'} shape="circular" size="small" icon={<PnxSend />} disabled={!text.trim()} aria-label="Send this change" />
          </Tooltip>
        </form>
      ))}
    </div>
  );
}
