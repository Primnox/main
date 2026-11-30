# Anime-style sample frames for the Project P teaser, on Kaggle GPU (T4).
import subprocess, sys, time
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers>=0.32", "transformers", "accelerate", "safetensors"], check=True)
import torch
from diffusers import AutoPipelineForText2Image, StableDiffusionXLPipeline
style = ", hand-drawn anime film style, soft painted background, muted natural colors, gentle cinematic lighting, calm atmosphere, wide cinematic shot"
neg = "text, watermark, logo, 3d render, photorealistic, oversaturated, neon, vivid colors, distorted hands, extra fingers, blurry, lowres"
scenes = {
 "1_savanna": "a lone early human in simple animal-hide clothing walking across a misty grassy savanna at dawn, acacia trees, seen from far away",
 "2_fire": "night, a small group of early humans in animal hides sitting around a campfire, firelight on their faces and hands",
 "3_laptop": "a dark bedroom at night, a young person seen from behind at a desk, laptop screen glowing, window with distant city lights",
}
t = time.time()
p = AutoPipelineForText2Image.from_pretrained("stabilityai/sdxl-turbo", torch_dtype=torch.float16, variant="fp16").to("cuda")
for n, s in scenes.items():
    p(prompt=s + style, num_inference_steps=4, guidance_scale=0.0, width=1024, height=576, generator=torch.Generator("cuda").manual_seed(7)).images[0].save(f"/kaggle/working/turbo_{n}.png")
print("turbo done", round(time.time() - t), "s", flush=True)
del p; torch.cuda.empty_cache()
t = time.time()
p = StableDiffusionXLPipeline.from_pretrained("cagliostrolab/animagine-xl-4.0", torch_dtype=torch.float16).to("cuda")
for n, s in scenes.items():
    p(prompt=s + style + ", masterpiece, best quality", negative_prompt=neg, num_inference_steps=28, guidance_scale=5.0,
      width=1344, height=768, generator=torch.Generator("cuda").manual_seed(7)).images[0].save(f"/kaggle/working/animagine_{n}.png")
print("animagine done", round(time.time() - t), "s", flush=True)
