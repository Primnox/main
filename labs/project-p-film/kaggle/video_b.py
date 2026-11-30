# Project P anime teaser: Wan 2.2 TI2V-5B image-to-video, 5 s per clip at 960x544, 24 fps, on a Kaggle T4.
# Each clip starts from its chosen keyframe (read from the keyframe kernels' outputs).
import subprocess, sys, time, os, glob, gc, json
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers>=0.35", "transformers", "accelerate", "safetensors",
                "ftfy", "imageio", "imageio-ffmpeg"], check=True)
import torch, numpy as np
from PIL import Image
from diffusers import WanImageToVideoPipeline
from diffusers.utils import export_to_video

CLIPS = {
 "08_press": [
  "08_press_f303.png",
  "an old printer works in a wooden printing workshop, printed pages hanging on strings sway slightly, dust floats in the window light, the camera slowly pushes in"
 ],
 "09_library": [
  "09_library_s33.png",
  "a quiet candle-lit library at night, the candle flame flickers, dust drifts in the light, a reader slowly turns a page, the camera drifts slowly past the shelves"
 ],
 "10_computer": [
  "10_computer_s11.png",
  "a 1960s computer room, small lights blink on the cabinets, tape reels turn, an engineer types at the terminal, the camera slowly pushes toward the screen"
 ],
 "11_phones": [
  "11_phones_s11.png",
  "a rainy city street at night, rain falls softly, reflections ripple on the wet pavement, people stand still looking at their glowing phones, the camera holds still"
 ],
 "12_laptop": [
  "12_laptop_s22.png",
  "a dark bedroom at night, a person sits at a desk lit by a glowing laptop screen, city lights twinkle outside the window, the camera slowly moves closer"
 ],
 "13_datacenter": [
  "13_datacenter_s11.png",
  "night over a vast plain of low buildings, rows of small lights glow, mist drifts slowly, stars above, the camera holds still at a distance"
 ],
 "14_window": [
  "14_window_f303.png",
  "night, a dark building, its lit windows go dark one by one until a single window stays lit, mist drifts slowly, the camera holds still"
 ]
}
STYLE = ", hand-drawn anime film style, soft painted background, muted natural colors, calm, slow gentle motion"
NEG = ("text, watermark, logo, subtitles, oversaturated, neon, vivid colors, fast motion, shaky camera, camera shake, morphing, "
       "distorted face, distorted hands, extra fingers, blurry, flicker, 3d, photorealistic")
W, H = 960, 544

def find(fn):
    hits = glob.glob("/kaggle/input/**/" + fn, recursive=True)
    if not hits:
        print("missing", fn, glob.glob("/kaggle/input/*/*")[:20], flush=True)
        raise FileNotFoundError(fn)
    return hits[0]

t0 = time.time()
pipe = WanImageToVideoPipeline.from_pretrained("Wan-AI/Wan2.2-TI2V-5B-Diffusers", torch_dtype=torch.float16)
pipe.text_encoder.to("cuda:1")
emb = {}
with torch.no_grad():
    for name, (img, prompt) in CLIPS.items():
        pe, ne = pipe.encode_prompt(prompt=prompt + STYLE, negative_prompt=NEG, do_classifier_free_guidance=True,
                                    device=torch.device("cuda:1"))
        emb[name] = (pe.to("cpu"), ne.to("cpu"))
te = pipe.text_encoder; pipe.text_encoder = None; del te; gc.collect(); torch.cuda.empty_cache()
pipe.transformer.enable_group_offload(onload_device=torch.device("cuda:0"), offload_device=torch.device("cpu"),
                                      offload_type="block_level", num_blocks_per_group=2, use_stream=True, low_cpu_mem_usage=True)
pipe.vae.to("cuda:0", torch.float32); pipe.vae.enable_tiling()
print("ready", round(time.time() - t0), "s", flush=True)
report = {}
for name, (img, prompt) in CLIPS.items():
    t1 = time.time()
    image = Image.open(find(img)).convert("RGB").resize((W, H), Image.LANCZOS)
    pe, ne = emb[name]
    frames = pipe(image=image, prompt_embeds=pe.to("cuda:0"), negative_prompt_embeds=ne.to("cuda:0"), height=H, width=W,
                  num_frames=121, num_inference_steps=25, guidance_scale=5.0,
                  generator=torch.Generator("cpu").manual_seed(7)).frames[0]
    arr = np.asarray(frames)
    export_to_video(frames, f"/kaggle/working/{name}.mp4", fps=24)
    report[name] = {"seconds": round(time.time() - t1), "nan": bool(np.isnan(arr).any()), "mean": float(arr.mean())}
    print(name, report[name], flush=True)
    json.dump(report, open("/kaggle/working/report.json", "w"), indent=1)
    torch.cuda.empty_cache()
print("all done", round(time.time() - t0), "s", flush=True)
