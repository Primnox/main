// 06.50 → 09.00  "Real sandbox. OS-enforced." Model-generated code runs as
// the dot inside a Windows AppContainer. It fires at six boundaries in
// sixteenth notes; every probe hits the wall. The box then collapses to the
// dot, which hands off to the routing scene.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, CUT, GUTTER, H, MONO, W } from "../tokens";
import {
  EXPO_IN,
  EXPO_OUT,
  LINEAR,
  QUART_IN,
  flicker,
  hash,
  noise,
  scramble,
  shake,
  tween,
  typed,
} from "../motion";
import { Headline, Panel, monoLabel } from "../components";
import { HBlur, WHIP_START, whipSpeed, whipX } from "../layers";

export const SANDBOX_FROM = WHIP_START;
const PRE = CUT.sandbox - SANDBOX_FROM;

const CX = 1420;
const CY = 690;
const HALF = 186;

type Probe = {
  deg: number;
  label: string;
  call: string;
  arg: string;
  verdict: string;
};
const PROBES: Probe[] = [
  {
    deg: 180,
    label: "FILESYSTEM",
    call: "fs.read",
    arg: "~/Documents/tax.pdf",
    verdict: "DENIED",
  },
  {
    deg: 240,
    label: "NETWORK",
    call: "net.open",
    arg: "203.0.113.7:443",
    verdict: "DENIED",
  },
  {
    deg: 300,
    label: "CREDENTIALS",
    call: "cred.read",
    arg: "credential manager",
    verdict: "DENIED",
  },
  {
    deg: 0,
    label: "PROCESSES",
    call: "proc.open",
    arg: "explorer.exe",
    verdict: "DENIED",
  },
  {
    deg: 60,
    label: "MEMORY",
    call: "mem.alloc",
    arg: "64 GiB",
    verdict: "CAPPED",
  },
  {
    deg: 120,
    label: "CPU",
    call: "cpu.spin",
    arg: "every core",
    verdict: "CAPPED",
  },
];
const FIRE = 30;
const STEP = 8;
const TRAVEL = 5;
export const SANDBOX_EXIT = 128;

const wallHit = (deg: number, half: number) => {
  const r = (deg * Math.PI) / 180;
  const c = Math.cos(r);
  const s = Math.sin(r);
  const d = half / Math.max(Math.abs(c), Math.abs(s));
  return { x: c * d, y: s * d, d, c, s };
};

const col = (s: string, n: number) =>
  (s + "                        ").slice(0, n);

