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
 "01b": "no humans, scenery, outer space, darkness, a single tiny point of white light in the center, faint glow, black background, minimalism",
 "01c": "no humans, scenery, outer space, glowing gas clouds spreading in darkness, soft white and blue nebula, faint stars, dust, depth",
 "02b": "no humans, scenery, outer space, a young bright star surrounded by a flat ring of dust, small forming planets, faint stars, soft glow",
 "02c": "no humans, scenery, outer space, a rocky grey planet close up, a bright distant sun, thin crescent of light on the planet, stars",
 "03b": "no humans, scenery, ancient ocean shore at dawn, waves on black volcanic rocks, misty sky, pale sun, steam, wet stones, horizon",
 "03c": "no humans, scenery, underwater, shallow sea, sunbeams from above, tiny glowing simple cells floating, bubbles, soft blue light, sand",
 "04c": "1boy, prehistoric man, fur clothing, close-up, side view, looking at the horizon, wind in hair, misty grassland, dawn light, calm",
 "05b": "close-up, old man, prehistoric elder, fur clothing, hands gesturing, telling a story, campfire light, children listening, night, sparks",
 "05c": "prehistoric family sitting quietly in a cave, an old man lying asleep under a fur blanket, dim dying fire, sad, night, smoke, stone walls",
 "06a": "scenery, small group of prehistoric people walking far away across a vast plain toward snowy mountains, morning, long shadows, wind",
 "06b": "scenery, prehistoric people walking along a sea coast at sunset, seen from far away, waves, cliffs, birds, golden light, footprints in sand",
 "06c": "no humans, scenery, night, a small camp with a fire under a huge starry sky, milky way, tents of hide, hills, quiet",
 "07a": "close-up, hands, planting seeds in dark soil, early farmer, morning light, small sprouts, dirt, simple clothes, field",
 "07b": "scenery, small field of golden wheat beside simple mud huts, early farming village, smoke from a roof, morning, distant hills",
 "07c": "no humans, scenery, ancient mesopotamian city at dusk, mud brick walls, a tall stepped ziggurat, river, palm trees, lamps, warm light",
 "08b": "no humans, scenery, ancient storeroom, shelves of clay tablets, sacks of grain, clay jars, a small window, dust in light, mud brick",
 "08c": "1boy, ancient scribe sitting cross-legged writing on a clay tablet, simple robe, oil lamp, mud brick room, tablets beside him, calm",
 "09b": "1boy, monk copying a manuscript by candlelight, quill pen, old book, stone room, arched window, ink pot, night, calm",
 "09c": "crowd of medieval peasants looking up at a scholar reading from a scroll in a village square, curious faces, morning, houses",
 "10b": "close-up, hands setting small metal type letters into a wooden tray, ink, old printing workshop, window light, detailed",
 "10c": "no humans, scenery, old bookshop full of stacks of printed books, wooden shelves, warm window light, dust, ladders, 1500s",
 "11a": "old coffeehouse, 1700s, people sitting at wooden tables reading pamphlets and arguing, pipes, cups, candles, window light, lively"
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
