// 03.50 → 06.50  "Nothing leaves unscrubbed." A prompt full of PII is typed,
// a scanner redacts it on-device, and only the de-identified copy crosses the
// device boundary. Exits on a whip pan.
import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, CUT, GUTTER, MONO } from "../tokens";
import {
  EXPO_OUT,
  IN_OUT,
  LINEAR,
  flicker,
  scramble,
  smear,
  tween,
} from "../motion";
import { Decode, Headline, Panel, monoLabel } from "../components";
import { HBlur, whipSpeed, whipX } from "../layers";

export const SCRUB_PRE = 10;
export const SCRUB_FROM = CUT.scrub - SCRUB_PRE;

type Seg = { text: string; pii?: string };
// Fictional details; 4242… is the standard test card number.
const RAW: Seg[][] = [
  [
    { text: "Reply to " },
    { text: "Jane Doe", pii: "NAME" },
    { text: " about invoice 4417." },
  ],
  [
    { text: "Email " },
    { text: "jane.doe@example.com", pii: "EMAIL" },
    { text: " — card on" },
  ],
  [
    { text: "file " },
    { text: "4242 4242 4242 4242", pii: "CARD" },
    { text: ", call me at" },
  ],
  [{ text: "+1 415 555 0132", pii: "PHONE" }, { text: " before Friday." }],
];

const OUT: Seg[][] = [
  [{ text: "Reply to " }, { text: "[NAME_1]", pii: "x" }, { text: " about" }],
  [{ text: "invoice 4417. Email" }],
  [{ text: "[EMAIL_1]", pii: "x" }, { text: " — card on file" }],
  [{ text: "[CARD_1]", pii: "x" }, { text: ", call me at" }],
  [{ text: "[PHONE_1]", pii: "x" }, { text: " before Friday." }],
];

// Layout
const L = { x: GUTTER, y: 500, w: 900, h: 300 };
const R = { x: 1200, y: 500, w: 600, h: 300 };
const BOUNDARY_X = 1110;
const FS = 29;
const CW = FS * 0.6; // JetBrains Mono advance
const LH = 52;
const PAD_X = 40;
const PAD_Y = 36;

const TYPE_START = 14;
const CPS = 4.2;
const SCAN_START = 54;
const SCAN_END = 88;
const SEND = 94;

const lineY = (k: number) => PAD_Y + k * LH;
const scanAt = (k: number) =>
  SCAN_START +
  ((lineY(k) + LH / 2 - 20) / (L.h - 40)) * (SCAN_END - SCAN_START);

const RawText: React.FC<{ t: number }> = ({ t }) => {
  let budget = Math.max(0, Math.floor((t - TYPE_START) * CPS));
  const caretLine = { k: -1, col: 0 };
  const rows = RAW.map((segs, k) => {
    let col = 0;
    const redactT = scanAt(k);
    const spans = segs.map((seg, i) => {
      const take = Math.min(budget, seg.text.length);
      budget -= take;
      const shown = seg.text.slice(0, take);
      const startCol = col;
      col += seg.text.length;
      if (take > 0) caretLine.k = k;
      if (take > 0) caretLine.col = startCol + take;
      if (!seg.pii) return <span key={i}>{shown}</span>;

      const grow = tween(t, redactT, redactT + 6, EXPO_OUT);
      return (
        <span
          key={i}
          style={{
            position: "relative",
            color: grow > 0.99 ? "transparent" : C.text,
          }}
        >
          {shown}
          {grow > 0 ? (
            <span
              style={{
                position: "absolute",
                left: -3,
                top: 4,
                height: LH - 14,
                width: (seg.text.length * CW + 6) * grow,
                background: C.redLine,
                color: C.bg,
                fontSize: 16,
                fontWeight: 800,
                letterSpacing: "0.2em",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                overflow: "hidden",
              }}
            >
              {grow > 0.6 ? seg.pii : ""}
            </span>
          ) : null}
        </span>
      );
    });
    return (
      <div
        key={k}
        style={{
          position: "absolute",
          left: PAD_X,
          top: lineY(k),
          height: LH,
          lineHeight: `${LH}px`,
        }}
      >
        {spans}
      </div>
    );
  });

  const typing = t >= TYPE_START && t < SCAN_START;
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        fontFamily: MONO,
        fontSize: FS,
        color: C.text,
        whiteSpace: "pre",
      }}
    >
      {rows}
      {typing && caretLine.k >= 0 && Math.floor(t / 4) % 2 === 0 ? (
        <div
          style={{
            position: "absolute",
            left: PAD_X + caretLine.col * CW,
            top: lineY(caretLine.k) + 10,
            width: CW,
            height: LH - 20,
            background: C.text,
          }}
        />
      ) : null}
    </div>
  );
};

