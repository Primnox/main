# Keyframes for the 5-minute anime film (new shots). Animagine reads tag-style prompts best,
# so the main subject comes first in short tags, then the small details, all inside 77 tokens.
import subprocess, sys, time
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers>=0.32", "transformers", "accelerate", "safetensors"], check=True)
import torch
from diffusers import StableDiffusionXLPipeline

HEAD = "anime screencap, hand-drawn, muted natural colors, soft light, "
NEG = ("text, watermark, logo, signature, 3d, photorealistic, oversaturated, neon, vivid colors, chibi, "
       "animal ears, furry, bad hands, extra fingers, bad anatomy, blurry, lowres, jpeg artifacts, purple")
S = {
 "11b": "1girl, young woman reading a book by a window, 1800s dress, soft daylight, curtains, plant, quiet room",
 "11c": "scenery, a horse rider carrying a bag of letters along a country road, 1700s, fields, morning mist, trees, distant town",
 "12a": "1boy, telegraph operator tapping a brass telegraph key, 1800s office, paper tape, lamp, wooden desk, window",
 "12b": "no humans, scenery, telegraph poles and wires along a railway line at dusk, open plain, orange sky, distant train smoke",
 "12c": "no humans, a single glowing light bulb in a dark room, warm filament, old wooden table, wires, soft glow, shadows",
 "13a": "family listening to an old wooden radio in a 1930s living room, armchairs, lamp, evening, wallpaper, calm faces",
 "13b": "family watching a small black and white television at night, 1950s living room, glow on their faces, sofa, dark room",
 "13c": "no humans, scenery, rooftops with tv antennas at dusk, suburban houses, power lines, orange sky, birds",
 "14b": "no humans, close-up, old teletype machine printing on a roll of paper, 1960s, keys, metal, dim room, desk lamp",
 "14c": "two engineers in shirts and ties looking at a terminal screen in surprise, 1960s computer room, dim light, cabinets",
 "15a": "no humans, scenery, huge modern city at night seen from above, countless lit windows, roads of light, mist, calm",
 "15b": "people sitting in a train looking at phones, evening, window with passing city lights, soft glow on faces, quiet",
 "15c": "children in a classroom looking at laptops, daylight, desks, window, plants, calm",
 "16b": "close-up, hand holding a glowing smartphone, night, soft light on fingers, blurred city lights behind",
 "16c": "no humans, a smartphone lying on a bedside table at night glowing, dark bedroom, lamp off, glass of water, moonlight",
 "17b": "close-up, young person face lit by laptop screen, night, dark room, reflection in eyes, calm, focused",
 "17c": "close-up, fingers typing on a laptop keyboard at night, glowing screen, mug of tea, dark desk",
 "18b": "no humans, scenery, long corridor of tall server racks, rows of small blinking lights, cold blue light, cables, floor, perspective",
 "18c": "no humans, close-up, server rack, many small blinking green and blue lights, cables, metal, dark",
 "19b": "scenery, a person walking home along a quiet country road at dawn, seen from behind, far away, mist, fields, power lines",
 "19c": "no humans, scenery, a small house with one warm lit window at dawn, garden, mist, quiet road, trees"
}
pipe = StableDiffusionXLPipeline.from_pretrained("cagliostrolab/animagine-xl-4.0", torch_dtype=torch.float16).to("cuda")
tok = pipe.tokenizer
t0 = time.time()
for name, desc in S.items():
    text = HEAD + desc
    print(name, "tokens", len(tok(text).input_ids), flush=True)
    for seed in (11, 22, 33):
        img = pipe(prompt=text, prompt_2=text, negative_prompt=NEG, negative_prompt_2=NEG,
                   num_inference_steps=30, guidance_scale=6.0, width=1344, height=768,
                   generator=torch.Generator("cuda").manual_seed(seed)).images[0]
        img.save(f"/kaggle/working/{name}_k{seed}.png")
    print(name, "done", round(time.time() - t0), "s", flush=True)
