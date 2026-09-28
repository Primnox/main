import React from "react";
import {
  C,
  DISPLAY,
  GUTTER,
  HEAD_SIZE,
  HEAD_TOP,
  KICKER_TOP,
  MONO,
} from "./tokens";
import { EXPO_OUT, QUART_IN, hash, scramble, smear, tween } from "./motion";

/**
 * The protagonist: the "." from the Primnox "P." mark, as a zero-radius
 * hazard-red square. Pass the velocity (px/frame) to get squash & stretch.
 */
export const Dot: React.FC<{
  x: number;
  y: number;
  size: number;
  vx?: number;
  vy?: number;
  scaleX?: number;
  scaleY?: number;
  opacity?: number;
  color?: string;
}> = ({
  x,
  y,
  size,
  vx = 0,
  vy = 0,
  scaleX = 1,
  scaleY = 1,
  opacity = 1,
  color = C.redLine,
}) => {
  const s = smear(vx, vy);
  return (
    <div
      style={{
        position: "absolute",
        left: x - size / 2,
        top: y - size / 2,
        width: size,
        height: size,
        background: color,
        opacity,
        transform: `rotate(${s.angle}deg) scale(${s.stretch * scaleX}, ${s.squash * scaleY})`,
      }}
    />
  );
};

/** Inline red period sized relative to the surrounding display type. */
export const Period: React.FC<{ style?: React.CSSProperties }> = ({
  style,
}) => (
  <span
    style={{
      display: "inline-block",
      width: "0.19em",
      height: "0.19em",
      marginLeft: "0.05em",
      background: C.redLine,
      verticalAlign: "baseline",
      ...style,
    }}
  />
);

/** Overflow mask; the child rises out of it. */
export const MaskUp: React.FC<{
  progress: number; // 0 hidden below, 1 in place
  exit?: number; // 0 in place, 1 gone above
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ progress, exit = 0, children, style }) => {
  const y = (1 - progress) * 110 - exit * 110;
  return (
    <span
      style={{
        display: "inline-block",
        overflow: "hidden",
        verticalAlign: "top",
        paddingTop: "0.08em",
        paddingBottom: "0.04em",
        marginTop: "-0.08em",
        marginBottom: "-0.04em",
        ...style,
      }}
    >
      <span style={{ display: "inline-block", transform: `translateY(${y}%)` }}>
        {children}
      </span>
    </span>
  );
};

export const monoLabel = (
  size = 16,
  color: string = C.muted,
): React.CSSProperties => ({
  fontFamily: MONO,
  fontSize: size,
  fontWeight: 500,
  letterSpacing: "0.18em",
  textTransform: "uppercase",
  color,
  whiteSpace: "pre",
});

/** Scrambling mono label. */
export const Decode: React.FC<{
  text: string;
  frame: number;
  start: number;
  dur?: number;
  seed?: number;
  style?: React.CSSProperties;
}> = ({ text, frame, start, dur = 14, seed = 0, style }) => {
  const p = tween(frame, start, start + dur, (x) => x);
  return <span style={style}>{scramble(text, p, frame, seed)}</span>;
};

export type HeadLine = { text: string; dot?: boolean; at: number };

/**
 * Kicker + two-line display headline used by every claim scene. Lines rise
 * out of their masks at `at` and leave upward from `exitAt`.
 */
export const Headline: React.FC<{
  frame: number;
  kicker: string;
  kickerAt: number;
  lines: HeadLine[];
  exitAt?: number;
  size?: number;
}> = ({ frame, kicker, kickerAt, lines, exitAt = 9999, size = HEAD_SIZE }) => {
  const kickerOut = frame >= exitAt + 4 ? 0 : 1;
  return (
    <>
      <div
        style={{
          position: "absolute",
          left: GUTTER,
          top: KICKER_TOP,
          ...monoLabel(18, C.red),
          opacity: kickerOut,
        }}
      >
        <Decode
          text={kicker}
          frame={frame}
          start={kickerAt}
          dur={16}
          seed={3}
        />
      </div>
      <div
        style={{
          position: "absolute",
          left: GUTTER - size * 0.04,
          top: HEAD_TOP,
          fontFamily: DISPLAY,
          fontWeight: 800,
          fontSize: size,
          lineHeight: 0.9,
          letterSpacing: "-0.033em",
          color: C.text,
          textTransform: "uppercase",
          whiteSpace: "pre",
        }}
      >
        {lines.map((l, i) => (
          <div key={i}>
            <MaskUp
              progress={tween(frame, l.at, l.at + 18, EXPO_OUT)}
              exit={tween(frame, exitAt + i * 3, exitAt + i * 3 + 12, QUART_IN)}
            >
              {l.text}
              {l.dot ? <Period /> : null}
            </MaskUp>
          </div>
        ))}
      </div>
    </>
  );
};

