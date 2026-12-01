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
 "01b": [
  "01b_k11.png",
  "a tiny point of light in the dark slowly grows brighter and blooms softly outward, the camera holds still"
 ],
 "01c": [
  "01c_k33.png",
  "glowing gas clouds slowly spread and swirl through dark space, the camera drifts forward very slowly, then the camera pushes forward into the glowing cloud until soft white light fills the whole frame"
 ],
 "02b": [
  "02b_k33.png",
  "a young star glows, its ring of dust slowly turns, small planets drift along it, the camera holds still"
 ],
 "02c": [
  "02c_k33.png",
  "a rocky planet slowly turns as sunlight creeps across it, the camera slowly approaches, then the camera pushes forward into the bright sunlight until light fills the whole frame"
 ],
 "03b": [
  "03b_k22.png",
  "waves slowly roll onto black volcanic rocks, mist drifts, the pale sun rises, the camera holds still"
 ],
 "03c": [
  "03c_k22.png",
  "tiny glowing cells drift slowly in shallow water, sunbeams sway, bubbles rise, the camera drifts slowly, then the camera rises toward the bright water surface until light fills the whole frame"
 ],
 "04c": [
  "04c_k33.png",
  "a prehistoric man looks at the horizon, the wind moves his hair, he blinks slowly, mist drifts behind him, then the camera pushes forward into the tall grass until the grass fills the whole frame"
 ],
 "05c": [
  "05c_k22.png",
  "a family sits quietly beside a sleeping old man, the dim fire flickers low, smoke drifts, the camera slowly moves closer, then the camera pushes slowly into the dim fire until warm glowing embers fill the whole frame"
 ],
 "06a": [
  "06a_k22.png",
  "a small group of people walks slowly across the vast plain toward the mountains, grass sways, clouds drift, the camera holds still"
 ],
 "06b": [
  "06b_k33.png",
  "people walk slowly along the shore at sunset, waves roll in, birds fly, the camera holds still"
 ],
 "06c": [
  "06c_k33.png",
  "a small campfire flickers under the slowly turning starry sky, smoke rises, then the camera pushes forward into the campfire until the flames fill the whole frame"
 ],
 "07a": [
  "07a_k22.png",
  "hands slowly press seeds into dark soil, morning light moves across the field, the camera holds still"
 ],
 "07b": [
  "07b_k22.png",
  "golden wheat sways in the wind beside mud huts, smoke rises slowly from a roof, the camera drifts slowly"
 ],
 "07c": [
  "07c_k11.png",
  "dusk over an ancient city, lamps begin to glow, the river flows slowly, the camera slowly pushes in, then the camera pushes forward into the golden dusk light over the city until light fills the whole frame"
 ],
 "08b": [
  "08b_k33.png",
  "dust drifts slowly through a beam of light in a storeroom of clay tablets and grain sacks, the camera slides slowly along the shelves"
 ],
 "08c": [
  "08c_k22.png",
  "a scribe slowly writes on a clay tablet, the oil lamp flickers, then the camera pushes into the oil lamp flame until warm light fills the whole frame"
 ],
 "09b": [
  "09b_k22.png",
  "a monk slowly writes with a quill by candlelight, the flame flickers, the camera slowly moves closer"
 ],
 "09c": [
  "09c_k33.png",
  "a scholar reads from a scroll to a quiet crowd, people listen, a light wind moves their clothes, then the camera pushes forward into the scroll until the old paper fills the whole frame"
 ],
 "10b": [
  "10b_k33.png",
  "hands slowly place small metal letters into a wooden tray, window light shifts, the camera holds still"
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
