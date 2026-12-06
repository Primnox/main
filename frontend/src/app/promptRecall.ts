/* Up in an empty composer brings back your last message, to fix a typo or
   ask again with a change, as a shell does. Only when the box is empty: in
   text, Up moves the caret, and with a menu open it moves through the menu.
   Prompts Primnox wrote for you (Continue, the summary request, a start-screen
   suggestion) are skipped: recalling one would surprise. */

export function lastPrompt(texts: readonly string[], skip: readonly string[] = []): string | null {
  for (let i = texts.length - 1; i >= 0; i--) {
    const t = texts[i]?.trim();
    if (t && !skip.includes(t)) return texts[i];
  }
  return null;
}

export function wantsRecall(
  e: { key: string; shiftKey: boolean; altKey: boolean; ctrlKey: boolean; metaKey: boolean },
  draft: string,
): boolean {
  return e.key === 'ArrowUp' && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey && draft === '';
}
