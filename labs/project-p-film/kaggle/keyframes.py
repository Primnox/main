# Keyframes for the Project P anime teaser: 14 scenes x 3 seeds, Animagine XL 4.0 on a Kaggle T4.
# Long, detailed prompts go through Compel so nothing past CLIP's 77 tokens is cut off.
import subprocess, sys, time
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers>=0.32", "transformers", "accelerate", "safetensors", "compel"], check=True)
import torch
from diffusers import StableDiffusionXLPipeline
from compel import Compel, ReturnedEmbeddingsType

STYLE = ("masterpiece, best quality, hand-drawn anime film style, soft painted background, muted natural colors, "
         "gentle cinematic lighting, calm atmosphere, wide cinematic shot, highly detailed scenery")
NEG = ("text, watermark, logo, signature, 3d render, photorealistic, oversaturated, neon, vivid colors, chibi, "
       "animal, bear, furry, mascot, distorted hands, extra fingers, bad anatomy, blurry, lowres, jpeg artifacts")

S = {
 "01_dark": "deep space almost completely dark, a few faint distant stars, a thin veil of dark nebula dust, tiny far galaxies like specks, "
            "subtle cosmic haze, a faint blue glow at one edge, scattered star clusters, soft vignette, depth of field, quiet emptiness",
 "02_stars": "deep space, a distant spiral galaxy glowing softly, countless small stars, wisps of dust lanes, a faint star-forming nebula, "
             "tiny blue young stars, dark gaps between stars, a few bright stars with gentle glow, layered depth, cosmic clouds",
 "03_earth": "planet earth seen from space, thin blue atmosphere glowing at the edge, white swirling clouds, dark blue oceans, "
             "a curved horizon, faint sunlight on the limb, small cloud shadows, the moon tiny in the distance, stars behind, night side dark",
 "04_savanna": "vast grassy savanna at dawn seen from above through thin clouds, pale morning mist, scattered acacia trees, "
               "a winding dry riverbed, distant low hills, herds of tiny animals far away, soft golden light on the horizon, "
               "long tree shadows, dew on grass, birds in the sky, gentle haze layers",
 "05_walker": "a lone prehistoric human man wearing simple fur clothing walking across a misty grassy savanna at dawn, seen from far away, "
              "carrying a wooden spear, acacia trees, tall grass swaying, distant hills, rising sun behind mist, footprints in dew, "
              "birds flying, a small stream, rocks, soft morning haze",
 "06_fire": "night, a small group of prehistoric humans, men women and a child, wearing fur clothing, sitting close around a campfire, "
            "warm firelight on their faces and hands, one elder speaking, sparks rising, stone tools on the ground, a cave entrance behind, "
            "dried meat on sticks, a sleeping child, stars above, dark trees, smoke curling",
 "07_clay": "close up of a weathered human hand pressing a reed stylus into a wet clay tablet with small wedge-shaped cuneiform marks, "
            "warm dim oil lamp light, a wooden table, more finished tablets stacked, a clay jar, reed pens, a woven mat, "
            "an ancient mud-brick room, a small window with evening light, dust in the air",
 "08_press": "a dim wooden printing workshop in the 1450s, an old hand-operated printing press, a printer in an apron pulling the press bar, "
             "freshly printed pages hanging to dry on strings, stacks of paper, trays of metal type, ink balls, a wooden beam ceiling, "
             "soft window light, an apprentice carrying paper, candles, ink-stained hands",
 "09_library": "a quiet old library at night, tall wooden shelves of leather-bound books, a reader at a desk with a candle, open books, "
               "a ladder against the shelves, scrolls, a globe, dust drifting in candlelight, arched windows with moonlight, "
               "a sleeping cat on a chair, maps on the wall, warm wood tones",
 "10_computer": "a dim 1960s computer room, tall computer cabinets with small blinking lights and spinning tape reels, "
                "a monochrome terminal screen with a cursor, two engineers in shirts and ties, punch cards on a desk, a rotary phone, "
                "cables on the floor, coffee cups, a clock on the wall, fluorescent ceiling lights dimmed",
 "11_phones": "night, a quiet city street, people standing at a crosswalk, their faces softly lit by phone screens, "
              "a traffic light, rain-wet pavement reflections, a bus stop, shop windows glowing softly, a cyclist, "
              "an umbrella, steam from a manhole, distant traffic lights, soft fog, overhead wires",
 "12_laptop": "a dark bedroom at night, a young person seen from behind sitting at a desk, laptop screen glowing, "
              "a window with distant city lights, a desk lamp turned off, a mug of tea, books, headphones, a plant, "
              "posters on the wall, a cat on the bed, cables, a phone face down, soft moonlight",
 "13_datacenter": "night, a huge remote data center building alone on a dark plain, rows of small lit windows, cooling towers, "
                  "a security fence, a lonely road leading to it, power lines, faint mist, a starry sky, distant mountains, "
                  "a parked truck, small lights blinking on the roof",
 "14_window": "night, a huge dark building with only a single small window still lit, everything else dark, a starry sky, "
              "faint mist on the ground, a lonely road, power lines, silhouettes of distant hills, a quiet calm stillness",
}

pipe = StableDiffusionXLPipeline.from_pretrained("cagliostrolab/animagine-xl-4.0", torch_dtype=torch.float16).to("cuda")
compel = Compel(tokenizer=[pipe.tokenizer, pipe.tokenizer_2], text_encoder=[pipe.text_encoder, pipe.text_encoder_2],
                returned_embeddings_type=ReturnedEmbeddingsType.PENULTIMATE_HIDDEN_STATES_NON_NORMALIZED,
                requires_pooled=[False, True], truncate_long_prompts=False)
t0 = time.time()
for name, desc in S.items():
    # encoding both together pads them to the same length
    cond, pooled = compel([desc + ", " + STYLE, NEG])
    pe2, ne2, pp, neg_p = cond[0:1], cond[1:2], pooled[0:1], pooled[1:2]
    for seed in (11, 22, 33):
        img = pipe(prompt_embeds=pe2, pooled_prompt_embeds=pp, negative_prompt_embeds=ne2, negative_pooled_prompt_embeds=neg_p,
                   num_inference_steps=30, guidance_scale=5.5, width=1344, height=768,
                   generator=torch.Generator("cuda").manual_seed(seed)).images[0]
        img.save(f"/kaggle/working/{name}_s{seed}.png")
    print(name, "done", round(time.time() - t0), "s", flush=True)
