// Self-hosted brand faces (copied from frontend/public/fonts, OFL 1.1).
// Loaded from public/ rather than Google Fonts so the render works offline,
// the same reason the desktop app vendors them.
import {
  cancelRender,
  continueRender,
  delayRender,
  staticFile,
} from "remotion";
import { DISPLAY, MONO } from "./tokens";

const faces: { family: string; file: string; weight: string }[] = [
  { family: DISPLAY, file: "syne-800-normal-latin.woff2", weight: "800" },
  // JetBrains Mono ships as a single variable file covering every weight.
  { family: MONO, file: "jetbrains-mono-latin.woff2", weight: "100 800" },
];

let loaded = false;

export const ensureShowreelFonts = () => {
  if (loaded || typeof document === "undefined") return;
  loaded = true;
  const handle = delayRender("Loading showreel fonts", {
    timeoutInMilliseconds: 90000,
    retries: 2,
  });
  Promise.all(
    faces.map(async ({ family, file, weight }) => {
      const face = new FontFace(
        family,
        `url(${staticFile(`showreel/fonts/${file}`)}) format("woff2")`,
        {
          weight,
          style: "normal",
          display: "block",
        },
      );
      await face.load();
      document.fonts.add(face);
    }),
  )
    .then(() => continueRender(handle))
    .catch((err) => cancelRender(err));
};
