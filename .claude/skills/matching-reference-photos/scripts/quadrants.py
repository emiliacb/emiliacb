#!/usr/bin/env python3
"""Cut an aligned photo and render into a grid and write one comparison sheet per cell.

Each cell sheet has two rows of panels, all enlarged the same:
    photo | render | blend (red where the photo is brighter, cyan where the render is; grey where
    they agree) | edges (photo edges red, render edges cyan, both white)
    photo line direction | render line direction: every edge, highlight and shadow line, faint
    ones included (local contrast is normalised first), coloured by which way it runs on screen
    (legend in the panel). A line that rises in one and falls in
    the other changes colour even where the two lines sit in the same place.
    unmatched lines: every line of the photo with no render line running the same way within
    the camera error (--cam-err), red, and the reverse, cyan. The matching is done by the
    script, so a line can't be paired by eye with a neighbour that happens to agree. With --exr
    the panel keeps only lines on or next to the object (sky grain and JPEG blocks drop out).
plus `grid.png` (the photo with the grid and cell ids) and `index.json`.

Coarse to fine. Without --cell it first writes the level 0-1 sheets, with the same panels:
L0_whole.png (the object's box) and L1_strip_a/b.png (two overlapping strips the full length of the
object's longer side), each shrunk to --coarse-width if needed; the line panels are computed at full
size and shrunk keeping 1-px lines. Yellow ticks along each panel give full-size px, to place
--trace and follow_line.py seeds. Read these first: a long line or boundary that runs across
several cells is seen whole there, how far it runs, where it ends or bends. Then the cells
(level 2), then splits (level 3+). Each sheet's key prints its level.
Go through the sheets one by one, in order, and write for each what differs (methods.md, method 3).
A cell that holds a difference you can't read at this size: split it with --cell.

Usage:
    python3 quadrants.py --photo p.png --render r.png --cam-err 5.1 --out q/   # 3x3 grid
    python3 quadrants.py --photo p.png --render r.png --grid 4x4 --exr r.exr --out q/
    python3 quadrants.py --photo p.png --render r.png --cell r1c2 --out q/  # split one cell of the
                                                                             # last grid into 2x2
    python3 quadrants.py --photo p.png --render r.png --cam-err 5.1 --trace "326,239,0;334,249,-20" --out q/
        follows each line that starts at x,y (full-size photo px; heading in deg on screen, 0 = right,
        90 = up) in both images, prints each line's angle, bow and length, and writes trace_*.png with
        both traces drawn on both images. A render line much shorter than the photo's ends or turns
        where the photo's goes on. Each line is traced at 1, 2, 4 and 8 px of smoothing, and the
        least smoothing that follows it at twice its noise floor is kept (printed as "smoothed"):
        on test images with 1.5 levels of noise, faint and soft lines (2-12 levels, sharp to 35 px
        wide) were traced within 3 deg in 164 of 192 cases, against 29 with the edge pixels of the
        direction panel; a rendered terminator 17 levels across traced 89.9 deg for 90 (before:
        66). Self-test: quadrants.py --self-test
--exr (Jolteon --exr of the render): skips cells with almost none of the object in them.
--photo-mask (photo_mask.py): the object as the photo shows it. Lines are then kept on or next
to the photo's object as well as the render's, so a part that sticks out of the render's outline
(a part hanging lower, a longer protrusion) keeps its unmatched lines instead of being cut off.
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


def soft_edges(img, pct=80):
    """Edge pixels after local contrast normalisation: keeps the faint lines (a crease, a
    highlight band, a shadow edge on a dark or evenly lit surface) that a global threshold drops
    next to strong outlines."""
    import numpy as np
    a = box_blur(np.asarray(img.convert("L"), float), 1)
    gx = np.zeros_like(a); gy = np.zeros_like(a)
    gx[:, 1:-1] = a[:, 2:] - a[:, :-2]; gy[1:-1] = a[2:] - a[:-2]
    g = np.hypot(gx, gy)
    n = g / (box_blur(g, max(3, img.size[0] // 40)) + 2.0)
    return (n > np.percentile(n, pct)) & (g > 1.0)


def box_blur(a, r):
    import numpy as np
    k = 2 * r + 1
    p = np.pad(a, r, mode="edge")
    c = p.cumsum(0); c = np.vstack([np.zeros((1, c.shape[1])), c]); a = (c[k:] - c[:-k]) / k
    c = a.cumsum(1); c = np.hstack([np.zeros((c.shape[0], 1)), c]); return (c[:, k:] - c[:, :-k]) / k


LEGEND = [(0, "horizontal"), (20, "rising a little"), (45, "rising to the right"), (90, "vertical"),
          (135, "falling to the right"), (160, "falling a little")]


def hue_rgb(deg):
    """Line angle on screen (0..180, counter-clockwise from horizontal) -> RGB, one turn of hue."""
    import colorsys
    return tuple(int(255 * v) for v in colorsys.hsv_to_rgb((deg % 180) / 180.0, 0.9, 1.0))


def line_field(img):
    """(line angle 0..180 deg on screen, line mask) from the structure tensor of the image."""
    import numpy as np
    a = box_blur(np.asarray(img.convert("L"), float), 1)
    gx = np.zeros_like(a); gy = np.zeros_like(a)
    gx[:, 1:-1] = a[:, 2:] - a[:, :-2]; gy[1:-1] = -(a[2:] - a[:-2])   # y up on screen
    r = max(2, round(img.size[0] / 250))
    jxx, jyy, jxy = box_blur(gx * gx, r), box_blur(gy * gy, r), box_blur(gx * gy, r)
    grad = 0.5 * np.degrees(np.arctan2(2 * jxy, jxx - jyy))
    line = (grad + 90.0) % 180.0
    return line, soft_edges(img)


def direction(img):
    """Edge pixels coloured by the direction of the line they belong to (structure tensor)."""
    import numpy as np
    from PIL import Image, ImageDraw
    line, m = line_field(img)
    hsv = np.zeros(line.shape + (3,), np.uint8)
    hsv[..., 0] = (line / 180.0 * 255).astype(np.uint8); hsv[..., 1] = 230; hsv[..., 2] = 255 * m
    rgb = np.asarray(Image.fromarray(hsv, "HSV").convert("RGB")).copy()
    rgb[~m] = 18
    out = Image.fromarray(rgb); dr = ImageDraw.Draw(out)
    for n, (deg, nm) in enumerate(LEGEND):
        cx, cy = 22, 16 + n * 18; dx, dy = 9 * np.cos(np.radians(deg)), -9 * np.sin(np.radians(deg))
        dr.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=hue_rgb(deg), width=3)
        dr.text((cx + 18, cy - 6), nm, fill=hue_rgb(deg))
    return out


def unmatched(Pu, Ru, radius, angle_tol, obj=None):
    """Lines of one image with no line of the same direction within `radius` px in the other.

    Each line is matched automatically, so a photo line can't be paired by eye with a nearby
    line that happens to agree. Red: photo lines with no same-direction render line near
    them. Cyan: the reverse. Dim grey: lines that have a partner."""
    import numpy as np
    from PIL import Image, ImageDraw
    lp, mp = line_field(Pu); lr, mr = line_field(Ru)
    r = max(1, int(round(radius)))

    def near(mask):   # dilate a mask by r px (box)
        return box_blur(mask.astype(float), r) > 1e-6

    def has_partner(la, ma, lb, mb):
        ok = np.zeros_like(ma)
        for c in range(0, 180, 4):
            d = np.abs(((lb - c + 90) % 180) - 90)
            cand = near(mb & (d <= angle_tol + 2))
            da = np.abs(((la - c + 90) % 180) - 90)
            sel = ma & (da <= 2)
            ok |= sel & cand
        return ok

    if obj is not None:   # only lines on or next to the object: sky grain and JPEG blocks are not form
        from PIL import Image as _I
        o = np.asarray(_I.fromarray(obj.astype(np.uint8) * 255).resize(Pu.size, _I.NEAREST)) > 0
        o = near(o)
        mp = mp & o; mr = mr & o
    okp = has_partner(lp, mp, lr, mr); okr = has_partner(lr, mr, lp, mp)
    out = np.full(mp.shape + (3,), 18, np.uint8)
    out[(mp & okp) | (mr & okr)] = [90, 90, 90]
    out[mr & ~okr] = [40, 220, 230]; out[mp & ~okp] = [235, 50, 50]
    im = Image.fromarray(out)
    ImageDraw.Draw(im).text((6, 6), f"red: photo line, no render line within {radius:.0f} px running the same way (±{angle_tol:.0f}°); "
                                     "cyan: the reverse; grey: matched", fill=(240, 240, 240))
    return im


def _smooth_grad(a, r):
    import numpy as np
    rb = max(1, int(round(r / 1.7)))
    for _ in range(3):
        a = box_blur(a, rb)
    gx = np.zeros_like(a); gy = np.zeros_like(a)
    gx[:, 1:-1] = (a[:, 2:] - a[:, :-2]) / 2; gy[1:-1] = -(a[2:] - a[:-2]) / 2   # y up on screen
    return gx, gy


def ridge_field(big, r, unit_noise, sigma):
    """(line angle 0..180 deg, line mask, strength) on an enlarged crop, for tracing: the crop is
    smoothed over about r px (three box passes); the line pixels are the ridge of the gradient
    (largest across the line) where it is over 3x what the image's own noise (sigma levels per
    pixel) gives after the same enlargement and smoothing (unit_noise: unit white noise enlarged
    like the crop); strength is the gradient over that floor. The floor is the noise, not the
    crop's contrast, so a faint line on an evenly shaded surface still counts."""
    import numpy as np
    gx, gy = _smooth_grad(np.asarray(big.convert("L"), float), r)
    g = np.hypot(gx, gy)
    nx, ny = _smooth_grad(unit_noise, r)
    floor = 3 * max(sigma, 0.5) * float(np.median(np.hypot(nx, ny))) + 1e-6
    rt = max(2, int(round(r)))
    jxx, jyy, jxy = box_blur(gx * gx, rt), box_blur(gy * gy, rt), box_blur(gx * gy, rt)
    grad = 0.5 * np.degrees(np.arctan2(2 * jxy, jxx - jyy))
    H, W = g.shape
    yy, xx = np.mgrid[:H, :W]
    dx, dy, st = np.cos(np.radians(grad)), -np.sin(np.radians(grad)), max(1.0, r / 2)

    def at(ox, oy):
        return g[np.clip(np.round(yy + oy).astype(int), 0, H - 1), np.clip(np.round(xx + ox).astype(int), 0, W - 1)]
    ridge = (g >= at(dx * st, dy * st)) & (g >= at(-dx * st, -dy * st))
    return (grad + 90.0) % 180.0, ridge & (g > floor), g / floor


