#!/usr/bin/env python3
"""Zoomed check of every landmark pick: for each photo, a tile per landmark (photo crop
around the pick, x5) with the pick (green +) and the solved model projection (red x).
Used to re-pick landmarks for the alignment gate (matching-reference-photos 4a).

usage: landmark_zoom.py KEY [KEY ...]   -> out/match/landmarks_<key>.png
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import photo_match as pm  # noqa: E402

R, S = 28, 5
rep = json.load(open(os.path.join(pm.OUT, "photo_match.json")))
for key in sys.argv[1:]:
    ph = pm.PHOTOS[key]
    img = Image.open(os.path.join(pm.ROOT, "refs", ph["file"])).convert("RGB")
    W, H = img.size
    q = np.array(rep[key]["cam"])
    frame = ph.get("frame", "body")
    names = list(ph["pts"])
    tiles = []
    for n in names:
        u, v = ph["pts"][n]
        pu, pv = pm.project(q, np.array([pm.lm_pos(n, frame)]), W, H)[0]
        cx, cy = (u + pu) / 2, (v + pv) / 2
        r = max(R, abs(u - pu) / 2 + 10, abs(v - pv) / 2 + 10)
        box = (int(cx - r), int(cy - r), int(cx + r), int(cy + r))
        t = img.crop(box).resize((int(2 * r * S), int(2 * r * S)), Image.NEAREST).resize((280, 280), Image.LANCZOS)
        k = 280 / (2 * r)
        d = ImageDraw.Draw(t)
        a, b = (u - box[0]) * k, (v - box[1]) * k
        d.line([a - 10, b, a + 10, b], fill=(0, 255, 0), width=2); d.line([a, b - 10, a, b + 10], fill=(0, 255, 0), width=2)
        a, b = (pu - box[0]) * k, (pv - box[1]) * k
        d.line([a - 8, b - 8, a + 8, b + 8], fill=(255, 0, 0), width=2); d.line([a - 8, b + 8, a + 8, b - 8], fill=(255, 0, 0), width=2)
        d.rectangle([0, 0, 280, 14], fill=(0, 0, 0))
        d.text((3, 1), f"{n} [{pm.kind(ph, n)}] {rep[key]['residual_px'].get(n, 0)} px  pick ({u},{v})", fill=(255, 255, 255))
        d.text((3, 266), f"model ({pu:.1f},{pv:.1f})  scale x{k:.1f}", fill=(255, 255, 0))
        tiles.append(t)
    cols = 4
    sheet = Image.new("RGB", (cols * 284, ((len(tiles) + cols - 1) // cols) * 284), (255, 255, 255))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * 284, (i // cols) * 284))
    sheet.save(os.path.join(pm.OUT, f"landmarks_{key}.png"))
    print("wrote", f"landmarks_{key}.png")
