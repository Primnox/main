import { useRef, useState } from 'react';
import { RotateCw } from 'lucide-react';
import type { PreviewOk } from '../lib/preview';
import { usePreviewMessages } from '../lib/usePreviewMessages';

/* A page the model wrote, running where it can do nothing to the app.
 *
 * `sandbox="allow-scripts"` and nothing else is the wall: no allow-same-origin
 * (the page cannot reach the app's storage, cookies or DOM, and `postMessage`
 * is its only way out), no top navigation, no popups, no forms, no downloads.
 * Anything added to that list needs a reason in this comment. The policy inside
 * the document (lib/preview.ts) is the second wall.
 *
 * What the page says back is data, not instruction: a message counts only if it
 * comes from this frame's own window and has the marker, and it is only ever
 * shown as text. */

export function PreviewFrame({ title, preview }: { title: string; preview: PreviewOk }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [run, setRun] = useState(0);
  // A new document, or a reload, starts with a clean slate.
  const note = usePreviewMessages(frame, `${run}:${preview.doc}`);

  const notes: string[] = [];
  if (preview.missing.length) notes.push(`Not in this artifact: ${preview.missing.join(', ')}`);
  if (preview.blocked.length) notes.push(`Blocked, a preview has no network: ${preview.blocked.join(', ')}`);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <iframe
        key={run}
        ref={frame}
        title={`Preview of ${title}`}
        sandbox="allow-scripts"
        referrerPolicy="no-referrer"
        srcDoc={preview.doc}
        className="min-h-0 w-full flex-1 border-0 bg-white"
      />
      <div className="flex items-start gap-2 border-t border-dr-rule px-3 py-1.5 text-[11px]">
        <div className="min-w-0 flex-1 space-y-0.5">
          {note && (
            <p role={note.kind === 'error' ? 'alert' : 'status'}
               className={note.kind === 'error' ? 'text-dr-refusal' : 'text-on-surface/70'}>
              {note.kind === 'error' ? `The page reported an error: ${note.text}` : note.text}
            </p>
          )}
          {notes.map((n) => <p key={n} className="text-on-surface/55 [overflow-wrap:anywhere]">{n}</p>)}
          {!note && notes.length === 0 && <p className="text-on-surface/45">Running in a sandbox: no network, no access to Primnox.</p>}
        </div>
        <button
          type="button"
          onClick={() => setRun((n) => n + 1)}
          aria-label="Reload preview"
          className="shrink-0 rounded-md p-1 text-on-surface/55 outline-none transition-colors
                     hover:bg-on-surface/[0.06] hover:text-on-surface
                     focus-visible:ring-2 focus-visible:ring-dr-fix/60"
        >
          <RotateCw size={12} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