def noise_sigma(a):
    """Per-pixel noise (8-bit levels) of a grey image: robust spread of each pixel minus the mean
    of its 4 neighbours (smooth shading cancels out)."""
    import numpy as np
    d = a[1:-1, 1:-1] - 0.25 * (a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:])
    return float(1.4826 * np.median(np.abs(d - np.median(d))) / 1.118)


TRACE_SMOOTH = (1.0, 2.0, 4.0, 8.0)   # full-size px


def trace_best(im, seed, heading, length, scale=4, min_strength=2.0):
    """trace() at each smoothing in TRACE_SMOOTH, smallest first. Keeps the smallest smoothing
    whose line runs the full way (90 % of `length`) at a mean strength of min_strength or more
    (the gradient along it at least 2x its 3-sigma noise floor): a faint line in noise wanders at
    small smoothings, while more smoothing than needed merges a line with a neighbour. Else the
    strongest full-length line, else the longest. A soft shading line (a terminator, a rounded
    crease) is found only with the wider smoothings, a sharp crease with any.
    Returns (polyline, smoothing used in full-size px) or ([], None)."""
    res = []
    for sm in TRACE_SMOOTH:
        pl, st = trace(im, seed, heading, length, scale, smooth=sm)
        sl = slope(pl)
        if sl:
            res.append((sm, pl, sl, st, sl[2] >= 0.9 * length - 2))
    for sm, pl, sl, st, full in res:
        if full and st >= min_strength:
            return pl, sm
    full = [r for r in res if r[4]]
    if full:
        r = max(full, key=lambda r: r[3])
        return r[1], r[0]
    if res:
        r = max(res, key=lambda r: r[2][2])
        return r[1], r[0]
    return [], None


