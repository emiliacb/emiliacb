#!/usr/bin/env python3
"""Feature crops photo | render from the SAME solved camera (matching-reference-photos 4b).

Each feature of refs/FEATURES.md is a 3D box in the level body frame. r4c:
  * r4f: every photo whose camera error is under 1 % of the length is cropped (no pass/fail
    gate any more); each crop prints the camera error near the part (nearest landmarks);
  * the crop window comes from the model pixels that are VISIBLE in that photo's solved
    view and whose 3D point (planar depth Z + Cryptomatte coverage from the EXR written by
    photo_match.py) lies inside the box: a feature hidden behind another is not cropped;
  * the render is a path-traced window of the un-rolled solved view (lens + shift, never a
    frame above 4096 px) and the photo is de-rolled to the same frame, so both are pixel
    for pixel the same camera.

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
import photo_match as pm  # noqa: E402
from photo_match import PHOTOS  # noqa: E402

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
MIN_PX = 40           # smaller than this on the photo: not readable
MIN_VIS = 150         # visible model pixels inside the box, else hidden / not in frame
SPP = int(os.environ.get("CROP_SPP", 64))
MAX_RMS_PCT = 1.0     # fit RMS above 1 % of the length: camera too far off to compare
TAG = os.environ.get("CROP_TAG", "")


def local_error(rep_k, ph, q, W, H, box):
    """camera error near a crop: residuals (px) of the fitted / held-out landmarks whose
    photo position is nearest the crop window (the 3 nearest), and the px per metre there."""
    res = rep_k.get("residual_px", {}); kinds = rep_k.get("kind", {})
    cu, cv = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    near = []
    for n, r in res.items():
        if kinds.get(n) not in ("fit", "hold") or n not in ph["pts"]:
            continue
        u, v = ph["pts"][n]
        near.append((np.hypot(u - cu, v - cv), n, r))
    near.sort()
    near = near[:3]
    return (max(r for _, _, r in near) if near else None), [n for _, n, _ in near]


def inside(spec, Pw, frame):
    """mask of 3D points (photo frame) inside the feature box."""
    x, y, z = Pw[..., 0], Pw[..., 1], Pw[..., 2]
    if len(spec) == 4:                                  # world-height box (gear)
        if frame != "world":
            return None
        (x0, x1), (y0, y1), _, (z0, z1) = spec
        ca, sa = np.cos(np.radians(P.PITCH)), np.sin(np.radians(P.PITCH))
        xbody = P.MAIN_X + (x - P.MAIN_X) * ca - (z - P.MAIN_R) * sa
        return (xbody > x0) & (xbody < x1) & (y > y0) & (y < y1) & (z > z0) & (z < z1)   # z = world height
    (x0, x1), (y0, y1), (z0, z1) = spec
    if frame == "world":                                 # world -> level body frame
        ca, sa = np.cos(np.radians(P.PITCH)), np.sin(np.radians(P.PITCH))
        dx, dz = x - P.MAIN_X, z - P.MAIN_R
        x, z = P.MAIN_X + dx * ca - dz * sa, P.MAIN_R + dx * sa + dz * ca
    return (x > x0) & (x < x1) & (y > y0) & (y < y1) & (z > F + z0) & (z < F + z1)


def main():
    os.makedirs(OUT, exist_ok=True)
    rep = json.load(open(os.path.join(ROOT, "out", "match", "photo_match.json")))
    want = [a for a in sys.argv[1:] if not a.startswith("--")] or list(FEAT)
    only = [a[7:] for a in sys.argv[1:] if a.startswith("--photo")]
    index, skipped = {}, {}
    # r4f (skill 4a.3 as updated): no pass/fail gate. Every photo with a usable camera is
    # compared, and each crop carries the camera error near the part; a difference counts
    # as a model error only when clearly larger than that error.
    passing = []
    for k in PHOTOS:
        if k not in rep or (only and k not in only):
            continue
        r = rep[k]
        if r.get("too_small_to_gate"):
            skipped[k] = "marking precision too coarse for this photo size: features and paint only"
        elif r.get("n_fit", 0) < 4:
            skipped[k] = f"{r.get('n_fit')} landmarks: no usable camera"
        elif r.get("fit_rms_pct_length", 99) > MAX_RMS_PCT:
            skipped[k] = f"camera error {r.get('fit_rms_pct_length')} % of length (> {MAX_RMS_PCT} %): every difference would be inside it"
        else:
            passing.append(k)
    cache = {}
    for feat in want:
        rows = []
        for key in passing:
            ph = PHOTOS[key]
            frame = ph.get("frame", "body")
            npz = os.path.join(ROOT, "out", "match", f"photo_{key}_ids.npz")
            if not os.path.exists(npz):
                skipped[key] = "no depth/ID pass (run photo_match.py without --solve-only)"
                continue
            img = Image.open(os.path.join(ROOT, "refs", ph["file"])).convert("RGB")
            W, H = img.size
            q = np.array(rep[key]["cam"])
            qu = pm.unroll(q)
            if key not in cache:
                dat = np.load(npz)
                ids, Z = dat["ids"], dat["Z"]
                cache[key] = (ids, pm.ray_points(qu, W, H, np.where(ids >= 0, Z, 0)), pm.derolled_photo(img, q))
            ids, Pw, photo_u = cache[key]
            m = inside(FEAT[feat], Pw, frame)
            if m is None:
                continue
            m &= ids >= 0
            if m.sum() < MIN_VIS:
                continue
            ys, xs = np.nonzero(m)
            u0, u1 = np.percentile(xs, [0.5, 99.5])
            v0, v1 = np.percentile(ys, [0.5, 99.5])
            pad = 0.12 * max(u1 - u0, v1 - v0) + 4
            u0, v0, u1, v1 = u0 - pad, v0 - pad, u1 + pad, v1 + pad
            if min(u1 - u0, v1 - v0) < MIN_PX:
                continue
            # keep the window inside the photo
            u0, v0, u1, v1 = max(u0, 0), max(v0, 0), min(u1, W), min(v1, H)
            box = tuple(int(round(v)) for v in (u0, v0, u1, v1))
            s = min(max(H_OUT / (box[3] - box[1]), 1.0), 4096 / max(box[2] - box[0], box[3] - box[1]))
            rimg, _ = pm.render_window(f"crop_{key}_{feat}", ph, qu, W, H, window=box, scale=s,
                                       engine="pt", spp=SPP, lit=True)
            bg = Image.new("RGBA", rimg.size, (235, 235, 235, 255))
            bg.alpha_composite(rimg)
            pc = photo_u.crop(box)
            so = H_OUT / pc.size[1]
            wo = int(round(pc.size[0] * so))
            pc = pc.resize((wo, H_OUT), Image.LANCZOS)
            rc = bg.convert("RGB").resize((wo, H_OUT), Image.LANCZOS)
            pair = Image.new("RGB", (3 * wo + 24, H_OUT + 22), (255, 255, 255))
            pair.paste(pc, (0, 22))
            pair.paste(rc, (wo + 12, 22))
            g1, g2 = pc.convert("L"), rc.convert("L")
            pair.paste(Image.merge("RGB", (g1, g2, g2)), (2 * wo + 24, 22))
            err, near = local_error(rep[key], ph, q, W, H, box)
            ppm = rep[key].get("px_per_m_at_centre")
            d = ImageDraw.Draw(pair)
            d.text((4, 4), f"{feat} - photo {ph['file']} (de-rolled, window {box}, x{so:.1f})", fill=(0, 0, 0))
            d.text((wo + 16, 4), f"model, same camera ({key}), path traced {SPP} spp", fill=(0, 0, 0))
            d.text((2 * wo + 28, 4), f"photo RED / render CYAN; camera error near: {err} px ({', '.join(near)})" + (f" = {100 * err / ppm:.0f} cm" if err and ppm else ""), fill=(160, 0, 0))
            pair.save(os.path.join(OUT, f"{feat}__{key}{TAG}.png"))
            rows.append(pair)
            index.setdefault(feat, []).append(dict(photo=key, window=box, visible_px=int(m.sum()), camera_error_near_px=err, near_landmarks=near))
            print(feat, key, box, int(m.sum()), flush=True)
        if rows:
            Wm = max(r.size[0] for r in rows)
            sheet = Image.new("RGB", (Wm, sum(r.size[1] + 8 for r in rows)), (255, 255, 255))
            y = 0
            for r in rows:
                sheet.paste(r, (0, y))
                y += r.size[1] + 8
            sheet.save(os.path.join(OUT, f"{feat}{TAG}.png"))
    json.dump(dict(compared=index, not_compared=skipped), open(os.path.join(OUT, f"index{TAG}.json"), "w"), indent=1)
    print("not compared:", skipped)


if __name__ == "__main__":
    main()
