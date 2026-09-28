// 00:00 → 01.50  Power-on. The dot appears, tears open into a scanline,
// the unit self-tests, a reticle locks on — then the dot winds up and launches.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, GUTTER, H, MONO, W } from "../tokens";
import { EXPO_IN, EXPO_OUT, QUART_IN, flicker, tween, typed } from "../motion";
import { Dot } from "../components";

const LOG: { key: string; value: string; status: string; color: string }[] = [
  { key: "BIND", value: "127.0.0.1:4109", status: "OK", color: C.green },
  { key: "VAULT", value: "AES-256-GCM", status: "SEALED", color: C.text },
  { key: "SANDBOX", value: "APPCONTAINER", status: "ARMED", color: C.text },
  { key: "MODEL", value: "LOCAL", status: "RESIDENT", color: C.green },
  { key: "NETWORK", value: "", status: "NOT REQUIRED", color: C.red },
];
const LOG_START = 28;
const LOG_STEP = 8;

export const BOOT_LAUNCH = 84; // dot leaves frame upward

export const Boot: React.FC = () => {
  const f = useCurrentFrame();
  const cx = W / 2;
  const cy = H / 2;

  // CRT power-on: dot → horizontal tear → shutter opens.
  const dotVisible = f >= 4 && !(f >= 6 && f < 8);
  const tear = tween(f, 8, 22, EXPO_OUT);
  const tearFade = 1 - tween(f, 20, 30, (x) => x);
  const shutter = tween(f, 18, 34, EXPO_OUT);
  const shutterFade = 1 - tween(f, 30, 44, (x) => x);

  // Reticle closes on the dot.
  const lock = tween(f, 44, 70, EXPO_OUT);
  const ret = 190 - lock * 150;
  const retRot = (1 - lock) * 90;
  const retOn = flicker(f, 42, 2) * (1 - tween(f, 78, 82, (x) => x));

  // Anticipation squash, then launch straight up with stretch.
  const wind = tween(f, 72, BOOT_LAUNCH, EXPO_OUT);
  const launch = tween(f, BOOT_LAUNCH, BOOT_LAUNCH + 6, EXPO_IN);
  const launchPrev = tween(f - 1, BOOT_LAUNCH, BOOT_LAUNCH + 6, EXPO_IN);
  const dy = -launch * (cy + 200);
  const vy = -(launch - launchPrev) * (cy + 200);
  const size = 22;

  // Everything but the dot flickers out before the cut.
  const out =
    f >= 80 ? (f % 2 === 0 ? 0.2 : 0.7) * (1 - tween(f, 80, 88, (x) => x)) : 1;

  return (
    <AbsoluteFill>
      {/* horizontal tear */}
      <div
        style={{
          position: "absolute",
          left: cx - (W / 2) * tear,
          top: cy - 1,
          width: W * tear,
          height: 2,
          background: C.text,
          opacity: tearFade * (f >= 8 ? 1 : 0),
        }}
      />
      {/* shutter blades */}
      {[-1, 1].map((s) => (
        <div
          key={s}
          style={{
            position: "absolute",
            left: 0,
            top: cy + s * (H / 2) * shutter - 1,
            width: W,
            height: 2,
            background: C.text,
            opacity: shutterFade * 0.8 * (f >= 18 ? 1 : 0),
          }}
        />
      ))}

      {/* self-test log */}
      <div
        style={{ position: "absolute", left: GUTTER, top: 360, opacity: out }}
      >
        <div
          style={{
            fontFamily: MONO,
            fontSize: 15,
            letterSpacing: "0.2em",
            color: C.red,
            marginBottom: 18,
            opacity: flicker(f, LOG_START - 6, 1),
          }}
        >
          SELF-TEST
        </div>
        {LOG.map((l, i) => {
          const at = LOG_START + i * LOG_STEP;
          const line = "> ";
          const keyCol = (l.key + "          ").slice(0, 9);
          const body = `${keyCol}${l.value}`;
          const dots = " " + ".".repeat(Math.max(2, 28 - body.length)) + " ";
          const shown = typed(body + dots, f, at, 5);
          const statusOn = f >= at + 7;
          return (
            <div
              key={l.key}
              style={{
                fontFamily: MONO,
                fontSize: 22,
                fontWeight: 500,
                lineHeight: "40px",
                color: C.muted,
                whiteSpace: "pre",
                opacity: f >= at ? 1 : 0,
              }}
            >
              <span style={{ color: C.faint }}>{line}</span>
              {shown}
              {statusOn ? (
                <span
                  style={{
                    color: l.color,
                    fontWeight: 700,
                    opacity: flicker(f, at + 7, i),
                  }}
                >
                  {l.status}
                </span>
              ) : f >= at ? (
                <span style={{ background: C.text, color: C.text }}>_</span>
              ) : null}
            </div>
          );
        })}
      </div>

      {/* right readout */}
      <div
        style={{
          position: "absolute",
          right: GUTTER,
          top: 360,
          textAlign: "right",
          fontFamily: MONO,
          fontSize: 15,
          letterSpacing: "0.2em",
          color: C.muted,
          lineHeight: "40px",
          opacity: out * flicker(f, 40, 7),
          whiteSpace: "pre",
        }}
      >
        <div style={{ color: C.red }}>ORIGIN</div>
        <div>{`X ${cx.toFixed(0)}  Y ${cy.toFixed(0)}`}</div>
        <div>{`LOCK ${Math.round(lock * 100)}%`}</div>
        <div>{`DB  PRIMNOX.DB`}</div>
      </div>

      {/* reticle */}
      <div
        style={{
          position: "absolute",
          left: cx,
          top: cy,
          width: 0,
          height: 0,
          transform: `rotate(${retRot}deg)`,
          opacity: retOn,
        }}
      >
        {[0, 1, 2, 3].map((q) => {
          const sx = q === 0 || q === 3 ? -1 : 1;
          const sy = q < 2 ? -1 : 1;
          return (
            <React.Fragment key={q}>
              <div
                style={{
                  position: "absolute",
                  left: sx < 0 ? -ret : ret - 26,
                  top: sy < 0 ? -ret : ret - 2,
                  width: 26,
                  height: 2,
                  background: C.text,
                }}
              />
              <div
                style={{
                  position: "absolute",
                  left: sx < 0 ? -ret : ret - 2,
                  top: sy < 0 ? -ret : ret - 26,
                  width: 2,
                  height: 26,
                  background: C.text,
                }}
              />
            </React.Fragment>
          );
        })}
        <div
          style={{
            position: "absolute",
            left: ret + 14,
            top: -ret - 6,
            fontFamily: MONO,
            fontSize: 13,
            letterSpacing: "0.2em",
            color: lock > 0.98 ? C.red : C.muted,
            whiteSpace: "pre",
          }}
        >
          {lock > 0.98 ? "LOCKED" : "ACQUIRE"}
        </div>
      </div>

      {dotVisible ? (
        <Dot
          x={cx}
          y={cy + dy}
          size={size}
          vy={vy}
          scaleX={1 + wind * 0.5 - launch * 0.5}
          scaleY={1 - wind * 0.45 + launch * 0.45}
          opacity={1 - tween(f, BOOT_LAUNCH + 5, BOOT_LAUNCH + 6, QUART_IN)}
        />
      ) : null}
    </AbsoluteFill>
  );
};
