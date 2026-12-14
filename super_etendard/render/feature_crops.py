#!/usr/bin/env python3
"""Feature crops photo | render from the SAME solved camera (matching-reference-photos 4b).

Each feature of refs/FEATURES.md is a 3D box in the level body frame. Its corners are
projected through the camera that photo_match.py solved for each photo; the bounding
box (padded) is cut from the photo and from the lit 2x render, and both are put side by
side at the same scale. A feature is cropped from a photo only where its box lies
mostly inside the frame and is big enough to read.

Output: out/match/crops/<feature>__<photo>.png  and  out/match/crops/<feature>.png
(all photos of one feature stacked).

usage: feature_crops.py [FEATURE ...]
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import params as P  # noqa: E402
from photo_match import PHOTOS, project  # noqa: E402

F = P.FRL
OUT = os.path.join(ROOT, "out", "match", "crops")
# name: (x0, x1, y0, y1, z0, z1) body frame, z relative to FRL; "world_z" boxes (gear) use
# absolute world heights and are only cropped from photos solved in the world frame.
FEAT = {
    "f01_radome": ((-0.10, 1.00), (-0.45, 0.45), (-0.65, 0.20)),
    "f02_fwd_fuselage_probe": ((0.40, 2.30), (-0.55, 0.55), (-0.70, 0.60)),
    "f03_canopy": ((1.60, 4.40), (-0.60, 0.60), (0.15, 1.05)),
    "f04_intake_port": ((2.90, 5.00), (-1.05, -0.15), (-0.65, 0.70)),
    "f04_intake_stbd": ((2.90, 5.00), (0.15, 1.05), (-0.65, 0.70)),
    "f05_trunk_wingroot": ((4.50, 8.60), (-1.40, 1.40), (-0.80, 0.90)),
    "f06_wing_port": ((5.00, 12.00), (-4.90, -0.40), (-0.70, 0.30)),
    "f06_wing_stbd": ((5.00, 12.00), (0.40, 4.90), (-0.70, 0.30)),
    "f07_fin": ((9.00, 14.45), (-0.30, 0.30), (0.50, 2.85)),
    "f08_tailplane": ((10.80, 14.40), (-2.05, 2.05), (0.90, 1.55)),
    "f09_rear_fuselage_pipe": ((10.80, 13.70), (-0.70, 0.70), (-0.70, 0.95)),
    "f10_nose_gear": ((2.00, 3.50), (-0.45, 0.45), "world", (0.0, 1.25)),
    "f12_main_gear_port": ((7.50, 9.10), (-2.15, -1.20), "world", (0.0, 1.45)),
    "f12_main_gear_stbd": ((7.50, 9.10), (1.20, 2.15), "world", (0.0, 1.45)),
    "f13_drop_tank_port": ((4.70, 9.80), (-2.95, -2.05), (-1.10, -0.05)),
    "f13_drop_tank_stbd": ((4.70, 9.80), (2.05, 2.95), (-1.10, -0.05)),
}
H_OUT = 380           # crop height in the sheets
MIN_PX = 45           # smaller than this on the photo: not readable


def corners(spec, frame):
    if len(spec) == 4:                 # world-height box
        (x0, x1), (y0, y1), _, (z0, z1) = spec
        if frame != "world":
            return None
        pts = []
        for x in (x0, x1):
            wx = P.to_world(x, 0, F)[0]
            for y in (y0, y1):
                for z in (z0, z1):
                    pts.append((wx, y, z))
        return np.array(pts)
    (x0, x1), (y0, y1), (z0, z1) = spec
    pts = [(x, y, F + z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    if frame == "world":
        pts = [P.to_world(*p) for p in pts]
    return np.array(pts)


def main():
    os.makedirs(OUT, exist_ok=True)
    rep = json.load(open(os.path.join(ROOT, "out", "match", "photo_match.json")))
    want = sys.argv[1:] or list(FEAT)
    index = {}
    for feat in want:
        rows = []
        for key, ph in PHOTOS.items():
            if key not in rep:
                continue
            frame = ph.get("frame", "body")
            X = corners(FEAT[feat], frame)
            if X is None:
                continue
            img = Image.open(os.path.join(ROOT, "refs", ph["file"])).convert("RGB")
            W, H = img.size
            q = np.array(rep[key]["cam"])
            uv = project(q, X, W, H)
            u0, v0 = uv.min(0)
            u1, v1 = uv.max(0)
            pad = 0.08 * max(u1 - u0, v1 - v0)
            u0, v0, u1, v1 = u0 - pad, v0 - pad, u1 + pad, v1 + pad
            area = (u1 - u0) * (v1 - v0)
            iu0, iv0, iu1, iv1 = max(u0, 0), max(v0, 0), min(u1, W), min(v1, H)
            if iu1 <= iu0 or iv1 <= iv0:
                continue
            inside = (iu1 - iu0) * (iv1 - iv0) / area
            if inside < 0.6 or min(iu1 - iu0, iv1 - iv0) < MIN_PX:
                continue
            box = tuple(int(round(v)) for v in (iu0, iv0, iu1, iv1))
            lit_p = os.path.join(ROOT, "out", "match", f"photo_{key}_lit2x.png")
            lit = Image.open(lit_p).convert("RGBA")
            bg = Image.new("RGBA", lit.size, (235, 235, 235, 255))
            bg.alpha_composite(lit)
            rc = bg.convert("RGB").crop(tuple(2 * v for v in box))
            pc = img.crop(box)
            s = H_OUT / pc.size[1]
            wo = int(pc.size[0] * s)
            pc = pc.resize((wo, H_OUT), Image.LANCZOS)
            rc = rc.resize((wo, H_OUT), Image.LANCZOS)
            pair = Image.new("RGB", (3 * wo + 24, H_OUT + 22), (255, 255, 255))
            pair.paste(pc, (0, 22))
            pair.paste(rc, (wo + 12, 22))
            pair.paste(Image.blend(pc, rc, 0.5), (2 * wo + 24, 22))
            d = ImageDraw.Draw(pair)
            d.text((4, 4), f"{feat} - photo {ph['file']} (crop {box}, x{s:.1f})", fill=(0, 0, 0))
            d.text((wo + 16, 4), f"model, same solved camera ({key})", fill=(0, 0, 0))
            d.text((2 * wo + 28, 4), "50/50 blend", fill=(0, 0, 0))
            p = os.path.join(OUT, f"{feat}__{key}.png")
            pair.save(p)
            rows.append(pair)
            index.setdefault(feat, []).append(key)
        if rows:
            Wm = max(r.size[0] for r in rows)
            sheet = Image.new("RGB", (Wm, sum(r.size[1] + 8 for r in rows)), (255, 255, 255))
            y = 0
            for r in rows:
                sheet.paste(r, (0, y))
                y += r.size[1] + 8
            sheet.save(os.path.join(OUT, f"{feat}.png"))
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=1)
    for k, v in index.items():
        print(k, v)


if __name__ == "__main__":
    main()
