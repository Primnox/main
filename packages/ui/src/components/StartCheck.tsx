import { useEffect, useMemo, useRef } from 'react';
import { ARTIFACT_SANDBOX, withArtifactCsp } from './ArtifactFrame';
import { useArtifactLibScripts } from './artifactLibs';
import { startTry, stuckMessage } from '../lib/startTry';

/** Longer than any of it takes; a page that never answers is let go. */
const GIVE_UP_MS = 12_000;

/** Tries a page's Start, once, out of sight. `onDone` gets what to tell the model when nothing at all
 *  happened, else null; take this away then, or the page would go on running unseen. */
export function StartCheck({ html, onDone }: { html: string; onDone: (stuck: string | null) => void }) {
  const libs = useArtifactLibScripts(html);
  const frame = useRef<HTMLIFrameElement>(null);
  const told = useRef(onDone);
  told.current = onDone;
  const doc = useMemo(() => (libs === null ? '' : withArtifactCsp(html, libs + startTry)), [html, libs]);
  useEffect(() => {
    const hear = (e: MessageEvent) => {
      if (e.source !== frame.current?.contentWindow) return;
      const m = (e.data as { pnxStart?: unknown } | null)?.pnxStart as { name?: unknown; drawing?: unknown } | null | undefined;
      if (m === undefined) return;
      told.current(m && typeof m.name === 'string' ? stuckMessage(m.name.replace(/\s+/g, ' ').slice(0, 40), m.drawing === true) : null);
    };
    window.addEventListener('message', hear);
    const t = window.setTimeout(() => told.current(null), GIVE_UP_MS);
    return () => {
      window.removeEventListener('message', hear);
      window.clearTimeout(t);
    };
  }, []);
  if (!doc) return null;
  return (
    <iframe
      ref={frame}
      title="Testing the page"
      aria-hidden="true"
      tabIndex={-1}
      // React 18 knows no `inert` prop; as an attribute it keeps focus and every press out.
      {...({ inert: '' } as object)}
      srcDoc={doc}
      sandbox={ARTIFACT_SANDBOX}
      referrerPolicy="no-referrer"
      style={{ position: 'fixed', left: 0, top: 0, width: 800, height: 640, border: 0, opacity: 0, pointerEvents: 'none', zIndex: -1 }}
    />
  );
}
