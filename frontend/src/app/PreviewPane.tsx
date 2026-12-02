import { useRef, useState } from 'react';
import { Button, Caption1, makeStyles, tokens } from '@fluentui/react-components';
import { ArrowClockwiseRegular } from '@fluentui/react-icons';
import { usePreviewMessages, type PreviewOk } from '@primnox/ui';

/* A page the model wrote, running where it can do nothing to the app.
 *
 * `sandbox="allow-scripts"` and nothing else is the wall: no allow-same-origin
 * (the page cannot reach the app's storage, cookies or DOM; `postMessage` is its
 * only way out), no top navigation, no popups, no forms, no downloads. Anything
 * added to that list needs a reason written here. The Content-Security-Policy
 * inside the document (packages/ui lib/preview.ts) is the second wall.
 *
 * What the page says back is data: `usePreviewMessages` accepts a message only
 * from this frame's own window, and it is shown as text. */
const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0 },
  frame: { flex: 1, minHeight: 0, width: '100%', border: 'none', backgroundColor: '#fff' },
  bar: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  notes: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px' },
  quiet: { color: tokens.colorNeutralForeground3, overflowWrap: 'anywhere' },
  error: { color: tokens.colorPaletteRedForeground1, overflowWrap: 'anywhere' },
});

export function PreviewPane({ title, preview }: { title: string; preview: PreviewOk }) {
  const s = useStyles();
  const frame = useRef<HTMLIFrameElement>(null);
  const [run, setRun] = useState(0);
  const note = usePreviewMessages(frame, `${run}:${preview.doc}`);

  const notes: string[] = [];
  if (preview.missing.length) notes.push(`Not in this artifact: ${preview.missing.join(', ')}`);
  if (preview.blocked.length) notes.push(`Blocked, a preview has no network: ${preview.blocked.join(', ')}`);

  return (
    <div className={s.root}>
      <iframe
        key={run}
        ref={frame}
        title={`Preview of ${title}`}
        sandbox="allow-scripts"
        referrerPolicy="no-referrer"
        srcDoc={preview.doc}
        className={s.frame}
      />
      <div className={s.bar}>
        <div className={s.notes}>
          {note && (
            <Caption1 role={note.kind === 'error' ? 'alert' : 'status'} className={note.kind === 'error' ? s.error : s.quiet}>
              {note.kind === 'error' ? `The page reported an error: ${note.text}` : note.text}
            </Caption1>
          )}
          {notes.map((n) => <Caption1 key={n} className={s.quiet}>{n}</Caption1>)}
          {!note && notes.length === 0 && (
            <Caption1 className={s.quiet}>Running in a sandbox: no network, no access to Primnox.</Caption1>
          )}
        </div>
        <Button appearance="subtle" size="small" icon={<ArrowClockwiseRegular />} aria-label="Reload preview"
          onClick={() => setRun((n) => n + 1)} />
      </div>
    </div>
  );
}
