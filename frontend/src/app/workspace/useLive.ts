/* Saving a file as it is worked on. No Save button: a pause in the work saves it, and so does
 * leaving. One sitting is one version (artifacts/service.py save_live). */
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, errorText } from '../../lib/crs';

export type LiveState = 'saved' | 'waiting' | 'saving' | 'failed' | 'moved';
const PAUSE = 700;

export function useLive({ id, content, version, read, onSaved, keep }: {
  id: string;
  /** What is saved now, and as which version. */
  content: string;
  version: number;
  /** The work as it stands. */
  read: () => string;
  onSaved: (version: number, content: string) => void;
  /** Where the work goes when it isn't a change to the file: what is suggested is kept beside it. */
  keep?: (text: string) => Promise<void>;
}) {
  const [state, setState] = useState<LiveState>('saved');
  const [why, setWhy] = useState('');
  const at = useRef({ base: version, text: content });
  const timer = useRef(0);
  const dirty = useRef(false);
  const going = useRef<Promise<void> | null>(null);
  const now = useRef({ read, onSaved, keep, live: true });
  now.current.keep = keep;
  now.current.read = read;
  now.current.onSaved = onSaved;

  const save = useCallback(async (): Promise<void> => {
    window.clearTimeout(timer.current);
    // One at a time: a second save would carry a version the first is about to replace.
    if (going.current) await going.current;
    if (!dirty.current) return;
    const text = now.current.read();
    dirty.current = false;
    if (text === at.current.text) {
      if (now.current.live) setState('saved');
      return;
    }
    const run = (async () => {
      if (now.current.live) setState('saving');
      try {
        if (now.current.keep) {
          await now.current.keep(text);
          at.current = { ...at.current, text };
          if (now.current.live) setState(dirty.current ? 'waiting' : 'saved');
          return;
        }
        const done = await api.saveArtifactLive(id, text, at.current.base);
        if (!done) {
          dirty.current = true;
          if (now.current.live) setState('moved');
          return;
        }
        at.current = { base: done.version, text };
        now.current.onSaved(done.version, text);
        if (now.current.live) setState(dirty.current ? 'waiting' : 'saved');
      } catch (e) {
        dirty.current = true;
        if (now.current.live) {
          setWhy(errorText(e, 'Your changes could not be saved.'));
          setState('failed');
        }
      }
    })();
    going.current = run;
    await run;
    going.current = null;
  }, [id]);

  const touch = useCallback(() => {
    dirty.current = true;
    setState((s) => (s === 'moved' ? s : 'waiting'));
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void save(), PAUSE);
  }, [save]);

  // Switching tabs, closing the panel or the window: what was typed goes in first.
  useEffect(() => {
    const leave = () => void save();
    const hidden = () => document.visibilityState === 'hidden' && leave();
    now.current.live = true;
    document.addEventListener('visibilitychange', hidden);
    window.addEventListener('pagehide', leave);
    return () => {
      document.removeEventListener('visibilitychange', hidden);
      window.removeEventListener('pagehide', leave);
      now.current.live = false;
      leave();
    };
  }, [save]);

  return {
    state, why, touch, save,
    /** Something newer than the version being worked on, which wasn't this page's doing. */
    isNews: (v: number, text: string) => !now.current.keep && v > at.current.base && text !== at.current.text,
    busy: () => dirty.current || !!going.current,
    /** Carry on from this version: take what it says, or (mine) write over it. */
    follow: (v: number, text: string, mine = false) => {
      at.current = { base: v, text };
      dirty.current = mine;
      setState('saved');
      if (mine) void save();
    },
    setMoved: () => setState('moved'),
  };
}
