/* `!npm test` in the Code box: a command to run as typed (coding/routes.py `run_typed_command`).
 * A lone "!", "!!" or "! " is not one, and neither is "!important" in the middle of a sentence:
 * only a message that starts with "!" and a command. */
export function typedCommand(text: string): string | null {
  const m = /^!(?!!)\s*(\S[\s\S]*)$/.exec(text.trim());
  return m ? m[1].trim() : null;
}
