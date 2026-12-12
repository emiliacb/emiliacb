#!/usr/bin/env python3
"""fisheye.py IN.png OUT.png SRC_VFOV_DEG [STRENGTH] [OUT_W OUT_H] [HFOV_FRAC]

Remaps a rectilinear render to a mild fisheye. Each output pixel's ray
angle theta follows a blend of rectilinear (r = f tan t) and stereographic
(r = 2f tan(t/2)) projection, then samples the source render along that ray
(bicubic). STRENGTH 0 = no change, 1 = full stereographic. The output keeps
HFOV_FRAC (default 0.88) of the source's horizontal field of view: render
the source a little wider than the final frame so the corners stay inside it.
The centre is magnified and straight lines bow outward.
"""
import math
import sys

import numpy as np
from PIL import Image

src_path, out_path, vfov = sys.argv[1], sys.argv[2], float(sys.argv[3])
k = float(sys.argv[4]) if len(sys.argv) > 4 else 0.55
img = Image.open(src_path).convert("RGB")
W, H = img.size
ow, oh = (int(sys.argv[5]), int(sys.argv[6])) if len(sys.argv) > 6 else (W, H)
frac = float(sys.argv[7]) if len(sys.argv) > 7 else 0.88

f_src = (H / 2) / math.tan(math.radians(vfov) / 2)          # rectilinear focal (px)
half_w_angle = math.atan((W / 2) / f_src) * frac


def fwd(t, f):  # angle -> radius for the blended projection
    return (1 - k) * f * np.tan(t) + k * 2 * f * np.tan(t / 2)


# choose output focal so the horizontal edge keeps the same angle
f_out = (ow / 2) / ((1 - k) * math.tan(half_w_angle) + k * 2 * math.tan(half_w_angle / 2))
ys, xs = np.mgrid[0:oh, 0:ow].astype(np.float64)
dx, dy = xs - (ow - 1) / 2, ys - (oh - 1) / 2
r_out = np.hypot(dx, dy)
# invert the blend numerically: monotonic in t
t_tab = np.linspace(0, math.radians(89), 20000)
r_tab = fwd(t_tab, f_out)
t = np.interp(r_out, r_tab, t_tab)
r_src = f_src * np.tan(t)
scale = np.where(r_out > 1e-9, r_src / np.maximum(r_out, 1e-9), f_src / f_out)
sx = dx * scale + (W - 1) / 2
sy = dy * scale + (H - 1) / 2

# bicubic sampling via PIL: build a mapping by sampling with scipy-free approach
a = np.asarray(img).astype(np.float32)


def cubic(x):
    x = np.abs(x)
    return np.where(x <= 1, 1.5 * x**3 - 2.5 * x**2 + 1,
                    np.where(x < 2, -0.5 * x**3 + 2.5 * x**2 - 4 * x + 2, 0))


x0, y0 = np.floor(sx).astype(int), np.floor(sy).astype(int)
acc = np.zeros((oh, ow, 3), np.float32)
wsum = np.zeros((oh, ow, 1), np.float32)
for j in range(-1, 3):
    wy = cubic(sy - (y0 + j))[..., None]
    yy = np.clip(y0 + j, 0, H - 1)
    for i in range(-1, 3):
        wx = cubic(sx - (x0 + i))[..., None]
        xx = np.clip(x0 + i, 0, W - 1)
        w = (wx * wy).astype(np.float32)
        acc += a[yy, xx] * w
        wsum += w
outa = np.clip(acc / np.maximum(wsum, 1e-6), 0, 255).astype(np.uint8)
Image.fromarray(outa).save(out_path)
bad = (sx < 0) | (sx > W - 1) | (sy < 0) | (sy > H - 1)
print(f"fisheye: {W}x{H} vfov {vfov} -> {ow}x{oh}, strength {k}, out-of-source px {int(bad.sum())}")
