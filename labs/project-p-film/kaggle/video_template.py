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

CLIPS = __CLIPS__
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