export const Sandbox: React.FC = () => {
  const f = useCurrentFrame();
  const g = f + SANDBOX_FROM;
  const t = f - PRE;

  const enterX = W + whipX(g);
  const blur = whipSpeed(g) * 0.45;

  // Box life-cycle.
  const draw = tween(t, 0, 20, EXPO_OUT);
  const collapse = tween(t, SANDBOX_EXIT + 2, 150, EXPO_IN);
  const half = HALF * (1 - collapse);
  const bx = CX + (W / 2 - CX) * collapse;
  const by = CY + (H / 2 - CY) * collapse;
  const rot = collapse * 90;
  const push = 1 + 0.04 * tween(t, 0, SANDBOX_EXIT, LINEAR) * (1 - collapse);

  // Impact shake: a small kick on every probe.
  let sx = 0;
  let sy = 0;
  PROBES.forEach((_, i) => {
    const k = shake(t, FIRE + i * STEP + TRAVEL, 8, 7);
    sx += k.x;
    sy += k.y;
  });

  const exitFade = 1 - tween(t, SANDBOX_EXIT, SANDBOX_EXIT + 10, QUART_IN);
  const perim = 8 * HALF;

  // The process: jitters while it runs.
  const jx = collapse > 0 ? 0 : noise(t * 0.5, 11) * 5;
  const jy = collapse > 0 ? 0 : noise(t * 0.5, 12) * 5;

  return (
    <AbsoluteFill
      style={{
        transform: `translateX(${enterX}px)`,
        filter: blur > 0.5 ? "url(#sandbox-blur)" : undefined,
      }}
    >
      <HBlur id="sandbox-blur" amount={blur} />
      <Headline
        frame={t}
        kicker="[ 02 ]  SANDBOXED EXECUTION · WINDOWS APPCONTAINER"
        kickerAt={0}
        lines={[
          { text: "REAL SANDBOX", dot: true, at: 2 },
          { text: "OS-ENFORCED", dot: true, at: 7 },
        ]}
        exitAt={SANDBOX_EXIT - 4}
      />

      {/* terminal */}
      <div style={{ opacity: exitFade }}>
        <Panel
          x={GUTTER}
          y={480}
          w={820}
          h={400}
          draw={tween(t, 4, 20, EXPO_OUT)}
          label="STDOUT"
          frame={t}
          labelAt={6}
        >
          <div
            style={{
              position: "absolute",
              left: 32,
              top: 28,
              fontFamily: MONO,
              fontSize: 21,
              lineHeight: "40px",
              whiteSpace: "pre",
            }}
          >
            <div style={{ color: C.text }}>
              <span style={{ color: C.red }}>$ </span>
              {typed("python model_generated.py", t, 6, 2.2)}
            </div>
            {PROBES.map((p, i) => {
              const at = FIRE + i * STEP + TRAVEL;
              if (t < at) return null;
              const prog = tween(t, at, at + 8, LINEAR);
              return (
                <div key={p.label} style={{ color: C.muted }}>
                  {scramble(col(p.call, 11) + col(p.arg, 23), prog, t, i)}
                  <span
                    style={{
                      color: C.red,
                      fontWeight: 700,
                      opacity: flicker(t, at + 2, i),
                    }}
                  >
                    {p.verdict}
                  </span>
                </div>
              );
            })}
            {t >= 84 ? (
              <div style={{ color: C.text, marginTop: 6 }}>
                <span style={{ color: C.faint }}>{"> "}</span>
                {typed("boundary held by the OS, not the prompt", t, 84, 2.4)}
              </div>
            ) : null}
          </div>
        </Panel>
      </div>

      {/* the container */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          transform: `translate(${sx}px, ${sy}px) scale(${push})`,
          transformOrigin: `${CX}px ${CY}px`,
        }}
      >
        <svg
          width={W}
          height={H}
          style={{ position: "absolute", inset: 0, overflow: "visible" }}
        >
          <g transform={`translate(${bx} ${by}) rotate(${rot})`}>
            <rect
              x={-half}
              y={-half}
              width={half * 2}
              height={half * 2}
              fill={C.panel}
              fillOpacity={draw}
              stroke={C.text}
              strokeWidth={2}
              strokeDasharray={perim}
              strokeDashoffset={perim * (1 - draw)}
            />
            {/* registration ticks just outside each corner */}
            {[
              [-1, -1],
              [1, -1],
              [1, 1],
              [-1, 1],
            ].map(([qx, qy], i) => (
              <g
                key={i}
                opacity={draw * (1 - collapse)}
                stroke={C.text}
                strokeWidth={1}
              >
                <line
                  x1={qx * (half + 10)}
                  y1={qy * (half + 22)}
                  x2={qx * (half + 10)}
                  y2={qy * (half + 2)}
                />
                <line
                  x1={qx * (half + 22)}
                  y1={qy * (half + 10)}
                  x2={qx * (half + 2)}
                  y2={qy * (half + 10)}
                />
              </g>
            ))}
          </g>

          {/* probes */}
          {PROBES.map((p, i) => {
            const at = FIRE + i * STEP;
            if (t < at || collapse > 0) return null;
            const hit = wallHit(p.deg, HALF);
            const out = tween(t, at, at + TRAVEL, EXPO_IN);
            const back = tween(t, at + TRAVEL + 2, at + TRAVEL + 10, EXPO_OUT);
            const tip = hit.d * out;
            const tail = hit.d * back;
            const impact = t - (at + TRAVEL);
            const wallFlash = impact >= 0 && impact < 7 ? 1 - impact / 7 : 0;
            const along = Math.abs(hit.c) > Math.abs(hit.s) ? "v" : "h";
            return (
              <g key={p.label}>
                {tip > tail ? (
                  <line
                    x1={CX + hit.c * tail}
                    y1={CY + hit.s * tail}
                    x2={CX + hit.c * tip}
                    y2={CY + hit.s * tip}
                    stroke={C.redLine}
                    strokeWidth={3}
                  />
                ) : null}
                {wallFlash > 0 ? (
                  <rect
                    x={CX + hit.x - (along === "v" ? 3 : 34)}
                    y={CY + hit.y - (along === "v" ? 34 : 3)}
                    width={along === "v" ? 6 : 68}
                    height={along === "v" ? 68 : 6}
                    fill={C.redLine}
                    opacity={wallFlash}
                  />
                ) : null}
                {impact >= 0 && impact < 14
                  ? Array.from({ length: 7 }).map((_, j) => {
                      const a =
                        ((p.deg + 180 + (hash(i * 9 + j) - 0.5) * 120) *
                          Math.PI) /
                        180;
                      const sp = 3 + hash(j * 3.3 + i) * 5;
                      const d = sp * impact * (1 - impact / 28);
                      return (
                        <rect
                          key={j}
                          x={CX + hit.x + Math.cos(a) * d - 2.5}
                          y={CY + hit.y + Math.sin(a) * d - 2.5}
                          width={5}
                          height={5}
                          fill={j % 3 === 0 ? C.text : C.redLine}
                          opacity={1 - impact / 14}
                        />
                      );
                    })
                  : null}
              </g>
            );
          })}
        </svg>

        {/* process dot */}
        <div
          style={{
            position: "absolute",
            left: bx + jx - 11,
            top: by + jy - 11,
            width: 22,
            height: 22,
            background: C.redLine,
            opacity: t >= 8 || collapse > 0 ? 1 : 0,
          }}
        />

        {/* inside labels */}
        <div
          style={{
            position: "absolute",
            left: CX - HALF + 16,
            top: CY - HALF + 14,
            ...monoLabel(13),
            opacity: tween(t, 14, 24, LINEAR) * exitFade,
          }}
        >
          APPCONTAINER
        </div>
        <div
          style={{
            position: "absolute",
            left: CX - HALF + 16,
            top: CY + HALF - 30,
            ...monoLabel(12, C.faint),
            letterSpacing: "0.08em",
            textTransform: "none",
            opacity: tween(t, 18, 28, LINEAR) * exitFade,
          }}
        >
          model_generated.py
        </div>

        {/* boundary labels */}
        {PROBES.map((p, i) => {
          const hit = wallHit(p.deg, HALF);
          const at = FIRE + i * STEP + TRAVEL;
          const horizontal = Math.abs(hit.c) > Math.abs(hit.s);
          const lx = CX + hit.x + (horizontal ? Math.sign(hit.c) * 34 : 0);
          const ly = CY + hit.y + (horizontal ? 0 : Math.sign(hit.s) * 40);
          const denied = t >= at;
          return (
            <div
              key={p.label}
              style={{
                position: "absolute",
                left: lx,
                top: ly,
                transform: `translate(${horizontal ? (hit.c < 0 ? "-100%" : "0") : "-50%"}, -50%)`,
                textAlign:
                  horizontal && hit.c < 0
                    ? "right"
                    : horizontal
                      ? "left"
                      : "center",
                opacity: flicker(t, 12 + i * 2, i) * exitFade,
                lineHeight: "22px",
              }}
            >
              <div style={monoLabel(15, denied ? C.text : C.muted)}>
                {p.label}
              </div>
              <div
                style={{
                  ...monoLabel(14, C.red),
                  fontWeight: 700,
                  opacity: denied ? flicker(t, at, i + 4) : 0,
                }}
              >
                {p.verdict}
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
