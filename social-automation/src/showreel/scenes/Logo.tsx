// 01.50 → 03.50  Ident. Hard cut on the downbeat: the wordmark slams up out
// of its masks, the dot drops back in from above and lands as the period,
// capabilities scroll past — then the whole frame slices apart.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, DISPLAY, H, MONO, W } from "../tokens";
import {
  EXPO_IN,
  EXPO_OUT,
  QUART_IN,
  WHIP,
  scramble,
  shake,
  tween,
} from "../motion";
import { MaskUp } from "../components";

const WORD = "PRIMNOX";
const SIZE = 190;
const DOT_LAND = 12;
export const LOGO_EXIT = 96;

const CAPS = [
  "CONVERSATIONS",
  "PERSISTENT MEMORY",
  "DOCUMENT INGESTION",
  "KNOWLEDGE GRAPH",
  "SANDBOXED PYTHON / NODE / SHELL",
  "INCOGNITO — WRITES NOTHING",
  "LOCAL MODELS",
  "ANY PROVIDER",
];

const Mark: React.FC<{ t: number }> = ({ t }) => {
  // Dot: falls with gravity, lands, squashes, settles.
  const fall = tween(t, 0, DOT_LAND, EXPO_IN);
  const dropY = (1 - fall) * -900;
  const land = t - DOT_LAND;
  const squash = land < 0 ? 0 : Math.exp(-land / 3) * Math.cos(land * 0.9);
  const dotSX = land < 0 ? 0.7 : 1 + squash * 0.6;
  const dotSY = land < 0 ? 1.8 : 1 - squash * 0.5;

  const zoom = 1.16 - 0.16 * tween(t, 0, 60, EXPO_OUT);
  const tag = tween(t, 22, 50, EXPO_OUT);

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        top: 0,
        width: W,
        height: H,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        transform: `scale(${zoom})`,
      }}
    >
      <div
        style={{
          fontFamily: DISPLAY,
          fontWeight: 800,
          fontSize: SIZE,
          lineHeight: 0.9,
          letterSpacing: "-0.033em",
          color: C.text,
          whiteSpace: "pre",
          marginTop: -60,
        }}
      >
        {WORD.split("").map((ch, i) => (
          <MaskUp key={i} progress={tween(t, i * 1.6, i * 1.6 + 16, EXPO_OUT)}>
            {ch}
          </MaskUp>
        ))}
        <span
          style={{
            display: "inline-block",
            width: "0.19em",
            height: "0.19em",
            marginLeft: "0.05em",
            background: C.redLine,
            transformOrigin: "50% 100%",
            transform: `translateY(${dropY}px) scale(${dotSX}, ${dotSY})`,
          }}
        />
      </div>

      {/* tagline rail */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 28,
          marginTop: 54,
          fontFamily: MONO,
          fontSize: 20,
          fontWeight: 500,
          letterSpacing: "0.22em",
          color: C.text,
          whiteSpace: "pre",
        }}
      >
        <span>
          {scramble(
            "[ PERSONAL AI ENVIRONMENT ]",
            tween(t, 20, 38, (x) => x),
            t,
            1,
          )}
        </span>
        <span
          style={{
            width: 360 * tag,
            height: 1,
            background: C.redLine,
            display: "inline-block",
          }}
        />
        <span style={{ color: C.muted }}>
          {scramble(
            "[ RUNS ON YOUR OWN MACHINE ]",
            tween(t, 28, 46, (x) => x),
            t,
            2,
          )}
        </span>
      </div>
    </div>
  );
};

const Marquee: React.FC<{ t: number }> = ({ t }) => {
  const enter = tween(t, 30, 46, EXPO_OUT);
  const leave = tween(t, LOGO_EXIT + 2, LOGO_EXIT + 16, QUART_IN);
  const y = H - 230 + (1 - enter) * 90 + leave * 340;
  const text = CAPS.join("   ■   ") + "   ■   ";
  const scroll = -(t * 7) % 2400;
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        top: y,
        width: W,
        height: 64,
        background: C.panel,
        borderTop: `1px solid ${C.hair}`,
        borderBottom: `1px solid ${C.hair}`,
        overflow: "hidden",
        opacity: enter,
      }}
    >
      <div
        style={{
          position: "absolute",
          top: 0,
          left: scroll,
          height: 64,
          display: "flex",
          alignItems: "center",
          fontFamily: MONO,
          fontSize: 19,
          fontWeight: 500,
          letterSpacing: "0.2em",
          color: C.muted,
          whiteSpace: "pre",
        }}
      >
        {[0, 1, 2].map((k) => (
          <span key={k}>
            {text.split("■").map((part, i, arr) => (
              <React.Fragment key={i}>
                {part}
                {i < arr.length - 1 ? (
                  <span style={{ color: C.red }}>■</span>
                ) : null}
              </React.Fragment>
            ))}
          </span>
        ))}
      </div>
    </div>
  );
};

const SLICES = 9;

export const Logo: React.FC = () => {
  const t = useCurrentFrame();
  const s = shake(t, 0, 22, 26);
  const flash = t < 3 ? 1 : 0;

  // Ghost outline wordmark drifting behind, for depth.
  const ghostX = 260 - t * 4.2;

  const exiting = t >= LOGO_EXIT;
  const band = H / SLICES;

  return (
    <AbsoluteFill
      style={{ transform: `translate(${s.x}px, ${s.y}px) rotate(${s.r}deg)` }}
    >
      <div
        style={{
          position: "absolute",
          left: ghostX,
          top: H / 2 - 430,
          fontFamily: DISPLAY,
          fontWeight: 800,
          fontSize: 860,
          lineHeight: 1,
          letterSpacing: "-0.04em",
          color: "transparent",
          WebkitTextStroke: `1.5px rgba(234,234,234,0.07)`,
          whiteSpace: "pre",
          opacity:
            tween(t, 2, 20, EXPO_OUT) *
            (1 - tween(t, LOGO_EXIT, LOGO_EXIT + 10, QUART_IN)),
        }}
      >
        PRIMNOX
      </div>

      {exiting ? (
        Array.from({ length: SLICES }).map((_, i) => {
          const d = i % 2 === 0 ? -1 : 1;
          const p = tween(
            t,
            LOGO_EXIT + Math.abs(i - SLICES / 2) * 1.2,
            LOGO_EXIT + 14 + Math.abs(i - SLICES / 2) * 1.2,
            WHIP,
          );
          return (
            <div
              key={i}
              style={{
                position: "absolute",
                inset: 0,
                clipPath: `inset(${i * band}px 0 ${H - (i + 1) * band}px 0)`,
                transform: `translateX(${d * p * 2100}px)`,
              }}
            >
              <Mark t={t} />
            </div>
          );
        })
      ) : (
        <Mark t={t} />
      )}

      <Marquee t={t} />

      {/* downbeat flash */}
      <AbsoluteFill style={{ background: C.redLine, opacity: flash }} />
    </AbsoluteFill>
  );
};