def trace(im, seed, heading, length, scale=4, smooth=None):
    """Follow one line from `seed` (full-size px) in the direction closest to `heading` (deg on
    screen, y up) for up to `length` px, on a crop enlarged `scale` times. Returns the polyline
    in full-size px (y down, as in the image); with `smooth` (full-size px, see ridge_field) it
    returns (polyline, mean strength along it)."""
    import numpy as np
    from PIL import Image
    half = int(length + 8)
    x0, y0 = int(seed[0]) - half, int(seed[1]) - half
    big = im.crop((x0, y0, x0 + 2 * half, y0 + 2 * half)).resize((2 * half * scale,) * 2, Image.LANCZOS)
    if smooth is None:
        line, m = line_field(big)
    else:
        small = im.crop((x0, y0, x0 + 2 * half, y0 + 2 * half)).convert("L")
        sig = noise_sigma(np.asarray(small, float))
        un = np.random.default_rng(0).normal(0, 1, (2 * half, 2 * half))
        un = np.asarray(Image.fromarray(un.astype(np.float32), "F").resize(big.size, Image.LANCZOS), float)
        line, m, strength = ridge_field(big, smooth * scale, un, sig)
        pl = trace_on(line, m, half, scale, heading, length)
        if not pl:
            return [], 0.0
        sv = float(np.mean([strength[min(m.shape[0] - 1, int(round(y))), min(m.shape[1] - 1, int(round(x)))] for x, y in pl]))
        return [(x0 + x / scale, y0 + y / scale) for x, y in pl], sv
    pl = trace_on(line, m, half, scale, heading, length)
    return [(x0 + x / scale, y0 + y / scale) for x, y in pl]