/** Flat compartment with a 1px lip, drawn on from its top-left corner. */
export const Panel: React.FC<{
  x: number;
  y: number;
  w: number;
  h: number;
  draw: number; // 0..1
  label?: string;
  labelColor?: string;
  frame: number;
  labelAt?: number;
  children?: React.ReactNode;
}> = ({
  x,
  y,
  w,
  h,
  draw,
  label,
  labelColor = C.muted,
  frame,
  labelAt = 0,
  children,
}) => {
  const a = Math.min(1, draw * 2);
  const b = Math.max(0, draw * 2 - 1);
  return (
    <div style={{ position: "absolute", left: x, top: y, width: w, height: h }}>
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: C.panel,
          opacity: b,
        }}
      />
      {/* lip: top + left first, then bottom + right */}
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          height: 1,
          width: w * a,
          background: C.hair,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: 1,
          height: h * a,
          background: C.hair,
        }}
      />
      <div
        style={{
          position: "absolute",
          right: 0,
          bottom: 0,
          height: 1,
          width: w * b,
          background: C.hair,
        }}
      />
      <div
        style={{
          position: "absolute",
          right: 0,
          bottom: 0,
          width: 1,
          height: h * b,
          background: C.hair,
        }}
      />
      <Corner x={0} y={0} sx={1} sy={1} o={a} />
      <Corner x={w} y={h} sx={-1} sy={-1} o={b} />
      {label ? (
        <div
          style={{
            position: "absolute",
            left: 0,
            top: -30,
            ...monoLabel(14, labelColor),
          }}
        >
          <Decode
            text={label}
            frame={frame}
            start={labelAt}
            dur={12}
            seed={x}
          />
        </div>
      ) : null}
      {children}
    </div>
  );
};

const Corner: React.FC<{
  x: number;
  y: number;
  sx: number;
  sy: number;
  o: number;
}> = ({ x, y, sx, sy, o }) => (
  <>
    <div
      style={{
        position: "absolute",
        left: sx > 0 ? x - 1 : x - 13,
        top: sy > 0 ? y - 1 : y - 2,
        width: 14,
        height: 2,
        background: C.text,
        opacity: o,
      }}
    />
    <div
      style={{
        position: "absolute",
        left: sx > 0 ? x - 1 : x - 2,
        top: sy > 0 ? y - 1 : y - 13,
        width: 2,
        height: 14,
        background: C.text,
        opacity: o,
      }}
    />
  </>
);

/** A "+" registration mark. */
export const Crosshair: React.FC<{
  x: number;
  y: number;
  size?: number;
  opacity?: number;
  color?: string;
}> = ({ x, y, size = 14, opacity = 1, color = C.text }) => (
  <>
    <div
      style={{
        position: "absolute",
        left: x - size / 2,
        top: y - 0.5,
        width: size,
        height: 1,
        background: color,
        opacity,
      }}
    />
    <div
      style={{
        position: "absolute",
        left: x - 0.5,
        top: y - size / 2,
        width: 1,
        height: size,
        background: color,
        opacity,
      }}
    />
  </>
);

/**
 * Glitch cut: between `start` and `end` the children are rendered as
 * horizontal bands, each displaced by a hashed offset, with hazard bars
 * stamped across. Outside that window they render once, untouched.
 */
export const Glitch: React.FC<{
  t: number;
  start: number;
  end: number;
  children: React.ReactNode;
}> = ({ t, start, end, children }) => {
  if (t < start || t >= end) return <>{children}</>;
  const step = Math.floor(t);
  const cuts = [0];
  let y = 0;
  let i = 0;
  while (y < 1080) {
    y += 40 + Math.floor(hash(step * 17 + i * 3.1) * 160);
    cuts.push(Math.min(1080, y));
    i++;
  }
  return (
    <>
      {cuts.slice(0, -1).map((top, k) => {
        const bottom = cuts[k + 1];
        const r = hash(step * 7.7 + k * 13.1);
        const dx = r < 0.35 ? 0 : (r - 0.5) * 2 * 160;
        return (
          <div
            key={k}
            style={{
              position: "absolute",
              inset: 0,
              clipPath: `inset(${top}px 0 ${1080 - bottom}px 0)`,
              transform: `translateX(${dx}px)`,
            }}
          >
            {children}
          </div>
        );
      })}
      {[0, 1].map((b) => {
        const r = hash(step * 3.3 + b * 5.9);
        return r > 0.4 ? (
          <div
            key={`bar${b}`}
            style={{
              position: "absolute",
              left: 0,
              top: r * 1000,
              width: 1920,
              height: 6 + hash(step + b) * 26,
              background: C.redLine,
            }}
          />
        ) : null;
      })}
    </>
  );
};
