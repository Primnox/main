// 13.00 → 15.00  End card. The red flood from VERIFY compresses into the
// period while the camera pulls back out of the P's counter. "P." — the app
// mark — then RIMNOX slides out from behind the P, pushing the dot along until
// it lands after the X. Tagline, recap, hold, and the CRT switches off.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, DISPLAY, H, MONO, SYNE_EM, W } from "../tokens";
import { EXPO_OUT, IN_OUT, LINEAR, scramble, tween } from "../motion";
import { monoLabel } from "../components";

const SIZE = 190;
const LINE = SIZE * 0.9;
// Baseline offset inside a 0.9 line box: half-leading + ascent (925/1000).
const BASELINE = SIZE * ((0.9 - 1.2) / 2 + 0.925);
const ROW_TOP = H / 2 - LINE / 2 - 50;
const DOT = SIZE * 0.19;

const RECAP = ["SCRUBBED", "SANDBOXED", "LOCAL", "VERIFIED"];

export const Outro: React.FC = () => {
  const t = useCurrentFrame();

  // Unfurl RIMNOX out from behind the P.
  const u = tween(t, 16, 38, EXPO_OUT);
  const pW = SYNE_EM.P * SIZE;
  const rimW = SYNE_EM.RIMNOX * SIZE * u;
  const rowW = pW + rimW + SYNE_EM.period * SIZE;
  const rowLeft = W / 2 - rowW / 2;

  const dotX = rowLeft + pW + rimW + 0.05 * SIZE;
  const dotY = ROW_TOP + BASELINE - DOT;

  // Camera: pull back, pivoting on the period so the dot holds still while
  // the P comes back to meet it.
  const pull = tween(t, 2, 30, EXPO_OUT);
  const zoom = 16 - 15 * pull;
  const originX = dotX + DOT / 2;
  const originY = dotY + DOT / 2;

  // Red field compresses into the dot.
  const c = tween(t, 0, 12, IN_OUT);
  const fx = dotX * c;
  const fy = dotY * c;
  const fw = W + (DOT - W) * c;
  const fh = H + (DOT - H) * c;
  const landed = t - 12;
  const squash =
    landed >= 0 && landed < 14
      ? Math.exp(-landed / 3) * Math.cos(landed * 0.9)
      : 0;

  const tagP = tween(t, 30, 50, LINEAR);

  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          inset: 0,
          transform: `scale(${zoom})`,
          transformOrigin: `${originX}px ${originY}px`,
        }}
      >
        <div
          style={{
            position: "absolute",
            left: rowLeft,
            top: ROW_TOP,
            height: LINE,
            display: "flex",
            fontFamily: DISPLAY,
            fontWeight: 800,
            fontSize: SIZE,
            lineHeight: 0.9,
            letterSpacing: "-0.033em",
            color: C.text,
            whiteSpace: "pre",
          }}
        >
          <span>P</span>
          <span style={{ width: rimW, overflow: "hidden", display: "flex" }}>
            <span style={{ transform: `translateX(${-(1 - u) * 30}px)` }}>
              RIMNOX
            </span>
          </span>
        </div>
      </div>

      {/* the dot / the collapsing field */}
      <div
        style={{
          position: "absolute",
          left: fx,
          top: fy,
          width: fw,
          height: fh,
          background: C.redLine,
          transformOrigin: "50% 100%",
          transform: `scale(${1 + squash * 0.5}, ${1 - squash * 0.4})`,
        }}
      />

      {/* tagline */}
      <div
        style={{
          position: "absolute",
          left: 0,
          width: W,
          top: ROW_TOP + LINE + 56,
          textAlign: "center",
          fontFamily: MONO,
          fontSize: 26,
          fontWeight: 500,
          letterSpacing: "0.24em",
          color: C.text,
          whiteSpace: "pre",
        }}
      >
        {scramble("THE AI THAT ACTUALLY GIVES A DAMN", tagP, t, 7)}
        <span
          style={{
            display: "inline-block",
            width: 10,
            height: 10,
            marginLeft: 6,
            background: C.redLine,
            opacity: tagP >= 1 ? 1 : 0,
          }}
        />
      </div>

      {/* recap on eighth notes */}
      <div
        style={{
          position: "absolute",
          left: 0,
          width: W,
          top: ROW_TOP + LINE + 132,
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          gap: 26,
          ...monoLabel(15),
        }}
      >
        {RECAP.map((w, i) => {
          const at = 44 + i * 7.5;
          return (
            <React.Fragment key={w}>
              {i > 0 ? (
                <span
                  style={{
                    width: 6,
                    height: 6,
                    background: C.redLine,
                    display: "inline-block",
                    opacity: t >= at ? 1 : 0,
                  }}
                />
              ) : null}
              <span style={{ opacity: t >= at ? 1 : 0 }}>
                {scramble(w, tween(t, at, at + 6, LINEAR), t, i)}
              </span>
            </React.Fragment>
          );
        })}
      </div>

      <div
        style={{
          position: "absolute",
          left: 0,
          width: W,
          top: 900,
          textAlign: "center",
          ...monoLabel(14, C.faint),
        }}
      >
        {scramble(
          "PRIMNOX.GITHUB.IO  ·  WINDOWS BETA",
          tween(t, 56, 72, LINEAR),
          t,
          3,
        )}
      </div>
    </AbsoluteFill>
  );
};