def trace_on(line, m, half, scale, heading, length):
    """The tracing walk on an enlarged crop: polyline in crop px."""
    import numpy as np
    H, W = m.shape
    ys, xs = np.nonzero(m)
    if not len(xs):
        return []
    c = np.array([half * scale, half * scale], float)
    k = np.argmin(np.hypot(xs - c[0], ys - c[1]))
    if np.hypot(xs[k] - c[0], ys[k] - c[1]) > 3 * scale:
        return []
    p = np.array([xs[k], ys[k]], float)
    h = np.array([np.cos(np.radians(heading)), -np.sin(np.radians(heading))])
    h0 = h.copy()
    pts, step, gap = [p.copy()], scale, 0
    while len(pts) * step < length * scale and gap <= 3 * scale:
        a = np.radians(line[int(p[1]), int(p[0])])
        d = np.array([np.cos(a), -np.sin(a)])
        if d @ h < 0:
            d = -d
        h = 0.7 * h + 0.3 * d; h /= np.linalg.norm(h)
        if h @ h0 < 0:   # the line turned back: it is another line, stop here
            break
        q = p + step * h
        n = np.array([-h[1], h[0]])
        best = None
        for t in np.arange(-2 * scale, 2 * scale + 1):   # snap across the line to the nearest edge pixel
            r = q + t * n
            xi, yi = int(round(r[0])), int(round(r[1]))
            if 0 <= xi < W and 0 <= yi < H and m[yi, xi] and (best is None or abs(t) < abs(best[0])):
                best = (t, r)
        if best is None:
            p = q; gap += step
        else:
            p = best[1]; gap = 0; pts.append(p.copy())
        if not (0 <= p[0] < W and 0 <= p[1] < H):
            break
    return pts


