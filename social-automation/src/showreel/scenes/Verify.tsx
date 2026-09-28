// 11.50 → 13.00  "Verified runtime. Not vibes." The fastest scene: five test
// layers fill in a diagonal wave, the failure modes the spec covers tick off
// on sixteenths, then the matrix floods red into the end card.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, CUT, GUTTER, H, W } from "../tokens";
import { EXPO_IN, flicker, hash, tween } from "../motion";
import { Decode, Glitch, Headline, monoLabel } from "../components";

// Layer names from backend/tests (see .claude/skills/testing/SKILL.md).
const LAYERS = [
  "L0  CONTRACTS",
  "L1  UNIT",
  "L2  HTTP · INTEGRATION",
  "L3  SCENARIOS",
  "L4  CHAOS",
];
// The runtime behaviours CRS/1.0 is verified against (PRODUCT.md).
const CHECKS = [
  "FAILURE STATES",
  "CANCELLATION",
  "CRASH RECOVERY",
  "RECONNECT REPLAY",
];

const COLS = 50;
const CELL = 20;
const CGAP = 6;
const GX = 480;
const GY = 486;
const ROW = 48;

const fillAt = (r: number, c: number) =>
  8 + c * 0.9 + r * 2.5 + hash(r * 97 + c) * 3;
const floodAt = (r: number, c: number) => 66 + c * 0.28 + Math.abs(r - 2) * 1.2;

export const Verify: React.FC = () => {
  const t = useCurrentFrame();
  const dur = CUT.outro - CUT.verify;

  const wipe = tween(t, dur - 7, dur, EXPO_IN);

  const cells: React.ReactNode[] = [];
  for (let r = 0; r < LAYERS.length; r++) {
    for (let c = 0; c < COLS; c++) {
      const at = fillAt(r, c);
      const filled = t >= at;
      const lead = t >= at && t < at + 2;
      const flooded = t >= floodAt(r, c);
      cells.push(
        <div
          key={`${r}-${c}`}
          style={{
            position: "absolute",
            left: GX + c * (CELL + CGAP),
            top: GY + r * ROW,
            width: CELL,
            height: CELL,
            background:
              flooded || lead ? C.redLine : filled ? C.text : "transparent",
            opacity: flooded || lead ? 1 : filled ? 0.82 : 1,
            border: filled || flooded ? "none" : `1px solid ${C.hair}`,
            boxSizing: "border-box",
          }}
        />,
      );
    }
  }

  const rowDone = (r: number) =>
    t >= Math.max(...Array.from({ length: COLS }, (_, c) => fillAt(r, c)));

  const body = (
    <AbsoluteFill>
      <Headline
        frame={t}
        kicker="[ 04 ]  CRS/1.0 · NORMATIVE SPEC · LAYERED SUITE"
        kickerAt={0}
        lines={[
          { text: "VERIFIED RUNTIME", dot: true, at: 0 },
          { text: "NOT VIBES", dot: true, at: 6 },
        ]}
      />

      {LAYERS.map((l, r) => (
        <div
          key={l}
          style={{
            position: "absolute",
            left: GUTTER,
            top: GY + r * ROW - 1,
            display: "flex",
            alignItems: "center",
            gap: 14,
            ...monoLabel(15, rowDone(r) ? C.text : C.muted),
            opacity: flicker(t, 2 + r * 2, r),
          }}
        >
          <span
            style={{
              width: 10,
              height: 10,
              display: "inline-block",
              background: rowDone(r) ? C.text : "transparent",
              border: rowDone(r) ? "none" : `1px solid ${C.muted}`,
            }}
          />
          {l}
        </div>
      ))}
      {cells}

      <div
        style={{
          position: "absolute",
          left: GUTTER,
          top: GY + LAYERS.length * ROW + 42,
          display: "flex",
          gap: 56,
        }}
      >
        {CHECKS.map((c, i) => {
          const at = 36 + i * 7.5;
          const on = t >= at;
          return (
            <div
              key={c}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 14,
                ...monoLabel(16, on ? C.text : C.faint),
              }}
            >
              <span
                style={{
                  width: 14,
                  height: 14,
                  display: "inline-block",
                  background: on ? C.redLine : "transparent",
                  border: on ? "none" : `1px solid ${C.muted}`,
                }}
              />
              <Decode
                text={c}
                frame={t}
                start={at - 6}
                dur={10}
                seed={60 + i}
              />
            </div>
          );
        })}
      </div>

      {/* flood into the end card */}
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: W * wipe,
          height: H,
          background: C.redLine,
        }}
      />
    </AbsoluteFill>
  );

  return (
    <Glitch t={t} start={0} end={4}>
      {body}
    </Glitch>
  );
};
