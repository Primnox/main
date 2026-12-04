"""Cuts a person out of a green-screen image for the primnox.tech drawing.

    python3 scripts/site_cutout.py in.png out.png

Keys out the green backdrop (its hue is read from the image's edges; a lime
hi-vis vest at hue ~70 is kept), removes green spill on the edges, keeps only the person, and crops.
Then resize to 320 px tall and save as WebP into website/assets/img/.
"""
import sys, numpy as np
from PIL import Image, ImageFilter
src, out = sys.argv[1], sys.argv[2]
im = Image.open(src).convert('RGB'); a = np.asarray(im).astype(np.float32) / 255
r, g, b = a[..., 0], a[..., 1], a[..., 2]
mx, mn = a.max(-1), a.min(-1); d = mx - mn + 1e-6
hue = np.where(mx == g, 60 * ((b - r) / d) + 120, np.where(mx == r, (60 * ((g - b) / d)) % 360, 60 * ((r - g) / d) + 240))
sat = d / (mx + 1e-6)
# the backdrop's own hue, read from a frame around the edges (greens vary by image)
edge = np.zeros(hue.shape, bool); edge[:20] = edge[-20:] = True; edge[:, :20] = edge[:, -20:] = True
bg = edge & (g > np.maximum(r, b) + 0.08)
center = float(np.median(hue[bg])) if bg.any() else 135.0
print('backdrop hue', round(center))
# The backdrop is a mid green (hue ~135). The hi-vis vest is lime (hue ~70), so key only 100-170.
green = np.clip((sat - 0.2) / 0.15, 0, 1) * np.clip(1 - np.abs(hue - center) / 35, 0, 1) * np.clip((g - np.maximum(r, b)) / 0.12, 0, 1)
alpha = 1 - green
alpha_img = Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
alpha = np.asarray(alpha_img).astype(np.float32) / 255
# backdrop grain leaves faint specks: anything under 20% is backdrop
alpha = np.clip((alpha - 0.2) / 0.6, 0, 1)
# despill: pull green down to the other channels on the edges
g2 = np.minimum(g, np.maximum(r, b) * 1.02 + 0.02)
spill = np.clip((g - np.maximum(r, b)) / 0.2, 0, 1) * (alpha < 0.999)
g = g * (1 - spill) + g2 * spill
# keep only the person: the largest connected shape (plus anything big touching it)
from scipy import ndimage
lab, n = ndimage.label(alpha > 0.1)
if n > 1:
    sizes = ndimage.sum(np.ones_like(alpha), lab, range(1, n + 1))
    keep = np.isin(lab, 1 + np.where(sizes >= sizes.max() * 0.02)[0])
    alpha = alpha * ndimage.binary_dilation(keep, iterations=2)
rgba = np.dstack([r, g, b, alpha])
img = Image.fromarray((rgba * 255).astype(np.uint8), 'RGBA')
bbox = img.getchannel('A').point(lambda v: 255 if v > 24 else 0).getbbox()
img = img.crop((max(0, bbox[0] - 4), max(0, bbox[1] - 4), bbox[2] + 4, bbox[3] + 4))
img.save(out)
print(out, img.size)