def slope(pl):
    """Angle on screen (deg, y up) of the chord of a polyline, and its sag: how far the middle
    sits above (+) or below (-) the chord, in px."""
    import numpy as np
    if len(pl) < 3:
        return None
    a, b = np.array(pl[0]), np.array(pl[-1])
    ang = np.degrees(np.arctan2(-(b[1] - a[1]), b[0] - a[0]))
    mid = np.array(pl[len(pl) // 2]); d = b - a
    sag = -((mid - a)[0] * d[1] - (mid - a)[1] * d[0]) / (np.linalg.norm(d) + 1e-9)
    return ang, sag, float(np.linalg.norm(d))


def sheet(P, R, cid, box, scale, cam_err=None, angle_tol=10.0, obj=None):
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
    out = Image.new("RGB", (4 * size[0] + 30, 2 * (size[1] + 26)), "white")
    dr = ImageDraw.Draw(out)
    for i, (pn, nm) in enumerate(zip(panels, names)):
        out.paste(pn, (i * (size[0] + 10), 26))
        dr.text((i * (size[0] + 10) + 4, 6), f"{cid} {nm}", fill="black")
        ruler(dr, i * (size[0] + 10), 26 + size[1], box, scale)
    y2 = size[1] + 26
    tol = (cam_err if cam_err is not None else 2.0) * scale
    row2 = [(direction(Pu), "photo: line direction (colour = which way each line runs)"),
            (direction(Ru), "render: line direction, same colours"),
            (unmatched(Pu, Ru, tol, angle_tol, obj), "unmatched lines (radius = camera error" + ("" if cam_err else ", NOT GIVEN: 2 px") + ")")]
    for i, (pn, nm) in enumerate(row2):
        out.paste(pn, (i * (size[0] + 10), y2 + 26))
        dr.text((i * (size[0] + 10) + 4, y2 + 6), f"{cid} {nm}", fill="black")
    dr.text((4 * (size[0] + 10) - 300, 6), f"LEVEL {2 + cid.count('.')} cell, box {box}", fill="black")
    return out


def shrink_lines(im, size):
    """Downscale a line panel (bright lines on a dark ground) keeping 1-px lines: each output
    pixel takes, per channel, the brightest input pixel of its block instead of their mean."""
    import numpy as np
    from PIL import Image
    a = np.asarray(im); h, w = a.shape[:2]; W, H = size
    ys = np.unique((np.arange(H) * h / H).astype(int)); xs = np.unique((np.arange(W) * w / W).astype(int))
    b = np.maximum.reduceat(np.maximum.reduceat(a, ys, axis=0), xs, axis=1)
    return Image.fromarray(b).resize(size, Image.NEAREST)


def ruler(dr, x0, y0, box, scale):
    """Full-size photo px ticks along the bottom edge y0 of a panel, so seeds for --trace and follow_line.py
    can be read off any sheet."""
    span = box[2] - box[0]
    step = next(s for s in (10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000) if span / s <= 12)
    v = (box[0] // step + 1) * step
    while v < box[2]:
        x = x0 + (v - box[0]) * scale
        dr.line([(x, y0 - 6), (x, y0)], fill=(255, 230, 0), width=1); dr.text((x + 2, y0 - 16), str(v), fill=(255, 230, 0))
        v += step


def coarse_sheet(P, R, cid, box, level, cam_err=None, angle_tol=10.0, obj=None, max_w=1400):
    """The same panels as a cell sheet, for a large region at (at most) full size. Line panels are
    computed at full size and shrunk keeping 1-px lines, so faint long lines stay whole. Wide
    regions stack the panels one under another, so the panels share one horizontal scale."""
    from PIL import Image, ImageDraw
    w, h = P.size
    scale = min(1.0, max_w / w)
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    a, b = P.convert("L"), R.convert("L")
    tol = cam_err if cam_err is not None else 2.0
    full = [(P, "photo"), (R, "render"), (Image.merge("RGB", (a, b, b)), "blend: red = photo brighter, cyan = render brighter")]
    import numpy as np
    ep, er = edges(P), edges(R)
    e = np.full((h, w, 3), 20, np.uint8); e[ep] = [235, 50, 50]; e[er] = [40, 220, 230]; e[ep & er] = [240, 240, 240]
    lines = [(Image.fromarray(e), "edges: photo red / render cyan / both white"),
             (direction(P), "photo: line direction (colour = which way each line runs)"),
             (direction(R), "render: line direction, same colours"),
             (unmatched(P, R, tol, angle_tol, obj), "unmatched lines (radius = camera error" + ("" if cam_err else ", NOT GIVEN: 2 px") + ")")]
    panels = [(im.resize(size, Image.LANCZOS) if scale < 1 else im, nm) for im, nm in full]
    panels += [(shrink_lines(im, size) if scale < 1 else im, nm) for im, nm in lines]
    head = 26
    stack = w / h >= 2.0
    if stack:
        out = Image.new("RGB", (size[0] + 10, len(panels) * (size[1] + head) + head), "white")
        pos = [(0, head + k * (size[1] + head) + head) for k in range(len(panels))]
    else:
        out = Image.new("RGB", (4 * size[0] + 30, 2 * (size[1] + head) + head), "white")
        pos = [(k * (size[0] + 10), 2 * head) for k in range(4)] + [(k * (size[0] + 10), size[1] + 3 * head) for k in range(3)]
    dr = ImageDraw.Draw(out)
    dr.text((4, 6), f"LEVEL {level} ({cid}), box {box} in full-size photo px, shown at {scale:.2f}x; yellow ticks = full-size px "
                    "(read --trace / follow_line.py seeds from them)", fill="black")
    for (pn, nm), (x, y) in zip(panels, pos):
        out.paste(pn, (x, y)); dr.text((x + 4, y - head + 6), f"L{level} {cid}: {nm}", fill="black")
        ruler(dr, x, y + size[1], box, scale)
    return out


def coarse_boxes(mask, W, H):
    """Level 0: the whole object (its bounding box with a margin). Level 1: two strips along the
    object's longer side, each the object's full length, overlapping by a third of their width, so
    a line that runs along the object is whole in at least one of them."""
    import numpy as np
    if mask is not None and mask.any():
        ys, xs = np.nonzero(mask); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    else:
        x0, y0, x1, y1 = 0, 0, W, H
    m = max(8, round(0.03 * max(x1 - x0, y1 - y0)))
    x0, y0, x1, y1 = max(0, x0 - m), max(0, y0 - m), min(W, x1 + m), min(H, y1 + m)
    out = [("whole", 0, (int(x0), int(y0), int(x1), int(y1)))]
    if x1 - x0 >= y1 - y0:                        # long axis horizontal: strips are full-length rows
        hh = round((y1 - y0) * 0.6)
        out += [("strip_a", 1, (int(x0), int(y0), int(x1), int(y0 + hh))), ("strip_b", 1, (int(x0), int(y1 - hh), int(x1), int(y1)))]
    else:
        ww = round((x1 - x0) * 0.6)
        out += [("strip_a", 1, (int(x0), int(y0), int(x0 + ww), int(y1))), ("strip_b", 1, (int(x1 - ww), int(y0), int(x1), int(y1)))]
    return out


def self_test():
    """Soft, faint lines in noise (as on a well-filled shadow side), and sharp lines next to a
    neighbour: each trace must find its own line's angle within 2 deg."""
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(3)
    H, W = 240, 320
    yy, xx = np.mgrid[:H, :W]

    def side(ang, x0, soft):
        d = (xx - x0) * np.sin(np.radians(ang)) + (yy - 120) * np.cos(np.radians(ang))
        return 0.5 * (1 + np.tanh(d / (2 * soft))) if soft else (d > 0).astype(float)

    def img(a):
        return Image.fromarray(np.clip(a + rng.normal(0, 1.5, (H, W)), 0, 255).astype(np.uint8)).convert("RGB")
    cases = [("soft faint line, 18 px wide, 4 levels", img(150 + 0.02 * xx + 4 * side(70, 160, 4)), 70.0, 70.0),
             ("same, render's line 10 deg off", img(150 + 0.02 * xx + 4 * side(80, 160, 4)), 70.0, 80.0),
             ("sharp 10-level line, neighbour 3 px away", img(150 + 10 * side(70, 160, 0) + 10 * side(80, 163, 0)), -110.0, -110.0),
             ("sharp 4-level line, neighbour 12 px away", img(150 + 4 * side(70, 160, 0) + 4 * side(80, 172, 0)), -110.0, -110.0)]
    ok = True
    for name, im, hd, want in cases:
        pl, sm = trace_best(im, (160, 120), hd, 60)
        sl = slope(pl)
        good = bool(sl) and sl[2] > 50 and abs(sl[0] - want) <= 2.0
        ok &= good
        print(f"{name}: traced {sl[0] if sl else float('nan'):.1f} deg (true {want:.0f}), length {sl[2] if sl else 0:.0f} px, smoothed {sm} px: {'ok' if good else 'FAILED'}")
    ok &= coarse_test()
    print("self-test", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


def coarse_test():
    """Level 0: a faint 4.5-level boundary runs along a long body from x=60 to x=540; in the
    render it stops at x=260, or bends 8 deg at x=300. On the whole-object level the unmatched
    panel must mark the photo's line red past the render's end or bend, and not before it; a
    1-px line must survive shrinking the panel 3x."""
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(5)
    H, W = 200, 600
    yy, xx = np.mgrid[:H, :W].astype(float)
    body = (np.abs(yy - 100) < 60) & (xx > 40) & (xx < 560)

    def img(stop=540, bend=None):
        yl = 90 + 0.01 * (xx - 60)
        if bend:
            yl = np.where(xx > bend, yl + np.tan(np.radians(8)) * (xx - bend), yl)
        a = np.where(body, 110 + 0.1 * (yy - 100), 190.0)
        a = np.where(body & (yy > yl) & (yy < yl + 25) & (xx > 60) & (xx < stop), a - 4.5, a)
        return Image.fromarray(np.clip(a + rng.normal(0, 1.7, (H, W)), 0, 255).astype(np.uint8)).convert("RGB")
    ok = True
    boxes = coarse_boxes(body, W, H)
    bx = boxes[0][2]
    good = boxes[0][1] == 0 and bx[0] <= 40 and bx[2] >= 560 and len(boxes) == 3 and all(b[2][2] - b[2][0] == bx[2] - bx[0] for b in boxes[1:])
    ok &= good
    print(f"coarse boxes: whole {bx}, strips {[b[2] for b in boxes[1:]]}: {'ok' if good else 'FAILED'}")
    P = img()
    for name, R, cut in (("render's line stops at x=260", img(stop=260), 260), ("render's line bends 8 deg at x=300", img(bend=300), 300)):
        u = np.asarray(unmatched(P, R, 3.0, 10.0, body)).astype(int)
        red = (u[..., 0] > 200) & (u[..., 1] < 80)
        yl = (90 + 0.01 * (np.arange(W) - 60)).astype(int)
        band = lambda x0, x1: float(np.mean([red[yl[x] - 3:yl[x] + 4, x].any() for x in range(x0, x1)]))
        before, after = band(80, cut - 20), band(cut + 30, 520)
        good = after > 0.5 and before < 0.25
        ok &= good
        print(f"level 0, {name}: photo line red (unmatched) on {after:.0%} of its length past it, {before:.0%} before: {'ok' if good else 'FAILED'}")
    line = np.full((90, 300, 3), 18, np.uint8); line[45, 10:290] = [235, 50, 50]
    sm = np.asarray(shrink_lines(Image.fromarray(line), (100, 30)))
    good = (sm[..., 0] > 200).any(0)[5:95].all()
    ok &= good
    print(f"shrink_lines 3x keeps a 1-px line: {'ok' if good else 'FAILED'}")
    sh = coarse_sheet(P.crop(bx), img(stop=260).crop(bx), "whole", bx, 0, 3.0, 10.0, body[bx[1]:bx[3], bx[0]:bx[2]], 300)
    good = sh.size[0] < 330 and sh.size[1] > 7 * 30
    ok &= good
    print(f"level 0 sheet of a wide region stacks its 7 panels at <= 300 px: {sh.size}: {'ok' if good else 'FAILED'}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo"); ap.add_argument("--render")
    ap.add_argument("--out"); ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--grid", default="3x3", help="ROWSxCOLS (default 3x3)")
    ap.add_argument("--cell", help="split this cell of the previous run (index.json in --out) into 2x2, e.g. r1c2")
    ap.add_argument("--exr", help="render EXR: skip cells where the object covers < --min-cover")
    ap.add_argument("--photo-mask", help="photo silhouette PNG from photo_mask.py (white = object), added to the render's")
    ap.add_argument("--min-cover", type=float, default=0.01)
    ap.add_argument("--no-coarse", action="store_true", help="skip the level 0-1 sheets (whole object, strips along it)")
    ap.add_argument("--coarse-width", type=int, default=1400, help="widest panel of a level 0-1 sheet (px); larger regions are shrunk")
    ap.add_argument("--min-width", type=int, default=700, help="each panel is enlarged to at least this width")
    ap.add_argument("--cam-err", type=float, help="this photo's camera error in px (camera.md, 4a step 3): the radius within which a "
                    "render line counts as the same line as a photo line in the unmatched-lines panel")
    ap.add_argument("--angle-tol", type=float, default=10.0, help="two lines run the same way within this angle (deg)")
    ap.add_argument("--trace", help="'x,y,heading;...' in full-size photo pixels: follow the line that starts at x,y (heading in deg on "
                    "screen, 0 = right, 90 = up) in the photo and in the render, print each line's angle and bow, and write one "
                    "trace_*.png per line with both traces drawn on both images. The start must lie within about 3 px of the line in "
                    "each image; where the render's line starts elsewhere (camera error), add its start: 'x,y,heading,rx,ry'")
    ap.add_argument("--trace-len", type=float, default=60.0, help="how far to follow each traced line (full-size px)")
    a = ap.parse_args()
    if a.self_test:
        self_test()
    if not (a.photo and a.render and a.out):
        ap.error("--photo, --render and --out are required (or --self-test)")
    try:
        import numpy as np
        from PIL import Image, ImageDraw
    except ImportError:
        sys.exit("needs numpy and pillow: python3 -m venv .venv && .venv/bin/pip install numpy pillow")

    P, R = Image.open(a.photo).convert("RGB"), Image.open(a.render).convert("RGB")
    if P.size != R.size:
        sys.exit(f"photo {P.size} and render {R.size} must be the same size and aligned (camera.md, 4a)")
    W, H = P.size
    if a.trace:
        from PIL import ImageDraw
        os.makedirs(a.out, exist_ok=True)
        print("start           heading   photo line: angle, bow, length        render line: angle, bow, length   (deg on screen, y up; "
              "bow = middle above (+) / below (-) the chord, px)")
        for n, t in enumerate(a.trace.split(";")):
            v = [float(u) for u in t.split(",")]
            (sx, sy), hd = v[:2], (v[2] if len(v) > 2 else 0.0)
            rs = (v[3], v[4]) if len(v) >= 5 else (sx, sy)   # where the same line starts in the render, if not at x,y
            ln = a.trace_len
            (pp, sp), (rr, sr) = trace_best(P, (sx, sy), hd, ln), trace_best(R, rs, hd, ln)
            f = lambda pl: (lambda s: f"{s[0]:6.1f} deg {s[1]:+5.1f} px {s[2]:5.0f} px" if s else "no line found here      ")(slope(pl))
            dif = ""
            if slope(pp) and slope(rr):
                da = slope(pp)[0] - slope(rr)[0]
                dif = "  DIFFERS" if abs(da) > a.angle_tol or abs(slope(pp)[1] - slope(rr)[1]) > max(2.0, a.cam_err or 2.0) else ""
            sm = f"   smoothed {sp or 0:.0f}/{sr or 0:.0f} px"
            print(f"({sx:5.0f},{sy:5.0f})  {hd:6.1f}    {f(pp)}      {f(rr)}{dif}{sm}")
            # sheet: photo | render crops, enlarged, both traces on both (photo red, render cyan)
            half = int(ln + 20); box = (int(sx) - half, int(sy) - half, int(sx) + half, int(sy) + half); sc = max(1, 700 // (2 * half))
            panels = []
            for im in (P, R):
                c = im.crop(box).resize((2 * half * sc,) * 2, Image.LANCZOS); d = ImageDraw.Draw(c)
                for pl, col in ((pp, (235, 50, 50)), (rr, (40, 220, 230))):
                    if len(pl) > 1:
                        d.line([((x - box[0]) * sc, (y - box[1]) * sc) for x, y in pl], fill=col, width=3)
                d.ellipse([((sx - box[0]) * sc) - 5, ((sy - box[1]) * sc) - 5, ((sx - box[0]) * sc) + 5, ((sy - box[1]) * sc) + 5], outline="yellow", width=2)
                panels.append(c)
            sh = Image.new("RGB", (2 * panels[0].size[0] + 10, panels[0].size[1] + 40), "white"); dr2 = ImageDraw.Draw(sh)
            for i, c in enumerate(panels):
                sh.paste(c, (i * (c.size[0] + 10), 40))
            dr2.text((4, 4), f"trace from ({sx:.0f},{sy:.0f}) heading {hd:.0f} deg | red = photo line, cyan = render line, on both | photo: {f(pp)} | render: {f(rr)}", fill="black")
            dr2.text((4, 20), "left: photo   right: render", fill="black")
            sh.save(os.path.join(a.out, f"trace_{n:02d}_{int(sx)}_{int(sy)}.png"))
        return
    mask = read_mask(a.exr) if a.exr else None
    if a.photo_mask:
        pm = np.asarray(Image.open(a.photo_mask).convert("L")) > 127
        if pm.shape != (H, W):
            sys.exit(f"--photo-mask {pm.shape[::-1]} must be the photo's size {P.size}")
        mask = pm if mask is None else (mask | pm)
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

    if not a.cell and not a.no_coarse:
        # coarse to fine: the whole object and full-length strips first, so a long line or boundary
        # is seen whole, how far it runs and where it ends, before the cells cut it into pieces
        index["coarse"] = {}
        for cid, level, box in coarse_boxes(mask, W, H):
            fn = f"L{level}_{cid}.png"
            obj = mask[box[1]:box[3], box[0]:box[2]] if mask is not None else None
            coarse_sheet(P.crop(box), R.crop(box), cid, box, level, a.cam_err, a.angle_tol, obj, a.coarse_width).save(os.path.join(a.out, fn))
            index["coarse"][cid] = {"level": level, "box": list(box), "sheet": fn, "notes": ""}
        print(f"level 0-1 sheets first (whole object, strips along it): {' '.join(v['sheet'] for v in index['coarse'].values())}")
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
            obj = mask[box[1]:box[3], box[0]:box[2]] if mask is not None else None
            sheet(P.crop(box), R.crop(box), cid, box, scale, a.cam_err, a.angle_tol, obj).save(os.path.join(a.out, fn))
            index["cells"][cid] = {"box": list(box), "cover": cover, "sheet": fn, "notes": ""}
    g.save(os.path.join(a.out, f"grid{('_' + a.cell) if a.cell else ''}.png"))
    json.dump(index, open(idx_path, "w"), indent=1)
    todo = [k for k, v in index["cells"].items() if v.get("sheet")]
    lv = sorted({2 + k.count('.') for k in todo})
    print(f"then {len(todo)} cells (level {'-'.join(map(str, (lv[0], lv[-1]) if len(lv) > 1 else lv))}) to read, in this order: {' '.join(todo)}")


if __name__ == "__main__":
    main()
