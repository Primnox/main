/* What to call the beta credit's model. Testers see which model answers, not how it is paid for: the
 * profile is named "Primnox beta credit" (web/client/src/model/testerCredit.ts), and that name says
 * nothing about who replies. */
const BETA_PROFILE = 'Primnox beta credit';
const NAMES: Record<string, string> = { 'deepseek/deepseek-v4.1-flash-1214': 'DeepSeek V4.1 Flash' };

/** The name to show for a saved model: the model itself for the beta credit, else the profile's own name. */
export const shownName = (p: { name: string; model: string }): string => (p.name === BETA_PROFILE ? NAMES[p.model] ?? p.model : p.name);
