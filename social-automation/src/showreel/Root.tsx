import { Composition } from "remotion";
import { Showreel } from "./Showreel";
import { DURATION, FPS, H, W } from "./tokens";

export const ShowreelRoot: React.FC = () => (
  <Composition
    id="PrimnoxShowreel"
    component={Showreel}
    durationInFrames={DURATION}
    fps={FPS}
    width={W}
    height={H}
    defaultProps={{ withAudio: true }}
  />
);
