/* The message box in a long chat.
 *
 * The box's text lives in ChatView, so every key redrew the whole conversation
 * before the letter showed: 148 ms a key with 60 long messages on a slow laptop
 * (measured 2026-12-15, qa/web PERF-002). Here the letter is painted at once from
 * the box's own copy and the rest of the screen catches up when there's time.
 *
 * Short chats skip all of that and behave as a plain controlled box. */
import { forwardRef, startTransition, useLayoutEffect, useRef, useState } from 'react';
import { Textarea, type TextareaProps } from '@fluentui/react-components';

type Props = Omit<TextareaProps, 'value' | 'onChange' | 'defaultValue'> & { value: string; onText: (text: string) => void; smooth: boolean };

export const SmoothTextarea = forwardRef<HTMLTextAreaElement, Props>(function SmoothTextarea({ value, onText, smooth, ...rest }, ref) {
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

  return (
    <Textarea
      {...rest}
      ref={ref}
      value={smooth ? local : value}
      onChange={(_, d) => {
        shown.current = d.value;
        setLocal(d.value);
        if (!smooth) {
          onText(d.value);
          return;
        }
        own.current.push(d.value);
        startTransition(() => onText(d.value));
      }}
    />
  );
});
