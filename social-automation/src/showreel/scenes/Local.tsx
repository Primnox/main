// 09.00 → 11.50  "Any provider. Or no network." The dot hops the routing
// chain on sixteenths — local and cloud alike. Then the network is switched
// off: cloud nodes fall asleep, the dot is flung back to the local model, and
// the reply keeps streaming.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, CUT, H, MONO, W } from "../tokens";
import {
  EXPO_IN,
  EXPO_OUT,
  IN_OUT,
  LINEAR,
  flicker,
  scramble,
  smear,
  tween,
} from "../motion";
import { Decode, Glitch, Headline, Panel, monoLabel } from "../components";

export const LOCAL_FROM = CUT.local;
export const LOCAL_GLITCH = 142;

type Node = { name: string; local: boolean };
const NODES: Node[] = [
  { name: "OLLAMA", local: true },
  { name: "LLAMA.CPP", local: true },
  { name: "ANTHROPIC", local: false },
  { name: "OPENAI", local: false },
  { name: "GROQ", local: false },
];

const NW = 300;
const NH = 100;
const GAP = 40;
const NX0 = (W - (NODES.length * NW + (NODES.length - 1) * GAP)) / 2;
const NY = 588;
const nodeX = (i: number) => NX0 + i * (NW + GAP);
const dock = (i: number) => ({ x: nodeX(i) + 30, y: NY + 32 });

const HOPS = [14, 22, 30, 38, 46]; // arrival windows on the chain
const HOP_LEN = 6;
const SWITCH = 64;
const RECALL = 74;
const RECALL_LEN = 14;

const REPLY =
  "Summary drafted from your notes, on this machine. Nothing was sent.";

/** Dot position along its path at (fractional) frame t. */
const dotAt = (t: number) => {
  if (t < HOPS[0]) {
    // Anticipation at centre.
    return { x: W / 2, y: H / 2, arc: 0 };
  }
  // First hop comes from centre, later hops from the previous dock.
  for (let i = 0; i < HOPS.length; i++) {
    const s = HOPS[i];
    const e = s + HOP_LEN;
    const from = i === 0 ? { x: W / 2, y: H / 2 } : dock(i - 1);
    const to = dock(i);
    const next = i + 1 < HOPS.length ? HOPS[i + 1] : RECALL;
    if (t < e) {
      const p = tween(t, s, e, IN_OUT);
      return {
        x: from.x + (to.x - from.x) * p,
        y: from.y + (to.y - from.y) * p - Math.sin(p * Math.PI) * 70,
        arc: 1,
      };
    }
    if (t < next) return { ...to, arc: 0 };
  }
  const p = tween(t, RECALL, RECALL + RECALL_LEN, EXPO_IN);
  const a = dock(HOPS.length - 1);
  const b = dock(0);
  return { x: a.x + (b.x - a.x) * p, y: a.y, arc: 0 };
};

const serving = (t: number) => {
  if (t >= RECALL + RECALL_LEN) return 0;
  if (t >= RECALL) return -1;
  let s = -1;
  HOPS.forEach((h, i) => {
    if (t >= h + HOP_LEN) s = i;
  });
  return s;
};

