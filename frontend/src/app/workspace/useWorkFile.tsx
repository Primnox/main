/* A file worked on as one value: its undo, its saving, and what happens when it changes somewhere else. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { LiveProblem } from './DocEditor';
import { useLive } from './useLive';
import { useSteps } from './useSteps';
import type { Picked, Place, Remark } from '../../lib/remarks';

/** What an editor does about comments: it says what is chosen, marks what has one, and goes to one. */
export type Marks = {
  noted?: Remark[];
  onPicked?: (p: Picked | null) => void;
  /** Comment on what is chosen. */
  onRemark?: () => void;
  onNoted?: (id: string) => void;
  show?: { place: Place; n: number } | null;
};

export type WorkProps = Marks & {
  id: string;
  title: string;
  content: string;
  version: number;
  /** The newest version as it stands, when this page has been overtaken. */
  newest: () => Promise<{ version: number; content: string }>;
  /** Where the tools go, where it says whether the work is saved, and where a problem is told. */
  bar: HTMLElement | null;
  note: HTMLElement | null;
  problems: HTMLElement | null;
  onSaved: (version: number, content: string) => void;
};

export function useWorkFile<T>({ id, content, version, newest, onSaved }: WorkProps, read: (text: string) => T, write: (f: T) => string) {
  const touch = useRef(() => {});
  const [first] = useState(() => read(content));
  const steps = useSteps(first, useCallback(() => touch.current(), []));
  const live = useLive({ id, content, version, read: () => write(steps.ref.current), onSaved });
  touch.current = live.touch;
  useEffect(() => {
    if (!live.isNews(version, content)) return;
    if (live.busy()) {
      live.setMoved();
      return;
    }
    live.follow(version, content);
    steps.reset(read(content));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version, content]);
  const settle = async (mine: boolean) => {
    const n = await newest();
    live.follow(n.version, n.content, mine);
    if (mine) return;
    steps.reset(read(n.content));
    onSaved(n.version, n.content);
  };
  return {
    steps, live,
    problem: <LiveProblem state={live.state} why={live.why} onRetry={() => { live.touch(); void live.save(); }} onMine={() => void settle(true)} onTheirs={() => void settle(false)} />,
  };
}

/** Follows the pointer until it is let go. */
export function follow(move: (e: PointerEvent) => void, done?: (e: PointerEvent) => void): () => void {
  const end = (e: PointerEvent) => {
    stop();
    done?.(e);
  };
  const stop = () => {
    window.removeEventListener('pointermove', move);
    window.removeEventListener('pointerup', end);
    window.removeEventListener('pointercancel', end);
  };
  window.addEventListener('pointermove', move);
  window.addEventListener('pointerup', end);
  window.addEventListener('pointercancel', end);
  return stop;
}
