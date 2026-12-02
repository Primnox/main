import { useEffect, useState, type RefObject } from 'react';

/* What a preview frame says back to the app.
 *
 * The page inside is untrusted and can post anything, so a message counts only
 * if it comes from this frame's own window and carries the marker the preview
 * shim puts on it, every field is checked for its type, and the text is cut.
 * What passes is returned as data to be shown as text, never as markup. Used by
 * both frames (the Fluent one in the desktop app and the shared one), so the
 * rule is written once. */

export type PreviewNote = { kind: 'error' | 'link'; text: string };

export const NOTE_ERROR_MAX = 300;
export const NOTE_LINK_MAX = 120;

type Message = { __primnoxPreview?: boolean; type?: string; message?: unknown; line?: unknown; href?: unknown };

/* The note a message from the frame amounts to, or null when it is not one. */
export function noteFrom(data: unknown): PreviewNote | null {
  const d = data as Message | null;
  if (!d || typeof d !== 'object' || d.__primnoxPreview !== true) return null;
  if (d.type === 'error' && typeof d.message === 'string') {
    const line = typeof d.line === 'number' && d.line > 0 ? ` (line ${d.line})` : '';
    return { kind: 'error', text: `${d.message.slice(0, NOTE_ERROR_MAX)}${line}` };
  }
  if (d.type === 'link' && typeof d.href === 'string') {
    return { kind: 'link', text: `Links don't open from a preview: ${d.href.slice(0, NOTE_LINK_MAX)}` };
  }
  return null;
}

/* The latest error or link note from the frame in `frame`. A new `resetKey`
   (a new document, a reload) starts again with nothing reported. */
export function usePreviewMessages(frame: RefObject<HTMLIFrameElement>, resetKey: unknown): PreviewNote | null {
  const [note, setNote] = useState<PreviewNote | null>(null);

  useEffect(() => { setNote(null); }, [resetKey]);

  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (e.source !== frame.current?.contentWindow) return;
      const next = noteFrom(e.data);
      if (next) setNote(next);
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [frame]);

  return note;
}
