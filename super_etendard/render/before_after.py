#!/usr/bin/env python3
"""Before / after sheets for the rebuild.

1. 3-view overlays: previous model (out/before/super_etendard_old.glb, rendered by
   render/match_before_<view>.jolt into out/match_before/) against this build
   (out/match/), both over the same aerospaceweb 3-view, same metric frame.
   The old model is aligned like the new one: foremost point on the drawing's nose,
   fuselage reference line on the drawing's FRL.
2. Finals: out/before/final_<shot>.png next to out/final_<shot>.png.

usage: before_after.py            -> out/compare_before_after_3view.png,
                                     out/compare_before_after_finals.png
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "out")


def label(img, text):
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 8 + 6 * len(text), 16], fill=(255, 255, 255))
    d.text((4, 3), text, fill=(0, 0, 0))
    return img


def three_view():
    rows = []
    for view in ("side", "top", "front"):
        a = Image.open(os.path.join(OUT, "match_before", f"overlay_{view}.png")).convert("RGB")
        b = Image.open(os.path.join(OUT, "match", f"overlay_{view}.png")).convert("RGB")
        label(a, f"BEFORE (previous model) - {view}: red = 3-view drawing, blue = model")
        label(b, f"AFTER (this build) - {view}: red = 3-view drawing, blue = model")
        row = Image.new("RGB", (a.width + b.width + 10, max(a.height, b.height)), (255, 255, 255))
        row.paste(a, (0, 0))
        row.paste(b, (a.width + 10, 0))
        rows.append(row)
    w = max(r.width for r in rows)
    sheet = Image.new("RGB", (w, sum(r.height for r in rows) + 10 * len(rows)), (255, 255, 255))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height + 10
    p = os.path.join(OUT, "compare_before_after_3view.png")
    sheet.save(p)
    print("wrote", p)


def finals():
    shots = [s for s in ("hero", "profile", "rear", "cockpit")
             if os.path.exists(os.path.join(OUT, f"final_{s}.png"))]
    if not shots:
        return
    tw, th = 800, 533
    sheet = Image.new("RGB", (2 * tw + 10, len(shots) * (th + 10)), (255, 255, 255))
    for i, s in enumerate(shots):
        a = Image.open(os.path.join(OUT, "before", f"final_{s}.png")).convert("RGB").resize((tw, th), Image.LANCZOS)
        b = Image.open(os.path.join(OUT, f"final_{s}.png")).convert("RGB").resize((tw, th), Image.LANCZOS)
        sheet.paste(label(a, f"BEFORE - {s}"), (0, i * (th + 10)))
        sheet.paste(label(b, f"AFTER - {s}"), (tw + 10, i * (th + 10)))
    p = os.path.join(OUT, "compare_before_after_finals.png")
    sheet.save(p)
    print("wrote", p)


if __name__ == "__main__":
    three_view()
    finals()
