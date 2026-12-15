#!/usr/bin/env python3
"""Cut an aligned photo and render into a grid and write one comparison sheet per cell.

Each cell sheet has four panels, all enlarged the same:
    photo | render | blend (red where the photo is brighter, cyan where the render is; grey where
    they agree) | edges (photo edges red, render edges cyan, both white)
plus `grid.png` (the photo with the grid and cell ids) and `index.json`.

Go through the cells one by one, in order, and write for each what differs (SKILL.md 4b).
A cell that holds a difference you can't read at this size: split it with --cell.

Usage:
    python3 quadrants.py --photo p.png --render r.png --out q/              # 3x3 grid
    python3 quadrants.py --photo p.png --render r.png --grid 4x4 --exr r.exr --out q/
    python3 quadrants.py --photo p.png --render r.png --cell r1c2 --out q/  # split one cell of the
                                                                             # last grid into 2x2
--exr (Jolteon --exr of the render): skips cells with almost none of the object in them.
Needs numpy and pillow only.
"""
import argparse
import json
import os
import struct
import sys


def read_mask(path):
    """Object pixels from a Jolteon EXR (finite, positive Z). Uncompressed scanline only."""
    import numpy as np
    d = open(path, "rb").read()
    p, hdr = 8, {}
    while d[p] != 0:
        e = d.index(b"\0", p); name = d[p:e].decode(); p = e + 1
        e = d.index(b"\0", p); p = e + 1
        sz = struct.unpack_from("<i", d, p)[0]; p += 4
        hdr[name] = d[p:p + sz]; p += sz
    p += 1
    v, chans, q = hdr["channels"], [], 0
    while v[q] != 0:
        e = v.index(b"\0", q); n = v[q:e].decode(); q = e + 1
        chans.append((n, struct.unpack_from("<i", v, q)[0])); q += 16
    x0, y0, x1, y1 = struct.unpack("<4i", hdr["dataWindow"]); W, H = x1 - x0 + 1, y1 - y0 + 1
    z = np.zeros((H, W), np.float32)
    for o in struct.unpack_from(f"<{H}Q", d, p):
        y = struct.unpack_from("<i", d, o)[0]; q = o + 8
        for n, pt in chans:
            w = 2 if pt == 1 else 4
            if n == "Z":
                z[y - y0] = np.frombuffer(d, np.float16 if pt == 1 else np.float32, W, q)
            q += w * W
    return np.isfinite(z) & (z > 0) & (z < 1e9)


def edges(img):
    """Gradient magnitude, normalised and thresholded at its 85th percentile (thin form lines)."""
    import numpy as np
    a = np.asarray(img.convert("L"), float)
    gx = np.zeros_like(a); gy = np.zeros_like(a)
    gx[:, 1:-1] = a[:, 2:] - a[:, :-2]; gy[1:-1] = a[2:] - a[:-2]
    g = np.hypot(gx, gy)
    t = np.percentile(g, 85)
    return g > max(t, 8)


def sheet(P, R, cid, box, scale):
    import numpy as np
    from PIL import Image, ImageDraw
    w, h = P.size
    size = (round(w * scale), round(h * scale))
    Pu, Ru = P.resize(size, Image.LANCZOS), R.resize(size, Image.LANCZOS)
    a, b = Pu.convert("L"), Ru.convert("L")
    blend = Image.merge("RGB", (a, b, b))
    ep, er = edges(Pu), edges(Ru)
    e = np.full((size[1], size[0], 3), 20, np.uint8)
    e[ep] = [235, 50, 50]; e[er] = [40, 220, 230]; e[ep & er] = [240, 240, 240]
    panels = [Pu, Ru, blend, Image.fromarray(e)]
    names = ["photo", "render", "blend: red = photo brighter, cyan = render brighter", "edges: photo red / render cyan / both white"]
    out = Image.new("RGB", (4 * size[0] + 30, size[1] + 26), "white")
    dr = ImageDraw.Draw(out)
    for i, (pn, nm) in enumerate(zip(panels, names)):
        out.paste(pn, (i * (size[0] + 10), 26))
        dr.text((i * (size[0] + 10) + 4, 6), f"{cid} {nm}", fill="black")
    dr.text((4 * (size[0] + 10) - 300, 6), f"box {box}", fill="black")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo", required=True); ap.add_argument("--render", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--grid", default="3x3", help="ROWSxCOLS (default 3x3)")
    ap.add_argument("--cell", help="split this cell of the previous run (index.json in --out) into 2x2, e.g. r1c2")
    ap.add_argument("--exr", help="render EXR: skip cells where the object covers < --min-cover")
    ap.add_argument("--min-cover", type=float, default=0.01)
    ap.add_argument("--min-width", type=int, default=700, help="each panel is enlarged to at least this width")
    a = ap.parse_args()
    try:
        import numpy as np  # noqa: F401
        from PIL import Image, ImageDraw
    except ImportError:
        sys.exit("needs numpy and pillow: python3 -m venv .venv && .venv/bin/pip install numpy pillow")

    P, R = Image.open(a.photo).convert("RGB"), Image.open(a.render).convert("RGB")
    if P.size != R.size:
        sys.exit(f"photo {P.size} and render {R.size} must be the same size and aligned (SKILL.md 4a)")
    W, H = P.size
    mask = read_mask(a.exr) if a.exr else None
    os.makedirs(a.out, exist_ok=True)
    idx_path = os.path.join(a.out, "index.json")

    if a.cell:
        prev = json.load(open(idx_path))
        if a.cell not in prev["cells"]:
            sys.exit(f"{a.cell} not in {idx_path}")
        X0, Y0, X1, Y1 = prev["cells"][a.cell]["box"]; rows = cols = 2; prefix = a.cell + "."
        index = prev
    else:
        X0, Y0, X1, Y1 = 0, 0, W, H
        rows, cols = map(int, a.grid.lower().split("x")); prefix = ""
        index = {"photo": a.photo, "render": a.render, "grid": a.grid, "cells": {}}

    xs = [round(X0 + (X1 - X0) * i / cols) for i in range(cols + 1)]
    ys = [round(Y0 + (Y1 - Y0) * j / rows) for j in range(rows + 1)]
    g = P.copy(); dr = ImageDraw.Draw(g)
    for r in range(rows):
        for c in range(cols):
            cid = f"{prefix}r{r}c{c}"; box = (xs[c], ys[r], xs[c + 1], ys[r + 1])
            cover = float(mask[box[1]:box[3], box[0]:box[2]].mean()) if mask is not None else 1.0
            dr.rectangle(box, outline=(255, 230, 0), width=2); dr.text((box[0] + 4, box[1] + 4), cid, fill=(255, 230, 0))
            if cover < a.min_cover:
                index["cells"][cid] = {"box": list(box), "cover": cover, "sheet": None, "notes": "skipped: no object"}
                continue
            scale = max(1.0, a.min_width / (box[2] - box[0]))
            fn = f"cell_{cid}.png"
            sheet(P.crop(box), R.crop(box), cid, box, scale).save(os.path.join(a.out, fn))
            index["cells"][cid] = {"box": list(box), "cover": cover, "sheet": fn, "notes": ""}
    g.save(os.path.join(a.out, f"grid{('_' + a.cell) if a.cell else ''}.png"))
    json.dump(index, open(idx_path, "w"), indent=1)
    todo = [k for k, v in index["cells"].items() if v.get("sheet")]
    print(f"{len(todo)} cells to read, in this order: {' '.join(todo)}")


if __name__ == "__main__":
    main()
