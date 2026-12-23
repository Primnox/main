/* The message box in a long chat.
 *
 * The box's text lives in ChatView, so every key redrew the whole conversation
 * before the letter showed: 148 ms a key with 60 long messages on a slow laptop
 * (measured 2026-12-15, qa/web PERF-002). Here the letter is painted at once from
 * the box's own copy and the rest of the screen catches up when there's time.
 *
 * Short chats skip all of that and behave as a plain controlled box. */
import { forwardRef, startTransition, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Textarea, useMergedRefs, type TextareaProps } from '@fluentui/react-components';
import { dirOf } from '../lib/textDir';
import { useGhost } from '../lib/useGhost';

type Props = Omit<TextareaProps, 'value' | 'onChange' | 'defaultValue'> & { value: string; onText: (text: string) => void; smooth: boolean; /** Words shown in the empty box for now, in place of its placeholder. */ ghost?: string | null };

export const SmoothTextarea = forwardRef<HTMLTextAreaElement, Props>(function SmoothTextarea({ value, onText, smooth, ghost, ...rest }, ref) {
  const placeholder = useGhost(ghost, rest.placeholder);
  const [local, setLocal] = useState(value);
  const shown = useRef(value);
  /** What was typed and is still on its way round: not news when it comes back. */
  const own = useRef<string[]>([]);

  useLayoutEffect(() => {
    if (value === shown.current) {
      own.current = [];
      return;
    }
    const i = own.current.indexOf(value);
    if (i >= 0) {
      own.current.splice(0, i + 1);
      return;
    }
    // Set from outside: sent, another chat's draft, a command's template.
    own.current = [];
    shown.current = value;
    setLocal(value);
  }, [value]);

  const take = (text: string) => {
    shown.current = text;
    setLocal(text);
    if (!smooth) {
      onText(text);
      return;
    }
    own.current.push(text);
    startTransition(() => onText(text));
  };

  /* Safari can run waiting work between a letter landing in the box and React hearing of it.
     If that work redraws this box (a file finishing its upload does), the old text is put
     back, React sees nothing new, and what was typed is gone: 1 time in 20 for a message
     typed while files were attaching (measured 2026-12-17, qa/web EX-032). So the words are
     noted before anything else can run, and handed on if nobody heard them. */
  const box = useRef<HTMLTextAreaElement>(null);
  const heard = useRef<string | null>(null);
  const takeNow = useRef(take);
  takeNow.current = take;
  useEffect(() => {
    let typed: { text: string; caret: number } | null = null;
    const before = (e: Event) => {
      const el = box.current;
      if (!el || e.target !== el) return;
      typed = { text: el.value, caret: el.selectionEnd };
      heard.current = null;
    };
    const after = (e: Event) => {
      const el = box.current;
      const was = typed;
      typed = null;
      if (!was || !el || e.target !== el || heard.current !== null || el.value === was.text) return;
      takeNow.current(was.text);
      requestAnimationFrame(() => el.value === was.text && el.setSelectionRange(was.caret, was.caret));
    };
    window.addEventListener('input', before, true);
    window.addEventListener('input', after);
    return () => {
      window.removeEventListener('input', before, true);
      window.removeEventListener('input', after);
    };
  }, []);

  return (
    <Textarea
      {...rest}
      dir={rest.dir === 'auto' ? dirOf(smooth ? local : value) : rest.dir}
      placeholder={placeholder}
      ref={useMergedRefs(ref, box)}
      value={smooth ? local : value}
      onChange={(_, d) => {
        heard.current = d.value;
        take(d.value);
      }}
    />
  );
});