const Scanner: React.FC<{ t: number }> = ({ t }) => {
  if (t < SCAN_START - 2 || t > SCAN_END + 4) return null;
  const p = tween(t, SCAN_START, SCAN_END, LINEAR);
  const y = 20 + p * (L.h - 40);
  const fade = 1 - tween(t, SCAN_END, SCAN_END + 4, LINEAR);
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        opacity: fade * flicker(t, SCAN_START - 2, 4),
      }}
    >
      <div
        style={{
          position: "absolute",
          left: 0,
          top: y - 46,
          width: L.w,
          height: 46,
          background: C.redLine,
          opacity: 0.1,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: -18,
          top: y - 1,
          width: L.w + 36,
          height: 2,
          background: C.redLine,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: L.w + 26,
          top: y - 9,
          ...monoLabel(12, C.red),
        }}
      >
        SCRUB
      </div>
    </div>
  );
};

const OutText: React.FC<{ t: number }> = ({ t }) => (
  <div
    style={{
      position: "absolute",
      inset: 0,
      fontFamily: MONO,
      fontSize: 25,
      color: C.text,
      whiteSpace: "pre",
    }}
  >
    {OUT.map((segs, k) => {
      const at = SEND + 10 + k * 3;
      const p = tween(t, at, at + 14, LINEAR);
      return (
        <div
          key={k}
          style={{
            position: "absolute",
            left: 36,
            top: 34 + k * 46,
            lineHeight: "46px",
          }}
        >
          {segs.map((seg, i) => (
            <span
              key={i}
              style={{
                color: seg.pii ? C.red : C.text,
                fontWeight: seg.pii ? 700 : 400,
              }}
            >
              {scramble(seg.text, p, t, k * 10 + i)}
            </span>
          ))}
        </div>
      );
    })}
  </div>
);

