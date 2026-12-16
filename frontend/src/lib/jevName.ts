import { IS_WEB } from './platform';

/* Two models share the name. On the web the beta profile's saved id, typesafe/jev-router, means
 * "Jev decides and Primnox picks" (web/client/src/model/jev.ts) and is never sent. On the desktop
 * that id really is OpenRouter's router, and Jev itself is the one that decides (models/jev.py). */
export const JEV_WEB = 'typesafe/jev-router';
const DECIDES = /^~?typesafe\/jev-(latest|[\d.]+)$/;

/** Whether Jev reads each message and Primnox picks the model for it. */
export const jevDecides = (model: string): boolean => (IS_WEB ? model === JEV_WEB : DECIDES.test(model));

/** What to call a Jev model, or null for any other. */
export const jevName = (model: string): string | null =>
  model === '~typesafe/jev-latest' ? 'Jev' : DECIDES.test(model) ? `Jev ${model.split('-')[1]}` : model === JEV_WEB ? (IS_WEB ? 'Jev' : 'Jev Router') : null;
