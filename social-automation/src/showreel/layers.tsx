// Global layers that live across every scene: the blueprint grid, the HUD
// frame, and the CRT substrate (scanlines + grain) laid over everything.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, CUT, DURATION, FPS, H, HUD_INSET, SCENE_LABELS, W } from "./tokens";
import { EXPO_OUT, WHIP, flicker, hash, pad, scramble, tween } from "./motion";
import { Crosshair, monoLabel } from "./components";

// ── Camera ────────────────────────────────────────────────────────────────
// The only lateral camera move is the whip pan between SCRUB and SANDBOX.
export const WHIP_START = CUT.sandbox - 16;
export const WHIP_END = CUT.sandbox + 2;

export const whipX = (frame: number) =>
  -W * tween(frame, WHIP_START, WHIP_END, WHIP);

/** Horizontal speed of the whip in px/frame, used to size the motion blur. */
export const whipSpeed = (frame: number) =>
  Math.abs(whipX(frame) - whipX(frame - 1));

/** Directional motion blur: an SVG filter blurring on the x axis only. */
export const HBlur: React.FC<{ id: string; amount: number }> = ({
  id,
  amount,
}) => (
  <svg width={0} height={0} style={{ position: "absolute" }}>
    <defs>
      <filter
        id={id}
        x="-20%"
        y="0%"
        width="140%"
        height="100%"
        colorInterpolationFilters="sRGB"
      >
        <feGaussianBlur stdDeviation={`${amount} 0`} />
      </filter>
    </defs>
  </svg>
);

// ── Blueprint grid ────────────────────────────────────────────────────────
const STEP = 120;

export const Blueprint: React.FC = () => {
  const frame = useCurrentFrame();
  const shift = ((whipX(frame) % STEP) + STEP) % STEP;
  const blur = whipSpeed(frame) * 0.35;
  const fadeOut = 1 - tween(frame, CUT.outro - 4, CUT.outro, (x) => x);
  const lines: React.ReactNode[] = [];

  for (let k = -1; k <= W / STEP + 1; k++) {
    const x = k * STEP + shift;
    const d = Math.abs(k * STEP - W / 2) / STEP;
    const p = tween(frame, 22 + d * 2, 40 + d * 2, EXPO_OUT);
    lines.push(
      <div
        key={`v${k}`}
        style={{
          position: "absolute",
          left: x,
          top: H / 2 - (H / 2) * p,
          width: 1,
          height: H * p,
          background: C.ghost,
        }}
      />,
    );
  }
  for (let k = 0; k <= H / STEP; k++) {
    const y = k * STEP + 60;
    const d = Math.abs(y - H / 2) / STEP;
    const p = tween(frame, 24 + d * 2, 44 + d * 2, EXPO_OUT);
    lines.push(
      <div
        key={`h${k}`}
        style={{
          position: "absolute",
          top: y,
          left: W / 2 - (W / 2) * p,
          height: 1,
          width: W * p,
          background: C.ghost,
        }}
      />,
    );
  }
  const marks: React.ReactNode[] = [];
  for (let i = 1; i < W / STEP; i++) {
    for (let j = 0; j <= H / STEP; j++) {
      if (hash(i * 31 + j * 7) < 0.86) continue;
      const cx = i * STEP + shift;
      const cy = j * STEP + 60;
      const d = Math.hypot(cx - W / 2, cy - H / 2) / 200;
      marks.push(
        <Crosshair
          key={`c${i}-${j}`}
          x={cx}
          y={cy}
          size={12}
          opacity={0.3 * flicker(frame, 34 + d * 3, i + j)}
        />,
      );
    }
  }

  return (
    <AbsoluteFill
      style={{
        opacity: fadeOut,
        filter: blur > 0.5 ? "url(#grid-blur)" : undefined,
      }}
    >
      <HBlur id="grid-blur" amount={blur} />
      {lines}
      {marks}
    </AbsoluteFill>
  );
};

// ── HUD ───────────────────────────────────────────────────────────────────
const sceneIndex = (frame: number) => {
  let idx = 0;
  for (let i = 0; i < SCENE_LABELS.length; i++)
    if (frame >= SCENE_LABELS[i].at) idx = i;
  return idx;
};

