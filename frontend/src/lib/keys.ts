/* Whether a key press belongs to an input method still building a word
 * (Japanese, Chinese, Korean…). The Enter that confirms the word is such a
 * press, and boxes that act on Enter sent, saved or opened half a word with it.
 * keyCode 229 is what Safari and some IMEs report instead of isComposing. */
export function isComposing(e: { nativeEvent?: KeyboardEvent; isComposing?: boolean; keyCode?: number }): boolean {
  const native = e.nativeEvent ?? e;
  return Boolean(native.isComposing) || native.keyCode === 229;
}
