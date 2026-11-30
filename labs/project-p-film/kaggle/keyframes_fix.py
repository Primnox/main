# Keyframes redo for the scenes that missed their subject in v5. Animagine reads tag-style prompts best,
# so the main subject comes first in short tags, then the small details, all inside 77 tokens.
import subprocess, sys, time
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers>=0.32", "transformers", "accelerate", "safetensors"], check=True)
import torch
from diffusers import StableDiffusionXLPipeline

HEAD = "anime screencap, hand-drawn, muted natural colors, soft light, "
NEG = ("text, watermark, logo, signature, 3d, photorealistic, oversaturated, neon, vivid colors, chibi, "
       "animal ears, furry, bad hands, extra fingers, bad anatomy, blurry, lowres, jpeg artifacts, purple")
S = {
 "01_dark": "no humans, scenery, outer space, very dark, black sky, few faint stars, thin dark nebula dust, tiny distant galaxy, "
            "faint blue glow at edge, vignette, empty, quiet, minimalism",
 "03_earth": "no humans, scenery, planet earth seen from orbit, outer space, blue ocean, white swirling clouds, "
             "thin glowing atmosphere on the curved edge, night side dark, black space, stars, small moon far away",
 "04_savanna": "no humans, scenery, african savanna, high aerial view, dawn, scattered acacia trees, morning mist, "
               "golden grassland, winding dry riverbed, distant hills, flock of birds, long tree shadows, sunrise glow",
 "07_clay": "close-up, pov hands, holding reed stylus, writing cuneiform on wet clay tablet, wedge marks, "
            "oil lamp, wooden table, stacked clay tablets, clay jar, mud brick wall, dust particles, dim warm light",
 "08_press": "1boy, old man, apron, pulling lever of wooden printing press, medieval workshop, printed pages hanging on strings, "
             "stacks of paper, type trays, ink balls, wooden beams, window light, candle",
 "13_datacenter": "no humans, scenery, night, huge long windowless industrial building alone on empty plain, rows of small lights, "
                  "security fence, empty road leading to it, power lines, starry sky, low mist, distant mountains",
 "14_window": "no humans, scenery, night, huge dark industrial building, one single lit window, all other windows dark, "
              "starry sky, low mist, empty road, power lines, distant hills, stillness, darkness",
}
pipe = StableDiffusionXLPipeline.from_pretrained("cagliostrolab/animagine-xl-4.0", torch_dtype=torch.float16).to("cuda")
tok = pipe.tokenizer
t0 = time.time()
for name, desc in S.items():
    text = HEAD + desc
    print(name, "tokens", len(tok(text).input_ids), flush=True)
    for seed in (101, 202, 303, 404):
        img = pipe(prompt=text, prompt_2=text, negative_prompt=NEG, negative_prompt_2=NEG,
                   num_inference_steps=30, guidance_scale=6.0, width=1344, height=768,
                   generator=torch.Generator("cuda").manual_seed(seed)).images[0]
        img.save(f"/kaggle/working/{name}_f{seed}.png")
    print(name, "done", round(time.time() - t0), "s", flush=True)
