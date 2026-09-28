// Standalone entry for the showreel. Kept separate from src/index.ts so it
// renders fully offline: the shorts pipeline pulls Google Fonts at runtime,
// the showreel only uses the faces vendored in public/showreel/fonts.
import { registerRoot } from "remotion";
import { ShowreelRoot } from "./Root";

registerRoot(ShowreelRoot);
