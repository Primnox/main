"""Rasterize Natural Earth land (public domain, via world-atlas) to an equirectangular mask."""
import json, sys
from PIL import Image, ImageDraw, ImageFilter
topo = json.load(open(sys.argv[1]))
sx, sy = topo["transform"]["scale"]; tx, ty = topo["transform"]["translate"]
arcs = []
for arc in topo["arcs"]:
    x = y = 0; pts = []
    for dx, dy in arc:
        x += dx; y += dy; pts.append((x * sx + tx, y * sy + ty))
    arcs.append(pts)
def ring(idx):
    out = []
    for i in idx:
        a = arcs[i] if i >= 0 else arcs[~i][::-1]
        out.extend(a if not out else a[1:])
    return out
W, H, SS = 2048, 1024, 2
img = Image.new("L", (W * SS, H * SS), 0); dr = ImageDraw.Draw(img)
geoms = topo["objects"]["land"]["geometries"]
for g in geoms:
    polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
    for poly in polys:
        for k, r in enumerate(poly):
            raw = ring(r)
            if len(raw) < 3:
                continue
            # unwrap longitude so a ring crossing the date line stays continuous
            un = [list(raw[0])]
            for lon, lat in raw[1:]:
                prev = un[-1][0]
                while lon - prev > 180: lon -= 360
                while lon - prev < -180: lon += 360
                un.append([lon, lat])
            span = un[-1][0] - un[0][0]
            if abs(span) > 300:  # ring winds round a pole (Antarctica): close it along the pole
                pole = -90 if min(p[1] for p in un) < 0 else 90
                un += [[un[-1][0], pole], [un[0][0], pole]]
            for off in (-360, 0, 360):
                pts = [((lon + off + 180) / 360 * W * SS, (90 - lat) / 180 * H * SS) for lon, lat in un]
                dr.polygon(pts, fill=255 if k == 0 else 0)
img = img.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2))
img.save(sys.argv[2], optimize=True)
print("ok", img.size)
