import { memo } from 'react';

/* A part of a long list that is finished: drawn once, and again only when something it
 * shows changes. Every piece of a streaming reply re-renders the chat, and with it every
 * message above, each with a dozen buttons and menus. In an 80-message chat at a quarter
 * of the CPU, this is twice as many frames while a reply is written (135 to 255 in 4.5 s,
 * measured 2026-12-16).
 *
 * `deps` is everything `render` reads that can change, except functions: those kept from
 * the last drawing still do their work. While `frozen` is false it always draws. */
type Props = { frozen: boolean; deps: readonly unknown[]; render: () => JSX.Element };

export const Frozen = memo(
  function Frozen({ render }: Props) {
    return render();
  },
  (was, now) =>
    was.frozen && now.frozen && was.deps.length === now.deps.length && was.deps.every((d, i) => Object.is(d, now.deps[i])),
);
