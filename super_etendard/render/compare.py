#!/usr/bin/env python3
"""3-view comparison sheets: drawing | model | overlay, in a common metric frame.

The drawing (refs/aw_schem_3view.gif) is mapped with its own px/m (side 17.0,
plan/front 17.7, set by LENGTH and SPAN); the model views come from
render/match_<view>.jolt (fov 5 deg from 200 m, px/m in match_meta.json). The
side view is levelled by PITCH about the main axle so both are in the body frame.
Landmarks used for alignment: side = radome tip + fuselage reference line
(drawing y=427); plan = radome tip + centreline; front = centreline + radome centre.

usage: compare.py [out_dir]     (default out/match)
"""
import json
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
import params as P  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "out", "match")
META = json.load(open(os.path.join(HERE, "match_meta.json")))
DRAW = Image.open(os.path.join(ROOT, "refs", "aw_schem_3view.gif")).convert("L")
S = 60.0   # output px per metre
CX, CZ = 7.15, 1.9


def model(view):
    im = Image.open(os.path.join(OUT, f"model_{view}.png")).convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB"), im.split()[-1]


def sheet(view, size, model_aff, draw_aff, label):
    m, a = model(view)
    mt = m.transform(size, Image.AFFINE, model_aff, resample=Image.BICUBIC, fillcolor=(255, 255, 255))
    at = a.transform(size, Image.AFFINE, model_aff, resample=Image.BICUBIC)
    dt = DRAW.transform(size, Image.AFFINE, draw_aff, resample=Image.BICUBIC, fillcolor=255)
    ink = ImageOps.invert(dt).point(lambda v: 255 if v > 70 else 0)
    # overlay: model silhouette in light blue-grey, drawing lines in red on top
    ov = Image.new("RGB", size, (255, 255, 255))
    ov.paste((150, 175, 205), mask=at.point(lambda v: 255 if v > 128 else 0))
    edge = ImageChops.subtract(at.point(lambda v: 255 if v > 128 else 0),
                               at.point(lambda v: 255 if v > 128 else 0).filter(
                                   __import__("PIL.ImageFilter", fromlist=["x"]).MinFilter(3)))
    ov.paste((20, 40, 90), mask=edge)
    ov.paste((220, 20, 20), mask=ink)
    dr = Image.merge("RGB", [dt, dt, dt])
    w, h = size
    out = Image.new("RGB", (w, h * 3 + 60), (255, 255, 255))
    d = ImageDraw.Draw(out)
    for i, (img, t) in enumerate(((dr, "3-view drawing (aerospaceweb.org)"), (mt, "model (this build)"),
                                  (ov, "overlay: red = drawing lines, blue = model silhouette"))):
        out.paste(img, (0, 20 + i * (h + 20)))
        d.text((6, 4 + i * (h + 20)), f"{label} - {t}", fill=(0, 0, 0))
    out.save(os.path.join(OUT, f"compare_{view}.png"))
    ov.save(os.path.join(OUT, f"overlay_{view}.png"))
    print("wrote", os.path.join(OUT, f"compare_{view}.png"))


def run():
    # ---- side: canvas x in [-0.5, 15.0] m, z in [0, 4.5] m (body frame)
    k = META["side"]["px_per_m"]
    W, H = META["side"]["res"]
    x0, ztop = -0.5, 4.5
    size = (int(15.5 * S), int(4.5 * S))
    maff = (k / S, 0, W / 2 + (x0 - CX) * k, 0, k / S, H / 2 - (ztop - CZ) * k)
    daff = (17.0 / S, 0, 13.5 + 17.0 * x0, 0, 17.0 / S, 427 - 17.0 * (ztop - P.FRL))
    sheet("side", size, maff, daff, "SIDE (port)")
    # ---- plan: canvas x in [-0.5, 15.0], y in [-5.2, 5.2]
    k = META["top"]["px_per_m"]
    W, H = META["top"]["res"]
    size = (int(15.5 * S), int(10.4 * S))
    maff = (k / S, 0, W / 2 + (x0 - CX) * k, 0, k / S, H / 2 - 5.2 * k)
    s = 17.7
    daff = (0, -s / S, 134 + 5.2 * s, -s / S, 0, 372 - s * x0)
    sheet("top", size, maff, daff, "PLAN (top)")
    # ---- front: canvas y in [-5.2, 5.2], z in [0, 4.5]
    k = META["front"]["px_per_m"]
    W, H = META["front"]["res"]
    size = (int(10.4 * S), int(4.5 * S))
    maff = (k / S, 0, W / 2 - 5.2 * k, 0, k / S, H / 2 - (ztop - CZ) * k)
    zr = P.FRL - 0.22     # radome centre, level body frame (drawing: circle at y=66.5)
    daff = (s / S, 0, 134 - 5.2 * s, 0, s / S, 66.5 + s * (zr - ztop))
    sheet("front", size, maff, daff, "FRONT")


def sweep_sheet():
    """tile out/match/sweep_00..15.png (8 azimuths x 2 elevations) into one sheet."""
    files = [os.path.join(OUT, f"sweep_{i:02d}.png") for i in range(16)]
    if not all(os.path.exists(f) for f in files):
        return
    ims = [Image.open(f).convert("RGB") for f in files]
    w, h = ims[0].size
    sh = Image.new("RGB", (w * 4, h * 4), (255, 255, 255))
    for i, im in enumerate(ims):
        sh.paste(im, ((i % 4) * w, (i // 4) * h))
        ImageDraw.Draw(sh).text(((i % 4) * w + 4, (i // 4) * h + 4), str(i), fill=(0, 0, 0))
    sh.save(os.path.join(OUT, "sweep_sheet.png"))


if __name__ == "__main__":
    run()
    sweep_sheet()
