/* What to call the beta credit's model. Testers see which model answers, not how it is paid for: the
 * profile is named "Primnox beta credit" (web/client/src/model/testerCredit.ts), and that name says
 * nothing about who replies. */
const BETA_PROFILE = 'Primnox beta credit';
const NAMES: Record<string, string> = { 'deepseek/deepseek-v4.1-flash-1214': 'DeepSeek V4.1 Flash' };

/** The name to show for a saved model: the model itself for the beta credit, else the profile's own name. */
export const shownName = (p: { name: string; model: string }): string => (p.name === BETA_PROFILE ? NAMES[p.model] ?? p.model : p.name);

/** A model's id without who made it: "claude-sonnet-5.6" of "anthropic/claude-sonnet-5.6". */
export const shortModel = (id: string): string => id.split('/').pop() || id;

/** Fired on window when the model in use, or what there is to choose from, changes; `detail` is the profile's name. */
export const MODEL_CHANGED = 'pnx:model-changed';
export const modelChanged = (name?: string) => window.dispatchEvent(new CustomEvent(MODEL_CHANGED, { detail: name }));
/** Calls `look` then, and when the window is come back to: a phone or the terminal can switch the model too. */
export function onModelChange(look: () => void): () => void {
  window.addEventListener(MODEL_CHANGED, look);
  window.addEventListener('focus', look);
  return () => {
    window.removeEventListener(MODEL_CHANGED, look);
    window.removeEventListener('focus', look);
  };
}
