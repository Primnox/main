"""Narration with Kokoro TTS (voice am_michael), performed line by line from the voice direction.

Expression comes from per-phrase pace and the pauses between phrases (the model has no emotion control),
following the direction table: hushed and slow at the start, lighter for the 1969 "Lo.", grave and slow on the
copies line, a held beat before "It may be time to bring it home."

    <python with kokoro> narrate_tts.py OUT_DIR
Writes OUT_DIR/narr_NN.wav (24 kHz mono) and OUT_DIR/narration.json (start time and length of each line).
"""
import json
import os
import sys

import numpy as np
import soundfile as sf
from kokoro import KPipeline

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
SR = 24000
VOICE = "am_michael"

# (film start time, [(phrase, speed, pause after in seconds), ...]) ; speed 1.0 is the model's normal pace
LINES = [
    (5.0, [("Thirteen point eight billion years ago,", 0.80, 0.45), ("everything began.", 0.76, 0)]),
    (17.0, [("Out of the dark came stars,", 0.82, 0.35), ("and around them,", 0.82, 0.3), ("worlds.", 0.78, 0)]),
    (32.0, [("Nearly four billion years ago, on one small world,", 0.84, 0.6), ("life.", 0.74, 0)]),
    (47.0, [("Three hundred thousand years ago, on these plains, lives an unremarkable animal.", 0.9, 0.6),
            ("It is not fast.", 0.86, 0.45), ("It has no claws, no armour.", 0.86, 0)]),
    (61.0, [("Its one habit: it tells the others what it knows.", 0.88, 0.7),
            ("When an elder dies, a little of the world's knowledge goes with them.", 0.84, 0)]),
    (77.0, [("Over fifty thousand years ago, someone on an island in Indonesia paints a pig on a wall.", 0.9, 0.8),
            ("It is still here.", 0.8, 0)]),
    (92.0, [("Twelve thousand years ago, we plant the first seeds.", 0.88, 0.6), ("In time, there are cities.", 0.86, 0)]),
    (107.0, [("Five thousand years ago, writing arrives.", 0.88, 0.6),
             ("The earliest tablets are mostly records of grain and goods.", 0.9, 0)]),
    (122.0, [("A thought can now outlive the one who had it.", 0.84, 0.7), ("But only a few can read.", 0.86, 0)]),
    (137.0, [("In the fourteen fifties, a press.", 0.92, 0.5), ("Within fifty years, millions of books.", 0.95, 0)]),
    (152.0, [("Ideas begin to travel faster than armies.", 0.96, 0.5), ("Ordinary people read, and question, and argue.", 0.96, 0)]),
    (167.0, [("Then electricity.", 0.96, 0.5), ("A message that once took weeks by ship now takes minutes.", 0.98, 0)]),
    (182.0, [("Then voices through the air.", 0.92, 0.5), ("Then pictures, in every living room.", 0.88, 0)]),
    (196.0, [("In nineteen sixty-nine, one computer sends another its first message.", 0.92, 0.5),
             ("It is meant to say, login.", 0.9, 0.45), ("It crashes after two letters.", 0.9, 0.9), ("Lo.", 0.8, 0)]),
    (212.0, [("Within a lifetime, more than five billion of us are online.", 0.86, 0)]),
    (227.0, [("Most of what we know now fits in a pocket.", 0.84, 0)]),
    (242.0, [("And now, the animal does something new.", 0.84, 0.7), ("It asks a machine.", 0.8, 0)]),
    (257.0, [("Every question travels to a building far away.", 0.86, 0.8), ("And many of those buildings keep a copy.", 0.8, 0)]),
    (270.5, [("The animal that began by trusting its own memory has placed it in other hands.", 0.88, 1.1),
             ("It may be time to bring it home.", 0.78, 0)]),
    (291.0, [("Project P.", 0.78, 0)]),
]


def main():
    pa = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    info = []
    for n, (start, phrases) in enumerate(LINES, 1):
        parts = []
        for text, speed, pause in phrases:
            a = np.concatenate([np.asarray(x) for _, _, x in pa(text, voice=VOICE, speed=speed)])
            # trim the model's own leading/trailing silence so the pauses are exactly ours
            env = np.abs(a) > 0.01
            if env.any():
                i0, i1 = int(np.argmax(env)), len(a) - int(np.argmax(env[::-1]))
                a = a[max(0, i0 - 240):min(len(a), i1 + 480)]
            parts += [a, np.zeros(int(SR * pause), np.float32)]
        y = np.concatenate(parts).astype(np.float32)
        sf.write(os.path.join(OUT, f"narr_{n:02d}.wav"), y, SR)
        info.append({"line": n, "start": start, "length": round(len(y) / SR, 3)})
        print(f"line {n:2d}  start {start:6.1f}  length {len(y) / SR:5.2f} s  ends {start + len(y) / SR:6.1f}")
    json.dump(info, open(os.path.join(OUT, "narration.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
