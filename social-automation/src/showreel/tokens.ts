// Primnox V2 "Tactical Telemetry" tokens (see /DESIGN.md) + the showreel's
// master clock. Everything is cut to a 120 BPM grid: one beat = 30 frames.

export const C = {
  bg: "#0A0A0A", // deactivated CRT, never pure black
  panel: "#121212", // tactical-dim
  text: "#EAEAEA", // white phosphor
  muted: "rgba(234,234,234,0.62)",
  faint: "rgba(234,234,234,0.5)", // the /50 contrast floor
  hair: "rgba(234,234,234,0.16)",
  ghost: "rgba(234,234,234,0.07)",
  red: "#FF2A2A", // hazard red as text
  redLine: "#E61919", // hazard red as structure
  green: "#4AF626", // terminal green: reachable / healthy only
};

export const DISPLAY = "PX Syne";
export const MONO = "PX Mono";

export const W = 1920;
export const H = 1080;
export const FPS = 60;
export const BEAT = 30; // frames per beat at 120 BPM
export const DURATION = 900; // 15.0 s

// Scene cut points (global frames). All land on the beat grid.
export const CUT = {
  boot: 0,
  logo: 90,
  scrub: 210,
  sandbox: 390,
  local: 540,
  verify: 690,
  outro: 780,
  end: DURATION,
};

export const SCENE_LABELS: { at: number; label: string }[] = [
  { at: CUT.boot, label: "BOOT" },
  { at: CUT.logo, label: "IDENT" },
  { at: CUT.scrub, label: "SCRUB" },
  { at: CUT.sandbox, label: "SANDBOX" },
  { at: CUT.local, label: "ROUTE" },
  { at: CUT.verify, label: "VERIFY" },
  { at: CUT.outro, label: "END" },
];

// Page gutters.
export const GUTTER = 120;
export const HUD_INSET = 48;

// Big headline metrics shared by every claim scene.
export const HEAD_SIZE = 104;
export const HEAD_TOP = 190;
export const KICKER_TOP = 150;

// Syne 800 advances in em, tracking (-0.033em) included — measured from the
// vendored variable font instanced at wght=800. Used where a layout has to
// know a word's width before the browser lays it out.
export const SYNE_EM = {
  P: 1.144,
  RIMNOX: 6.804,
  period: 0.24, // the 0.19em square + 0.05em gap
};
