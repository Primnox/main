# Speed test: FastWan2.2 (3-step distilled Wan 2.2 TI2V-5B) for image-to-video on a Kaggle T4.
# Same keyframe and prompt as the good 25-step test; three variants, each timed.
import subprocess, sys, time, os, glob, gc
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers>=0.35", "transformers", "accelerate", "safetensors",
                "ftfy", "imageio", "imageio-ffmpeg"], check=True)
import torch, numpy as np
from PIL import Image
from diffusers import WanImageToVideoPipeline, WanTransformer3DModel, FlowMatchEulerDiscreteScheduler, UniPCMultistepScheduler
from diffusers.utils import export_to_video

class DMDScheduler(FlowMatchEulerDiscreteScheduler):
    # the distilled model's own schedule: predict the clean video, re-noise to the next level (1000, 757, 522)
    def set_timesteps(self, num_inference_steps=None, device=None, **kw):
        super().set_timesteps(sigmas=[1.0, 0.757, 0.522], device=device)

prompt = ("a lone prehistoric man with a spear walks slowly across the misty grassland, tall grass sways in the wind, birds fly far away, "
          "the camera holds still, hand-drawn anime film style, soft painted background, muted natural colors, calm, slow gentle motion")
img_path = glob.glob("/kaggle/input/**/05_walker_s33.png", recursive=True)[0]
# load only the distilled video model (two copies of the 5B model do not fit in the 29 GB of RAM)
fast = WanTransformer3DModel.from_pretrained("FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers", subfolder="transformer",
                                             torch_dtype=torch.float16, low_cpu_mem_usage=True)
pipe = WanImageToVideoPipeline.from_pretrained("Wan-AI/Wan2.2-TI2V-5B-Diffusers", transformer=fast, torch_dtype=torch.float16)
gc.collect()
pipe.text_encoder.to("cuda:1")
with torch.no_grad():
    pe, _ = pipe.encode_prompt(prompt=prompt, do_classifier_free_guidance=False, device=torch.device("cuda:1"))
pe = pe.to("cuda:0")
te = pipe.text_encoder; pipe.text_encoder = None; del te; gc.collect(); torch.cuda.empty_cache()
pipe.transformer.enable_group_offload(onload_device=torch.device("cuda:0"), offload_device=torch.device("cpu"),
                                      offload_type="block_level", num_blocks_per_group=2, use_stream=True, low_cpu_mem_usage=True)
pipe.vae.to("cuda:0", torch.float32); pipe.vae.enable_tiling()
unipc = pipe.scheduler
variants = [
    ("dmd3_544", DMDScheduler(shift=1.0, stochastic_sampling=True), 3, 960, 544),
    ("unipc6_544", unipc, 6, 960, 544),
    ("dmd3_704", DMDScheduler(shift=1.0, stochastic_sampling=True), 3, 1280, 704),
]
for name, sch, steps, w, h in variants:
    try:
        pipe.scheduler = sch
        image = Image.open(img_path).convert("RGB").resize((w, h), Image.LANCZOS)
        t1 = time.time()
        frames = pipe(image=image, prompt_embeds=pe, height=h, width=w, num_frames=121, num_inference_steps=steps,
                      guidance_scale=1.0, generator=torch.Generator("cpu").manual_seed(7)).frames[0]
        arr = np.asarray(frames)
        export_to_video(frames, f"/kaggle/working/fast_{name}.mp4", fps=24)
        print(name, "time", round(time.time() - t1), "s nan", bool(np.isnan(arr).any()), "mean", round(float(arr.mean()), 3), flush=True)
    except Exception as e:
        print(name, "FAILED", repr(e)[:500], flush=True)
    torch.cuda.empty_cache()
