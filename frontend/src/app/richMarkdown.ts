import { useEffect, useState } from 'react';

type Parts = typeof import('./richMarkdownParts');

/* Maths (KaTeX) and HTML in a reply, 770 KB between them, fetched for the first reply that has either, or once
 * nothing else is going on (App). Most replies have neither, and the first screen waited for both. */
let ready: Parts | null = null;
let asked: Promise<Parts> | null = null;

export const richMarkdown = {
  preload: () =>
    (asked ??= import('./richMarkdownParts').then(
      (m) => (ready = m),
      (e) => {
        // Offline for a moment: the next reply asks again.
        asked = null;
        throw e;
      },
    )),
};

/** Could this have maths or HTML in it? `$`, `\\(`, `\\[` and `<`; saying yes too often costs nothing but the fetch. */
export const wantsRich = (text: string) => /[<$]|\\[([]/.test(text);

/** The two plugins, or null until they are here. */
export function useRichMarkdown(wanted: boolean): Parts | null {
  const [parts, setParts] = useState(ready);
  useEffect(() => {
    if (!wanted || parts) return;
    let gone = false;
    richMarkdown.preload().then((m) => !gone && setParts(m), () => undefined);
    return () => {
      gone = true;
    };
  }, [wanted, parts]);
  return parts ?? ready;
}
