/* Esc stops the running reply from anywhere in a Code session, as in Claude
 * Code, not only from the message box. Before this, Esc did nothing once the
 * focus had moved: a click on a step, the transcript or the background bar
 * left it on something that doesn't listen (reported 2026-12-20).
 *
 * Esc is left alone where it already means something else: a text field
 * (a comment, the terminal's own input, the message box, which stops the reply
 * itself), and anything open on top: a dialog, a menu, a list of choices. */

const EDITABLE = 'input, textarea, select, [contenteditable=""], [contenteditable="true"]';
const ON_TOP = '[role="dialog"], [role="alertdialog"], [role="menu"], [role="listbox"]';

export function escapeStopsReply(e: Pick<KeyboardEvent, 'key' | 'defaultPrevented' | 'isComposing' | 'target'>, doc: Document = document): boolean {
  if (e.key !== 'Escape' || e.defaultPrevented || e.isComposing) return false;
  const target = e.target instanceof Element ? e.target : null;
  if (target?.closest(EDITABLE) || target?.closest(ON_TOP)) return false;
  // Something open on top that the focus never reached still owns Esc.
  return doc.querySelector(ON_TOP) === null;
}
