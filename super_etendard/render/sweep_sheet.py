#!/usr/bin/env python3
"""Sweep sheet that pairs every sweep view with the nearest reference photo
(matching-reference-photos skill, step 4: "the sweep sheet must pair every view
with the nearest photo").

Photo view directions: solved cameras from out/match/photo_match.json, otherwise a
hand-estimated (az, el) from APPROX below. az is measured like make_match.py:
0 = camera behind the aircraft, 90 = starboard, 180 = in front, 270 = port.

usage: sweep_sheet.py   (after the sweep_*.jolt renders exist in out/match/)
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
import params as P  # noqa: E402

OUT = os.path.join(ROOT, "out", "match")
REFS = os.path.join(ROOT, "refs")
F = P.FRL

# hand-estimated view directions for photos with no solved camera (az, el, note)
APPROX = {
    "da_75288_T-1.jpg": (135, -5, "cat launch, French Navy SEM"),
    "da_DA00019997_Si.jpg": (225, 5, "deck, French Navy SEM"),
    "aatlse_sem_01.jpg": (140, 5, "museum restoration, SEM"),
    "aatlse_sem_02.jpg": (320, 5, "wings folded, on trailer, SEM"),
    "aatlse_sem_03.jpg": (180, 5, "hangar, small, SEM"),
    "aa_sem64_rear34.png": (300, 5, "wings folded, SEM 64"),
    "commons/c04.jpg": (270, -3, "3-A-207 touch-down"),
    "commons/c05.jpg": (290, 5, "3-A-213 deck"),
    "commons/c06.jpg": (200, -40, "from below-front"),
    "commons/c10.jpg": (180, 45, "nose from front-above"),
    "commons/c12.jpg": (255, 5, "3-A-211 refuelling"),
    "commons/c13.jpg": (240, 5, "3-A-204 hangar"),
    "commons/c14.jpg": (270, 0, "02, profile"),
    "commons/c02.jpg": (300, 35, "deck, high"),
    "commons/c15.jpg": (220, 5, "deck touch-and-go"),
}


def vec(az, el):
    a, e = math.radians(az), math.radians(el)
    return (math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))


def ang(u, v):
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(u, v))))))


def photos():
    out = []
    js = os.path.join(OUT, "photo_match.json")
    for key, d in (json.load(open(js)).items() if os.path.exists(js) else []):
        x, y, z = d["cam"][:3]
        dx, dy, dz = x - 7.0, y, z - F
        az = math.degrees(math.atan2(dy, dx)) % 360
        el = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
        out.append(dict(file=d["file"], az=az, el=el,
                        note=f"solved '{key}', fit rms {d['fit_rms_px']} px"))
    for f, (az, el, note) in APPROX.items():
        out.append(dict(file=f, az=az, el=el, note="approx. view, " + note))
    return out


def main():
    ph = photos()
    meta = json.load(open(os.path.join(HERE, "match_meta.json")))["sweep"]
    gate = {}
    js = os.path.join(OUT, "photo_match.json")
    if os.path.exists(js):
        for k, d in json.load(open(js)).items():
            gate[d["file"]] = ("PASSED gate" if d.get("gate_passed") else ("too small to gate: features only" if d.get("too_small_to_gate") else "failed gate"))
    cells = []
    for m in meta:
        fn = os.path.join(OUT, f"{m['name']}.png")
        v = vec(m["az"], m["el"])
        best = min(ph, key=lambda p: ang(v, vec(p["az"], p["el"])))
        cells.append((m, fn, best, ang(v, vec(best["az"], best["el"]))))
    cw, chh, lab = 480, 320, 30
    cols = 2
    rows = (len(cells) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 2 * cw + (cols - 1) * 20, rows * (chh + lab)), "white")
    d = ImageDraw.Draw(sheet)
    names = {0: "rear", 45: "rear-stbd", 90: "stbd", 135: "front-stbd", 180: "front",
             225: "front-port", 270: "port", 315: "rear-port"}
    for i, (m, fn, best, da) in enumerate(cells):
        x0 = (i % cols) * (2 * cw + 20)
        y0 = (i // cols) * (chh + lab)
        if os.path.exists(fn):
            sheet.paste(Image.open(fn).convert("RGB").resize((cw, chh)), (x0, y0 + lab))
        pim = Image.open(os.path.join(REFS, best["file"])).convert("RGB")
        pim.thumbnail((cw, chh))
        sheet.paste(pim, (x0 + cw + (cw - pim.size[0]) // 2, y0 + lab + (chh - pim.size[1]) // 2))
        if m["el"] == 90:
            side = "STRAIGHT top"
        elif m["el"] == -90:
            side = "STRAIGHT bottom"
        else:
            side = ("STRAIGHT " if m["straight"] else "") + names[m["az"]]
        d.text((x0 + 2, y0 + 2), f"{m['name']}  az {m['az']} ({side}) el {m['el']}  lens {m['lens']:.0f} mm, tight frame", fill="black")
        warn = "  NO PHOTO within 30 deg (gap)" if da > 30 else ""
        d.text((x0 + cw + 2, y0 + 2),
               f"{best['file']}  az {best['az']:.0f} el {best['el']:.0f}  ({da:.0f} deg off){warn}",
               fill=(200, 0, 0) if warn else "black")
        d.text((x0 + cw + 2, y0 + 15), best["note"] + ("  [" + gate[best["file"]] + "]" if best["file"] in gate else ""),
               fill=(90, 90, 90))
    p = os.path.join(OUT, "sweep_sheet.png")
    sheet.save(p)
    print("wrote", p)
    for m, fn, best, da in cells:
        print(f"{m['name']} az{m['az']:4d} el{m['el']:4d} -> {best['file']} ({da:.0f} deg){' GAP' if da > 30 else ''}")


if __name__ == "__main__":
    main()
