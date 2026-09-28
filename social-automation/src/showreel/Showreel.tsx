// PRIMNOX — 15 s showreel. 1920×1080 @ 60 fps, cut to a 120 BPM score.
//
//   00.00 BOOT     power-on, self-test, the dot is born
//   01.50 IDENT    wordmark slam, the dot lands as the period
//   03.50 SCRUB    PII is redacted on-device before anything leaves
//   06.50 SANDBOX  model code probes the AppContainer walls and is refused
//   09.00 ROUTE    any provider — then the network goes away and it keeps going
//   11.50 VERIFY   L0 → L4, the runtime is tested rather than asserted
//   13.00 END      P. unfurls into PRIMNOX., CRT power-off to a single dot
import React from "react";
import { AbsoluteFill, Sequence, staticFile, useCurrentFrame } from "remotion";
import { Audio } from "@remotion/media";
import { ensureShowreelFonts } from "./fonts";
import { C, CUT, H, W } from "./tokens";
import { EXPO_IN, QUART_IN, tween } from "./motion";
import { Blueprint, Hud, Substrate, WHIP_END } from "./layers";
import { Boot } from "./scenes/Boot";
import { Logo } from "./scenes/Logo";
import { SCRUB_FROM, Scrub } from "./scenes/Scrub";
import { SANDBOX_FROM, Sandbox } from "./scenes/Sandbox";
import { Local } from "./scenes/Local";
import { Verify } from "./scenes/Verify";
import { Outro } from "./scenes/Outro";

ensureShowreelFonts();

export const SHOWREEL_SCORE = "showreel/score.wav";

/** CRT power-off: squash to a scanline, then to a point. */
const useCrtOff = () => {
  const frame = useCurrentFrame();
  const start = CUT.end - 22;
  const sy = 1 - tween(frame, start, start + 8, QUART_IN) * 0.997;
  const sx = 1 - tween(frame, start + 8, start + 14, EXPO_IN) * 0.995;
  // The picture brightens as it squashes and burns out to a white line.
  const bright = 1 + 2.2 * tween(frame, start, start + 8, QUART_IN);
  const line = tween(frame, start + 6.5, start + 8.5, (x) => x);
  return { sx, sy, bright, line, collapsed: frame >= start + 14 };
};

export const Showreel: React.FC<{ withAudio?: boolean }> = ({
  withAudio = true,
}) => {
  const frame = useCurrentFrame();
  const crt = useCrtOff();
  const finalDot =
    crt.collapsed &&
    frame < CUT.end - 3 &&
    !(frame >= CUT.end - 6 && frame < CUT.end - 5);

  return (
    <AbsoluteFill style={{ background: C.bg, overflow: "hidden" }}>
      {withAudio ? <Audio src={staticFile(SHOWREEL_SCORE)} /> : null}

      <AbsoluteFill
        style={{
          transform: `scale(${crt.sx}, ${crt.sy})`,
          filter: crt.bright > 1 ? `brightness(${crt.bright})` : undefined,
          opacity: crt.collapsed ? 0 : 1,
        }}
      >
        <Blueprint />

        <Sequence
          from={CUT.boot}
          durationInFrames={CUT.logo - CUT.boot}
          name="Boot"
        >
          <Boot />
        </Sequence>
        <Sequence
          from={CUT.logo}
          durationInFrames={CUT.scrub - CUT.logo}
          name="Ident"
        >
          <Logo />
        </Sequence>
        <Sequence
          from={SCRUB_FROM}
          durationInFrames={WHIP_END - SCRUB_FROM}
          name="Scrub"
        >
          <Scrub />
        </Sequence>
        <Sequence
          from={SANDBOX_FROM}
          durationInFrames={CUT.local - SANDBOX_FROM}
          name="Sandbox"
        >
          <Sandbox />
        </Sequence>
        <Sequence
          from={CUT.local}
          durationInFrames={CUT.verify - CUT.local}
          name="Route"
        >
          <Local />
        </Sequence>
        <Sequence
          from={CUT.verify}
          durationInFrames={CUT.outro - CUT.verify}
          name="Verify"
        >
          <Verify />
        </Sequence>
        <Sequence
          from={CUT.outro}
          durationInFrames={CUT.end - CUT.outro}
          name="End"
        >
          <Outro />
        </Sequence>

        <Hud />

        {/* the collapsed picture burns out to a phosphor line */}
        <AbsoluteFill style={{ background: C.text, opacity: crt.line }} />
      </AbsoluteFill>

      {finalDot ? (
        <div
          style={{
            position: "absolute",
            left: W / 2 - 11,
            top: H / 2 - 11,
            width: 22,
            height: 22,
            background: C.redLine,
          }}
        />
      ) : null}

      <Substrate />
    </AbsoluteFill>
  );
};
