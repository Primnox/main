import { IS_WEB } from './platform';

/* Two models share the name. On the web the beta profile's saved id, typesafe/jev-router, means
 * "Jev decides and Primnox picks" (web/client/src/model/jev.ts) and is never sent. On the desktop
 * that id really is OpenRouter's router, and jev-1.13 is the one that decides (models/jev.py). */
export const JEV_WEB = 'typesafe/jev-router';
export const JEV_DECIDES = 'typesafe/jev-1.13';

/** Whether Jev reads each message and Primnox picks the model for it. */
export const jevDecides = (model: string): boolean => (IS_WEB ? model === JEV_WEB : model === JEV_DECIDES);

/** What to call a Jev model, or null for any other. */
export const jevName = (model: string): string | null =>
  model === JEV_DECIDES ? 'Jev 1.13' : model === JEV_WEB ? (IS_WEB ? 'Jev' : 'Jev Router') : null;
