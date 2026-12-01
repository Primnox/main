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
 "05b": "1boy, old man, prehistoric elder with grey beard, fur clothing, sitting by a campfire, raising one hand while telling a story, two children listening, night, firelight, sparks, cave",
 "11c": "1boy, rider on a brown horse on a country road, 1700s coat and tricorn hat, leather mail bag, fields, morning mist, trees, distant town, side view",
 "13a": "family, father mother and two children sitting together listening to an old wooden radio, 1930s living room, armchairs, lamp, evening, warm light",
 "14b": "no humans, close-up, old teletype machine with a roll of paper coming out, round keys, metal body, 1960s office desk, dim light",
 "16c": "no humans, still life, smartphone lying face up on a wooden bedside table, glowing screen, dark bedroom at night, glass of water, moonlight"
}
pipe = StableDiffusionXLPipeline.from_pretrained("cagliostrolab/animagine-xl-4.0", torch_dtype=torch.float16).to("cuda")
tok = pipe.tokenizer
t0 = time.time()
for name, desc in S.items():
    text = HEAD + desc
    print(name, "tokens", len(tok(text).input_ids), flush=True)
    for seed in (44, 55, 66, 77):
        img = pipe(prompt=text, prompt_2=text, negative_prompt=NEG, negative_prompt_2=NEG,
                   num_inference_steps=30, guidance_scale=6.0, width=1344, height=768,
                   generator=torch.Generator("cuda").manual_seed(seed)).images[0]
        img.save(f"/kaggle/working/{name}_k{seed}.png")
    print(name, "done", round(time.time() - t0), "s", flush=True)