const Bracket: React.FC<{ corner: 0 | 1 | 2 | 3; p: number }> = ({
  corner,
  p,
}) => {
  const arm = 36 * p;
  const left = corner === 0 || corner === 3;
  const top = corner === 0 || corner === 1;
  const x = left ? HUD_INSET : W - HUD_INSET;
  const y = top ? HUD_INSET : H - HUD_INSET;
  return (
    <>
      <div
        style={{
          position: "absolute",
          left: left ? x : x - arm,
          top: top ? y : y - 2,
          width: arm,
          height: 2,
          background: C.text,
          opacity: 0.6,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: left ? x : x - 2,
          top: top ? y : y - arm,
          width: 2,
          height: arm,
          background: C.text,
          opacity: 0.6,
        }}
      />
    </>
  );
};

export const Hud: React.FC = () => {
  const frame = useCurrentFrame();
  const on = flicker(frame, 18, 5);
  const bracket = tween(frame, 16, 34, EXPO_OUT);
  const idx = sceneIndex(frame);
  const scene = SCENE_LABELS[idx];
  const labelP = tween(frame, scene.at, scene.at + 12, (x) => x);
  const secs = frame / FPS;
  const label = `[ ${pad(idx + 1, 2)} / ${pad(SCENE_LABELS.length, 2)} ]  ${scene.label}`;

  const barX0 = 360;
  const barX1 = W - 560;
  const barW = barX1 - barX0;
  const fill = frame / DURATION;

  return (
    <AbsoluteFill style={{ opacity: on }}>
      {([0, 1, 2, 3] as const).map((c) => (
        <Bracket key={c} corner={c} p={bracket} />
      ))}
      <div
        style={{
          position: "absolute",
          left: HUD_INSET + 30,
          top: HUD_INSET + 14,
          ...monoLabel(14),
        }}
      >
        {scramble(
          "UNIT / PRIMNOX-V2 · REV 2.0",
          tween(frame, 20, 40, (x) => x),
          frame,
          9,
        )}
      </div>
      <div
        style={{
          position: "absolute",
          right: HUD_INSET + 30,
          top: HUD_INSET + 14,
          ...monoLabel(14, C.text),
        }}
      >
        {scramble(label, labelP, frame, idx)}
      </div>
      <div
        style={{
          position: "absolute",
          left: HUD_INSET + 30,
          bottom: HUD_INSET + 12,
          ...monoLabel(14),
        }}
      >
        {`T+${pad(secs, 2)}.${pad(frame % FPS, 2)}`}
        <span style={{ opacity: 0.6 }}>{`   F ${pad(frame, 3)}`}</span>
      </div>
      <div
        style={{
          position: "absolute",
          right: HUD_INSET + 30,
          bottom: HUD_INSET + 12,
          display: "flex",
          alignItems: "center",
          gap: 12,
          ...monoLabel(14),
        }}
      >
        <span
          style={{
            width: 9,
            height: 9,
            background: C.green,
            display: "inline-block",
          }}
        />
        LOOPBACK 127.0.0.1:4109
      </div>
      {/* timeline */}
      <div
        style={{
          position: "absolute",
          left: barX0,
          top: H - HUD_INSET - 20,
          width: barW,
          height: 1,
          background: C.hair,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: barX0,
          top: H - HUD_INSET - 21,
          width: barW * fill,
          height: 3,
          background: C.redLine,
        }}
      />
      {SCENE_LABELS.map((s, i) => (
        <div
          key={s.label}
          style={{
            position: "absolute",
            left: barX0 + (s.at / DURATION) * barW,
            top: H - HUD_INSET - 27,
            width: 1,
            height: 14,
            background: i <= idx ? C.text : C.hair,
          }}
        />
      ))}
    </AbsoluteFill>
  );
};

// ── Substrate ────────────────────────────────────────────────────────────
// Scanlines and grain never move (DESIGN.md: "a scanline you notice has
// stopped being a substrate and started being an effect").
export const Substrate: React.FC = () => (
  <AbsoluteFill style={{ pointerEvents: "none" }}>
    <AbsoluteFill
      style={{
        backgroundImage:
          "repeating-linear-gradient(to bottom, rgba(0,0,0,0) 0px, rgba(0,0,0,0) 3px, rgba(0,0,0,0.22) 3px, rgba(0,0,0,0.22) 4px)",
      }}
    />
    <svg
      width={W}
      height={H}
      style={{
        position: "absolute",
        inset: 0,
        opacity: 0.05,
        mixBlendMode: "overlay",
      }}
    >
      <filter id="grain">
        <feTurbulence
          type="fractalNoise"
          baseFrequency="0.85"
          numOctaves={2}
          stitchTiles="stitch"
        />
        <feColorMatrix type="saturate" values="0" />
      </filter>
      <rect width="100%" height="100%" filter="url(#grain)" />
    </svg>
  </AbsoluteFill>
);