export const Local: React.FC = () => {
  const t = useCurrentFrame();
  const offline = t >= SWITCH + 2;
  const sleep = tween(t, SWITCH + 2, SWITCH + 26, LINEAR);
  const serve = serving(t);

  const d = dotAt(t);
  const dPrev = dotAt(t - 1);
  const s = smear(d.x - dPrev.x, d.y - dPrev.y, 0.05, 8);
  const wind = t < HOPS[0] ? tween(t, 0, HOPS[0], EXPO_OUT) : 0;
  const landed = t - (RECALL + RECALL_LEN);
  const landSquash =
    landed >= 0 && landed < 12
      ? Math.exp(-landed / 3) * Math.cos(landed * 0.9)
      : 0;

  const switchSlide = tween(t, SWITCH, SWITCH + 6, EXPO_OUT);
  const streamStart = 92;

  const body = (
    <AbsoluteFill>
      <Headline
        frame={t}
        kicker="[ 03 ]  ANY PROVIDER · FULLY LOCAL"
        kickerAt={0}
        lines={[
          { text: "ANY PROVIDER", dot: true, at: 4 },
          { text: "OR NO NETWORK", dot: true, at: SWITCH + 10 },
        ]}
      />

      {/* network switch */}
      <div
        style={{
          position: "absolute",
          left: NX0 + 4 * (NW + GAP),
          top: 470,
          width: NW,
          opacity: flicker(t, 8, 4),
        }}
      >
        <div style={{ ...monoLabel(13), marginBottom: 12 }}>NETWORK</div>
        <div
          style={{
            position: "relative",
            display: "flex",
            height: 44,
            border: `1px solid ${C.hair}`,
          }}
        >
          <div
            style={{
              position: "absolute",
              top: 0,
              left: (NW / 2 - 1) * switchSlide,
              width: NW / 2 - 1,
              height: 42,
              background: offline ? C.redLine : C.panel,
              borderRight: offline ? "none" : `1px solid ${C.hair}`,
            }}
          />
          {["ONLINE", "OFFLINE"].map((label, i) => {
            const active = offline ? i === 1 : i === 0;
            return (
              <div
                key={label}
                style={{
                  position: "relative",
                  flex: 1,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: 10,
                  ...monoLabel(
                    14,
                    active ? (offline ? C.bg : C.text) : C.faint,
                  ),
                  fontWeight: active ? 800 : 500,
                }}
              >
                {i === 0 && !offline ? (
                  <span
                    style={{
                      width: 9,
                      height: 9,
                      background: C.green,
                      display: "inline-block",
                    }}
                  />
                ) : null}
                {label}
              </div>
            );
          })}
        </div>
      </div>

      {/* chain */}
      {NODES.map((n, i) => {
        const pop = tween(t, 4 + i * 3, 16 + i * 3, EXPO_OUT);
        const asleep = !n.local ? sleep : 0;
        const isServing = serve === i;
        const swell =
          isServing && i === 0 && landed >= 0
            ? 0.5 - 0.5 * Math.cos(landed * 0.16)
            : 0;
        const reachable = n.local || !offline;
        const sub = n.local
          ? "LOCAL · RESIDENT"
          : offline
            ? "CLOUD · NO NETWORK"
            : "CLOUD · REACHABLE";
        return (
          <React.Fragment key={n.name}>
            <div
              style={{
                position: "absolute",
                left: nodeX(i),
                top: NY + (NH / 2) * (1 - pop),
                width: NW,
                height: NH * pop,
                background: C.panel,
                border: `${isServing ? 2 : 1}px solid ${isServing ? C.redLine : C.hair}`,
                opacity: 1 - asleep * 0.62,
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  position: "absolute",
                  left: 24,
                  top: 26,
                  width: 12,
                  height: 12,
                  background: reachable ? C.green : "transparent",
                  border: reachable ? "none" : `1px solid ${C.muted}`,
                  opacity: isServing ? 0 : 1,
                }}
              />
              <div
                style={{
                  position: "absolute",
                  left: 52,
                  top: 16,
                  fontFamily: MONO,
                  fontSize: 25,
                  fontWeight: 700,
                  letterSpacing: "0.04em",
                  color: isServing ? C.red : C.text,
                  whiteSpace: "pre",
                }}
              >
                {scramble(
                  n.name,
                  tween(t, 6 + i * 3, 18 + i * 3, LINEAR),
                  t,
                  i,
                )}
              </div>
              <div
                style={{
                  position: "absolute",
                  left: 24,
                  top: 62,
                  ...monoLabel(13, n.local ? C.muted : C.faint),
                }}
              >
                {offline && !n.local
                  ? scramble(
                      sub,
                      tween(t, SWITCH + 2, SWITCH + 14, LINEAR),
                      t,
                      i + 20,
                    )
                  : sub}
              </div>
              {isServing ? (
                <div
                  style={{
                    position: "absolute",
                    right: 14,
                    top: 12,
                    ...monoLabel(11, C.red),
                    fontWeight: 700,
                  }}
                >
                  SERVING
                </div>
              ) : null}
            </div>
            {swell > 0 ? (
              <div
                style={{
                  position: "absolute",
                  left: nodeX(i) - 5 - swell * 5,
                  top: NY - 5 - swell * 5,
                  width: NW + 10 + swell * 10,
                  height: NH + 10 + swell * 10,
                  border: `1px solid ${C.redLine}`,
                  opacity: 0.25 + swell * 0.55,
                }}
              />
            ) : null}
            {i < NODES.length - 1 ? (
              <div
                style={{
                  position: "absolute",
                  left: nodeX(i) + NW,
                  top: NY + NH / 2,
                  width: GAP * tween(t, 10 + i * 3, 20 + i * 3, EXPO_OUT),
                  height: 1,
                  background: i >= 1 && offline ? C.hair : C.muted,
                }}
              />
            ) : null}
          </React.Fragment>
        );
      })}

      {/* the dot */}
      <div
        style={{
          position: "absolute",
          left: d.x - 11,
          top: d.y - 11,
          width: 22,
          height: 22,
          background: C.redLine,
          transform: `rotate(${s.angle}deg) scale(${s.stretch * (1 + wind * 0.4 + landSquash * 0.5)}, ${
            s.squash * (1 - wind * 0.35 - landSquash * 0.4)
          })`,
        }}
      />

      {/* reply stream */}
      <Panel
        x={NX0}
        y={744}
        w={W - NX0 * 2}
        h={116}
        draw={tween(t, 84, 98, EXPO_OUT)}
        label="REPLY · SERVED BY OLLAMA ON THIS MACHINE"
        frame={t}
        labelAt={86}
      >
        <div
          style={{
            position: "absolute",
            left: 32,
            top: 34,
            fontFamily: MONO,
            fontSize: 28,
            color: C.text,
            whiteSpace: "pre",
          }}
        >
          <span style={{ color: C.red }}>{t >= streamStart ? "> " : ""}</span>
          {(() => {
            const words = REPLY.split(" ");
            const n = Math.max(0, Math.floor((t - streamStart) * 0.42));
            const shown = words.slice(0, n).join(" ");
            return shown;
          })()}
          {t >= streamStart &&
          t < LOCAL_GLITCH &&
          Math.floor(t / 4) % 2 === 0 ? (
            <span
              style={{
                display: "inline-block",
                width: 16,
                height: 30,
                background: C.text,
                marginLeft: 6,
                verticalAlign: "middle",
              }}
            />
          ) : null}
        </div>
      </Panel>

      <div
        style={{ position: "absolute", left: NX0, top: 896, ...monoLabel(13) }}
      >
        <Decode
          text="LOCAL IS THE DEFAULT, NOT THE FALLBACK"
          frame={t}
          start={100}
          dur={16}
          seed={44}
        />
      </div>
    </AbsoluteFill>
  );

  return (
    <Glitch t={t} start={LOCAL_GLITCH} end={CUT.verify - CUT.local}>
      {body}
    </Glitch>
  );
};
