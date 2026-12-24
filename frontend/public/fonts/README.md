# The app's typeface

**DM Sans**, in three files: one variable file for every weight, its extended Latin letters, and the italic.
`src/styles/type.css` loads them. They come with the app, so no launch asks a font host for anything, and the app looks the
same without a network. Indian scripts and whatever else DM Sans has no letters for come from the system, named in the
theme's font list (`packages/ui/src/lib/fluent-theme.ts`).

The two fonts for easier reading (Atkinson Hyperlegible, OpenDyslexic) come from their npm packages and are loaded only when
someone picks them (`src/app/easyReading.ts`). The documentation's own fonts are in `documentation/assets/fonts/`.

DM Sans is © The DM Sans Project Authors, under the SIL Open Font License 1.1 (`OFL.txt`).
