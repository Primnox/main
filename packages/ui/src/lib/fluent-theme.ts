/* Primnox's Fluent v9 theme.
 *
 * Deliberately thin: a brand ramp, and nothing else. createDarkTheme /
 * createLightTheme derive every other token — neutrals, strokes, typography —
 * from Fluent's own definitions, so the app looks like Fluent UI rather than
 * like a dark app that happens to import Fluent components.
 *
 * This file used to also override nine neutral tokens and the font, to repaint
 * Fluent's near-black greys as the navy from the product board and swap Segoe
 * for Inter. That is what made the result stop reading as Fluent: the neutrals
 * are most of what you actually see on screen, so replacing them replaces the
 * design language. The board is still the reference for layout and for which
 * screens exist — just not for repainting Fluent's surfaces.
 *
 * The ramp comes from Microsoft's real Fluent Theme Designer, seeded from a
 * visual read of that board (#3868e0). The seed is approximate; the generation
 * process is not. If an exact brand hex ever lands, re-run the Designer with it
 * and replace the ramp wholesale — that is the only value in this file that
 * should ever be hand-maintained.
 */
import { createDarkTheme, createLightTheme, type BrandVariants, type Theme } from '@fluentui/react-components';

export const primnoxBrandRamp: BrandVariants = {
  10: '#020205',
  20: '#141625',
  30: '#1C2342',
  40: '#232E5B',
  50: '#283975',
  60: '#2D4590',
  70: '#3151AC',
  80: '#355EC9',
  90: '#3F6BE1',
  100: '#5C79E5',
  110: '#7387E8',
  120: '#8896EC',
  130: '#9BA5EF',
  140: '#AEB4F2',
  150: '#C0C4F5',
  160: '#D2D4F8',
};

export const primnoxDarkTheme: Theme = createDarkTheme(primnoxBrandRamp);

export const primnoxLightTheme: Theme = createLightTheme(primnoxBrandRamp);