export const Scrub: React.FC = () => {
  const f = useCurrentFrame();
  const g = f + SCRUB_FROM;
  const t = f - SCRUB_PRE;

  // Packet crossing the boundary.
  const send = tween(t, SEND, SEND + 12, IN_OUT);
  const sendPrev = tween(t - 1, SEND, SEND + 12, IN_OUT);
  const x0 = L.x + L.w - 10;
  const x1 = R.x + 30;
  const px = x0 + (x1 - x0) * send;
  const vx = (x1 - x0) * (send - sendPrev);
  const packetOn = t >= SEND - 2 && t < SEND + 13;
  const crossT = SEND + 6;
  const boundaryHit = t >= crossT && t < crossT + 5;
  const s = smear(vx, 0, 0.08, 7);

  const blur = whipSpeed(g) * 0.45;

  return (
    <AbsoluteFill
      style={{
        transform: `translateX(${whipX(g)}px)`,
        filter: blur > 0.5 ? "url(#scrub-blur)" : undefined,
      }}
    >
      <HBlur id="scrub-blur" amount={blur} />
      <Headline
        frame={t}
        kicker="[ 01 ]  ON-DEVICE PII SCRUBBING"
        kickerAt={-4}
        lines={[
          { text: "NOTHING LEAVES", at: 0 },
          { text: "UNSCRUBBED", dot: true, at: 5 },
        ]}
      />

      <Panel
        x={L.x}
        y={L.y}
        w={L.w}
        h={L.h}
        draw={tween(t, 6, 22, EXPO_OUT)}
        label="LOCAL · RAW PROMPT"
        frame={t}
        labelAt={8}
      >
        <RawText t={t} />
        <Scanner t={t} />
      </Panel>

      {/* device boundary */}
      <div
        style={{
          position: "absolute",
          left: BOUNDARY_X,
          top: 430,
          height: 440,
          width: 2,
          opacity: tween(t, 10, 26, EXPO_OUT),
        }}
      >
        {Array.from({ length: 22 }).map((_, i) => (
          <div
            key={i}
            style={{
              position: "absolute",
              left: boundaryHit ? -1 : 0,
              top: i * 20,
              width: boundaryHit ? 4 : 2,
              height: boundaryHit ? 20 : 10,
              background: boundaryHit ? C.redLine : C.muted,
            }}
          />
        ))}
        <div
          style={{
            position: "absolute",
            left: -80,
            top: -34,
            width: 160,
            textAlign: "center",
            ...monoLabel(12),
          }}
        >
          DEVICE BOUNDARY
        </div>
        <div
          style={{
            position: "absolute",
            left: -90,
            top: 452,
            width: 180,
            textAlign: "center",
            ...monoLabel(12, C.red),
            opacity: t >= crossT ? flicker(t, crossT, 8) : 0,
          }}
        >
          {"DE-IDENTIFIED ->"}
        </div>
      </div>

      <Panel
        x={R.x}
        y={R.y}
        w={R.w}
        h={R.h}
        draw={tween(t, SEND + 2, SEND + 16, EXPO_OUT)}
        label="OUTBOUND · MODEL SEES THIS"
        labelColor={C.red}
        frame={t}
        labelAt={SEND + 4}
      >
        <OutText t={t} />
      </Panel>

      {packetOn ? (
        <div
          style={{
            position: "absolute",
            left: px - 11,
            top: L.y + L.h / 2 - 11,
            width: 22,
            height: 22,
            background: C.redLine,
            transform: `scale(${s.stretch}, ${s.squash})`,
          }}
        />
      ) : null}

      {/* captions under the panels */}
      <div
        style={{
          position: "absolute",
          left: L.x,
          top: L.y + L.h + 22,
          ...monoLabel(13),
        }}
      >
        <Decode
          text="RAW STAYS ON THIS MACHINE"
          frame={t}
          start={SEND}
          dur={14}
          seed={21}
        />
      </div>
      <div
        style={{
          position: "absolute",
          left: R.x,
          top: R.y + R.h + 22,
          ...monoLabel(13, C.red),
        }}
      >
        <Decode
          text="ONLY THIS CROSSES"
          frame={t}
          start={SEND + 12}
          dur={12}
          seed={22}
        />
      </div>

      {/* at-rest telemetry */}
      <div
        style={{
          position: "absolute",
          left: GUTTER,
          top: 900,
          display: "flex",
          gap: 44,
          ...monoLabel(15, C.text),
          opacity: flicker(t, 116, 5),
        }}
      >
        {[
          ["AT REST", "AES-256-GCM"],
          ["KDF", "PBKDF2-SHA512"],
          ["KEY", "BIP-39 · 12 WORDS · ONLY YOU HOLD IT"],
        ].map(([k, v], i) => (
          <span key={k}>
            <span style={{ color: C.faint }}>{k} </span>
            <Decode
              text={v}
              frame={t}
              start={118 + i * 6}
              dur={14}
              seed={30 + i}
            />
          </span>
        ))}
      </div>
    </AbsoluteFill>
  );
};
