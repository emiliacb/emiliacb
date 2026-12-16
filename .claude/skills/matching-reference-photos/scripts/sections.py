#!/usr/bin/env python3
"""Sections of a GLB along an axis: the 3D form of each negative space (void solid) and, with
--flow, a plausibility check of the area distribution for objects that move through air or water.

    python3 sections.py model_voids.glb --out sec/                 # sections and void dimensions
    python3 sections.py model_voids.glb --out sec/ --flow          # + area distribution check

Give it the GLB variant that holds each negative space as its own closed solid named void_<name>
(the volume the cut removes: cutter intersected with the uncut body; voids.md, 4f). Without void
solids, enclosed ducts are still filled in the outer sections, but open mouths are not.

Axes are the renderer's (Jolteon, Z up): a GLB point (x, y, z) is read as (x, -z, y). --axis is
the flow axis, x by default; --up is z. Every station is a plane across --axis; each part is
rasterised in that plane (--res px across the object), so a cut that leaves a hole shows it.

Writes in --out:
  report.json            per station: area of the outer body (all parts, voids filled in) and of
                         each void, its width, height, centroid and wall (the thinnest material
                         between the void and the outside at that station, 0 where it is open);
                         per void: depth along the axis, the mouth (the void's edge that touches
                         the outside in the side section) with its rake and length, and the plan.
                         rake_deg: the mouth line's angle from the plane across the axis; + when
                         its upper end (plan: its +y end) lies further along +axis.
  sections_<void>.png    cross-sections at --n-show stations through the void: outer body grey,
                         void magenta, each with station, area and wall printed.
  long_<void>.png        side section (plane through the void's centroid, containing the axis and
                         --up) and plan section, with the fitted mouth line in yellow.
  area.png               (--flow) area against station, outer body and each void, flags marked.

--flow prints and stores, for the outer body (all parts, voids filled) and for each void:
  jump   a change in area between neighbouring stations beyond the local trend, as % of the
         largest area, kept only where it has the same size at twice the spacing (a step keeps
         its size, a smooth change or a kink shrinks) and is at least --jump-min. For a void, only
         the duct proper is read: from the first station behind the mouth (where the void no
         longer touches the outside) to its end; the mouth's own outline is compared in photos.
  pinch  (voids) the deepest local narrowing of the duct: 1 - A_min / the smaller of the largest
         areas before and after it; flagged above 0.05. A duct that only widens gives 0.
  gap    (voids) stations between the duct's first and last where its area is zero: it stops
         and starts again, so it does not lead from the mouth to its end.
Areas are exact (each part's section polygon, not its pixels); the outer body's union is rastered
at --res and corrected by each part's raster error on its free edge. Measured (n 480, res 512) on
three test bodies. A body with a duct from a raked mouth under it, turning up to the axis, and a
hollow in its tail: 4 correct variants (other rake, depth and mouth size; a smooth bump on top;
square-edged fins) and 6 wrong ones. A body of revolution with a straight duct from its nose: 1
correct, 2 wrong. The same with a thin wing 6 m wide (7 times the body's width): 1 correct, 2 wrong.
Correct ducts gave changes up to 0.06 % and no pinch; correct outer bodies none above 1.1 % except
the real edges below. Body steps of 1.7, 4.3 and 13.4 % were found as jumps of 1.4, 3.6 and 11.2 %
(the step was 1 cm long, shorter than one spacing), duct steps of 14 %, duct pinches of 20 % and
50 % of the area gave pinch 0.12 and 0.43-0.44, a duct in two pieces gave a gap. Square leading and
trailing edges of thin fins gave jumps of 1.3-1.5 %, and the wing's blunt leading edge 7.8 %: a jump
is a real step in the model, which may be right; check it in the photos.
Before the exact areas, at the old default res 256, the smooth duct in the wide body gave a false
jump of 1.1 % and the wing's faces false jumps of 9.4 % (a whole pixel row across its span flipped
at once); at res 1024 still 2.2 %. Now: none at 512 and 1024; at 256 one of 1.1 % where the wing's
trailing edge gets thinner than a pixel, so keep --res at 512 or more.
At n 240 a sharp kink in a correct body gave 0.71 %: keep n at 480 or more.
These read the model, not the photo: they find shapes no photo shows (a duct interior), not
shapes that differ from the photo. About 15 s per GLB of 8000-14000 triangles at res 512.

Needs numpy and pillow. Self-test: sections.py --self-test
"""
import argparse
import json
import math
import os
import struct
import sys

AX = {"x": 0, "y": 1, "z": 2}


# ---------------------------------------------------------------- GLB
def _mat(n):
    import numpy as np
    if "matrix" in n:
        return np.array(n["matrix"], float).reshape(4, 4).T
    t = n.get("translation", [0, 0, 0]); q = n.get("rotation", [0, 0, 0, 1]); s = n.get("scale", [1, 1, 1])
    x, y, z, w = q
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M = np.eye(4); M[:3, :3] = R * np.array(s); M[:3, 3] = t
    return M


def load_glb(path):
    """[(node name, triangles (M, 3, 3))] in Z-up coordinates, every mesh node with its full transform."""
    import numpy as np
    d = open(path, "rb").read()
    jl = struct.unpack_from("<I", d, 12)[0]; g = json.loads(d[20:20 + jl]); o = 20 + jl
    bl = struct.unpack_from("<I", d, o)[0]; buf = d[o + 8:o + 8 + bl]
    CT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def acc(i):
        a = g["accessors"][i]; bv = g["bufferViews"][a["bufferView"]]; dt = np.dtype(CT[a["componentType"]]); nc = NC[a["type"]]
        st = bv.get("byteStride", dt.itemsize * nc); off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.ndarray((a["count"], nc), dt, buffer=buf, offset=off, strides=(st, dt.itemsize)).copy()
    out = []
    parents = {c: i for i, n in enumerate(g["nodes"]) for c in n.get("children", [])}

    def world(i):
        M = _mat(g["nodes"][i])
        while i in parents:
            i = parents[i]; M = _mat(g["nodes"][i]) @ M
        return M
    for i, n in enumerate(g["nodes"]):
        if "mesh" not in n:
            continue
        M = world(i); tris = []
        for p in g["meshes"][n["mesh"]]["primitives"]:
            if p.get("mode", 4) != 4:
                continue
            P = acc(p["attributes"]["POSITION"]).astype(float)
            I = acc(p["indices"]).ravel() if "indices" in p else np.arange(len(P))
            P = P @ M[:3, :3].T + M[:3, 3]
            P = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)          # glTF Y-up -> Z-up
            tris.append(P[I.reshape(-1, 3)])
        if tris:
            out.append((n.get("name", f"node{i}"), np.concatenate(tris)))
    return out


# ---------------------------------------------------------------- slicing
def slice_area(t, q0, q1, u_ax, v_ax):
    """Exact area of a closed mesh's section from its cut segments q0-q1 (shoelace), each oriented so
    the triangle's outward normal lies on its right: no pixels, so no quantisation."""
    import numpy as np
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    du, dv = q1[:, u_ax] - q0[:, u_ax], q1[:, v_ax] - q0[:, v_ax]
    flip = (dv * n[:, u_ax] - du * n[:, v_ax]) < 0
    a0 = np.where(flip[:, None], q1, q0); a1 = np.where(flip[:, None], q0, q1)
    return float(0.5 * np.sum(a0[:, u_ax] * a1[:, v_ax] - a1[:, u_ax] * a0[:, v_ax]))


def slice_mask(tris, ax, c, u_ax, v_ax, u0, v0, du, nu, nv, with_area=False):
    """Inside/outside raster of a closed mesh in the plane coordinate[ax] = c: rows = v (top = high v), cols = u.
    with_area: also return the section's exact area (slice_area)."""
    import numpy as np
    d = tris[:, :, ax] - c
    s = d > 0
    cross = s.any(1) & ~s.all(1)
    empty = (np.zeros((nv, nu), bool), 0.0) if with_area else np.zeros((nv, nu), bool)
    if not cross.any():
        return empty
    t, dd = tris[cross], d[cross]
    K, P = [], []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        da, db = dd[:, a], dd[:, b]
        k = (da > 0) != (db > 0)
        w = np.where(k, da / np.where(k, da - db, 1), 0)[:, None]
        K.append(k); P.append(t[:, a] + w * (t[:, b] - t[:, a]))
    K, P = np.array(K), np.array(P)                    # (3, M), (3, M, 3)
    ok = K.sum(0) == 2
    if not ok.any():
        return empty
    K, P = K[:, ok], P[:, ok]
    two = np.argsort(~K, axis=0, kind="stable")[:2]    # the two crossed edges of each triangle
    r = np.arange(K.shape[1])
    q0, q1 = P[two[0], r], P[two[1], r]
    area = slice_area(t[ok], q0, q1, u_ax, v_ax) if with_area else None
    S = np.stack([q0[:, u_ax], q0[:, v_ax], q1[:, u_ax], q1[:, v_ax]], 1)
    vc = v0 + (np.arange(nv) + 0.5) * dv_(du)
    lo, hi = np.minimum(S[:, 1], S[:, 3]), np.maximum(S[:, 1], S[:, 3])
    hit = (vc[None, :] >= lo[:, None]) & (vc[None, :] < hi[:, None])
    si, ri = np.nonzero(hit)
    f = (vc[ri] - S[si, 1]) / (S[si, 3] - S[si, 1])
    uc = S[si, 0] + f * (S[si, 2] - S[si, 0])
    k = np.clip(np.ceil((uc - u0) / du - 0.5).astype(int), 0, nu)
    cnt = np.zeros((nv, nu + 1), np.int32)
    np.add.at(cnt, (ri, k), 1)
    m = (np.cumsum(cnt, 1)[:, :nu] % 2) == 1
    return (m[::-1], area) if with_area else m[::-1]


def dv_(du):
    return du      # square pixels


def fill_holes(m):
    """Fill enclosed holes of a 2D mask (flood from the border), numpy only."""
    import numpy as np
    out = np.zeros_like(m); free = ~m
    out[0, :] = free[0, :]; out[-1, :] = free[-1, :]; out[:, 0] = free[:, 0]; out[:, -1] = free[:, -1]
    while True:
        n = out.copy()
        n[1:] |= out[:-1]; n[:-1] |= out[1:]; n[:, 1:] |= out[:, :-1]; n[:, :-1] |= out[:, 1:]
        n &= free
        if (n == out).all():
            return ~out
        out = n


def boundary(m):
    import numpy as np
    e = m.copy(); e[1:] &= m[:-1]; e[:-1] &= m[1:]; e[:, 1:] &= m[:, :-1]; e[:, :-1] &= m[:, 1:]
    return m & ~e


def dilate(m):
    n = m.copy(); n[1:] |= m[:-1]; n[:-1] |= m[1:]; n[:, 1:] |= m[:, :-1]; n[:, :-1] |= m[:, 1:]
    return n


def min_dist(a, b, px):
    """Smallest distance between two pixel sets, in model units."""
    import numpy as np
    pa, pb = np.argwhere(boundary(a)), np.argwhere(boundary(b))
    if not len(pa) or not len(pb):
        return None
    best = np.inf
    for i in range(0, len(pa), 512):
        dd = ((pa[i:i + 512, None, :] - pb[None, :, :]) ** 2).sum(-1)
        best = min(best, float(dd.min()))
    return math.sqrt(best) * px


# ---------------------------------------------------------------- analysis
class Grid:
    def __init__(self, parts, ax, up, res, n):
        import numpy as np
        allp = np.concatenate([t.reshape(-1, 3) for _, t in parts])
        self.lo, self.hi = allp.min(0), allp.max(0)
        self.ax, self.v = ax, up
        self.u = [i for i in range(3) if i not in (ax, up)][0]
        span = max(self.hi[self.u] - self.lo[self.u], self.hi[self.v] - self.lo[self.v])
        self.px = span / res
        self.u0, self.v0 = self.lo[self.u] - 2 * self.px, self.lo[self.v] - 2 * self.px
        self.nu = int(math.ceil((self.hi[self.u] - self.lo[self.u]) / self.px)) + 4
        self.nv = int(math.ceil((self.hi[self.v] - self.lo[self.v]) / self.px)) + 4
        L = self.hi[ax] - self.lo[ax]
        self.st = self.lo[ax] + (np.arange(n) + 0.5) * L / n + 1e-7 * L

    def mask(self, tris, c, with_area=False):
        return slice_mask(tris, self.ax, c, self.u, self.v, self.u0, self.v0, self.px, self.nu, self.nv, with_area)


def stations(parts, voids, grid, keep_masks=False):
    """Areas are exact for each part (slice_area). The outer body (the union of the parts, holes
    filled) is rastered, then corrected by each part's own raster error (exact minus raster area):
    row-aligned edges, such as the faces of a thin wide wing, otherwise flip a whole pixel row at
    once and read as steps."""
    import numpy as np
    rows, masks = [], []
    for c in grid.st:
        res = {nm: grid.mask(t, c, with_area=True) for nm, t in parts}
        ms = {nm: m for nm, (m, _) in res.items()}
        exact = {nm: max(a, 0.0) for nm, (_, a) in res.items()}
        env = np.zeros((grid.nv, grid.nu), bool)
        for m in ms.values():
            env |= m
        env = fill_holes(env)
        corr = 0.0
        for nm, m in ms.items():          # a part's raster error lies on its edge: count only the share
            if not m.any():               # of its edge that is not inside another part (not on the union's edge);
                corr += exact[nm]         # a sliver thinner than a pixel (a sharp trailing edge) counts whole
                continue
            e = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
            others = np.zeros_like(m)
            for o, mo in ms.items():
                if o != nm:
                    others |= mo
            share = float((e & ~others).sum()) / max(int(e.sum()), 1)
            corr += share * (exact[nm] - m.sum() * grid.px ** 2)
        outer = float(env.sum() * grid.px ** 2 + corr) if env.any() else 0.0
        r = dict(station=float(c), outer_area=max(outer, 0.0), voids={})
        air = ~env
        for v in voids:
            m = ms[v]; a = exact[v] if m.any() else 0.0
            e = dict(area=a)
            if a > 0:
                ys, xs = np.nonzero(m)
                e.update(width=float((np.ptp(xs) + 1) * grid.px), height=float((np.ptp(ys) + 1) * grid.px),
                         centroid=[float(grid.u0 + (xs.mean() + 0.5) * grid.px), float(grid.v0 + (grid.nv - ys.mean() - 0.5) * grid.px)],
                         wall=0.0 if (dilate(m) & air).any() else min_dist(m, air, grid.px))
            r["voids"][v] = e
        rows.append(r)
        if keep_masks:
            masks.append((env, {v: ms[v] for v in voids}))
    return rows, masks


def long_section(parts, void, grid, which):
    """Section through the void's centroid: 'side' (plane across u: axis and up) or 'plan' (across up)."""
    import numpy as np
    tv = dict(parts)[void]; cen = tv.reshape(-1, 3).mean(0)
    cut_ax = grid.u if which == "side" else grid.v
    other = grid.v if which == "side" else grid.u
    a0 = grid.lo[grid.ax] - 2 * grid.px; o0 = grid.lo[other] - 2 * grid.px
    na = int(math.ceil((grid.hi[grid.ax] - grid.lo[grid.ax]) / grid.px)) + 4
    no = int(math.ceil((grid.hi[other] - grid.lo[other]) / grid.px)) + 4
    env = np.zeros((no, na), bool); vm = None
    for nm, t in parts:
        m = slice_mask(t, cut_ax, cen[cut_ax] + 1e-7, grid.ax, other, a0, o0, grid.px, na, no)
        env |= m
        if nm == void:
            vm = m
    return fill_holes(env), vm, (a0, o0)


def mouth(env, vm, px, origin):
    """Fit the void's edge that touches the outside (the mouth) in a long section: rake and length."""
    import numpy as np
    air = ~env
    mp = np.argwhere(vm & dilate(air))
    if len(mp) < 3:
        return None
    a0, o0 = origin; no = vm.shape[0]
    x = a0 + (mp[:, 1] + 0.5) * px; y = o0 + (no - mp[:, 0] - 0.5) * px
    A = np.stack([y, np.ones_like(y)], 1); b, c = np.linalg.lstsq(A, x, rcond=None)[0]
    res = x - (b * y + c)
    return dict(rake_deg=round(math.degrees(math.atan(b)), 2), length=round(float(np.hypot(np.ptp(x), np.ptp(y))), 4),
                fit_rms=round(float(np.sqrt((res ** 2).mean())), 4), points=int(len(mp)), line=[float(b), float(c)],
                span=[float(y.min()), float(y.max())])


def jumps(A, Amax, jump_min):
    """Steps in A: changes between neighbouring stations beyond the local trend, at spacing h and 2h.
    Returns every interval where both spacings agree (a step keeps its size, a smooth change or a
    kink does not) and the size is at least jump_min % of Amax: [(index, % at h, % at 2h)], largest first,
    and the largest excess at h whatever its ratio (index, % at h, % at 2h)."""
    import numpy as np
    A = np.asarray(A, float)

    def excess(a):
        d = np.diff(a); out = np.zeros_like(d)
        for i in range(len(d)):
            nb = np.r_[d[max(0, i - 5):i], d[i + 1:i + 6]]
            out[i] = abs(d[i] - np.median(nb)) if len(nb) else abs(d[i])
        return 100 * out / Amax
    ef, ec = excess(A), excess(A[::2])
    if len(ef) < 5:
        return [], (0, 0.0, 0.0)
    found = []
    for i in range(2, len(ef) - 2):
        c = ec[min(i // 2, len(ec) - 1)]
        if ef[i] >= jump_min and 0.75 <= c / ef[i] <= 1.33:
            found.append((i, float(ef[i]), float(c)))
    found.sort(key=lambda r: -r[1])
    keep = []
    for r in found:                       # one entry per step (neighbouring intervals share it)
        if all(abs(r[0] - k[0]) > 2 for k in keep):
            keep.append(r)
    i = int(np.argmax(ef[2:-2])) + 2
    return keep, (i, float(ef[i]), float(ec[min(i // 2, len(ec) - 1)]))


def pinch(A):
    import numpy as np
    A = np.asarray(A, float); nz = np.nonzero(A > 0)[0]
    if len(nz) < 3:
        return 0.0, None, []
    a = A[nz[0]:nz[-1] + 1]
    gaps = [int(nz[0] + k) for k in np.nonzero(a == 0)[0]]
    sm = np.array([np.median(a[max(0, i - 1):i + 2]) for i in range(len(a))])
    best, at = 0.0, None
    for i in range(1, len(sm) - 1):
        lm, rm = sm[:i].max(), sm[i + 1:].max()
        if sm[i] < lm and sm[i] < rm:
            p = 1 - sm[i] / min(lm, rm)
            if p > best:
                best, at = p, int(nz[0] + i)
    return float(best), at, gaps


def flow(rows, voids, jump_min):
    import numpy as np
    out = {}
    series = {"outer body": [r["outer_area"] for r in rows]}
    for v in voids:
        series[v] = [r["voids"][v]["area"] for r in rows]
    st = [r["station"] for r in rows]
    for name, A in series.items():
        Amax = max(max(A), 1e-12)
        nz = np.nonzero(np.asarray(A) > 0)[0]
        lo, hi = (int(nz[0]), int(nz[-1])) if len(nz) else (0, len(A) - 1)
        enclosed = None
        if name != "outer body" and len(nz):
            # the duct proper starts where the void stops touching the outside (the mouth is behind it):
            # the mouth's oblique entry changes area sharply and is compared in the photos instead
            opn = [i for i in range(lo, hi + 1) if rows[i]["voids"][name]["area"] > 0 and rows[i]["voids"][name].get("wall") == 0]
            if opn and opn[-1] < hi:
                lo = opn[-1] + 1; enclosed = round(st[lo], 4)
        found, big = jumps(A[lo:hi + 1], Amax, jump_min)
        at = lambda i: round(0.5 * (st[lo + i] + st[lo + i + 1]), 4)
        e = dict(jumps=[dict(at=at(i), pct=round(f, 2), pct_2h=round(c, 2)) for i, f, c in found],
                 largest_change=dict(at=at(big[0]), pct=round(big[1], 2), pct_2h=round(big[2], 2)))
        if name != "outer body":
            e["enclosed_from"] = enclosed
            p, at, gaps = pinch([0.0] * lo + list(A[lo:]))
            e.update(pinch=round(p, 3), pinch_at=None if at is None else round(st[at], 4),
                     gap_stations=len(gaps), gap_at=[round(st[g], 4) for g in gaps[:1]] + ([round(st[gaps[-1]], 4)] if len(gaps) > 1 else []))
        e["flags"] = [f"jump {j['pct']} % of the largest area at {j['at']}" for j in e["jumps"]]
        if e.get("pinch", 0) > PINCH_FLAG:
            e["flags"].append(f"pinch {e['pinch']} at {e['pinch_at']}")
        if e.get("gap_stations"):
            e["flags"].append(f"gap: area zero over {e['gap_stations']} stations from {e['gap_at'][0]}")
        out[name] = e
    return out, series


PINCH_FLAG = 0.05   # measured: ducts that only widen gave <= 0.001; a 20 % pinch gave 0.12


# ---------------------------------------------------------------- drawing
def _font():
    from PIL import ImageFont
    return ImageFont.load_default()


def draw_sections(masks, rows, idx, void, path):
    import numpy as np
    from PIL import Image, ImageDraw
    tiles = []
    for i in idx:
        env, vm = masks[i][0], masks[i][1][void]
        a = np.full(env.shape + (3,), 255, np.uint8); a[env] = (150, 150, 150); a[vm] = (220, 40, 160)
        a[boundary(env)] = (40, 40, 40)
        im = Image.fromarray(a); s = max(1, 220 // max(im.size)); im = im.resize((im.width * s, im.height * s), Image.NEAREST)
        t = Image.new("RGB", (im.width, im.height + 30), "white"); t.paste(im, (0, 30)); dr = ImageDraw.Draw(t)
        v = rows[i]["voids"][void]; w = v.get("wall")
        dr.text((2, 2), f"st {rows[i]['station']:.3f}  A {v['area']:.4f}", fill="black")
        dr.text((2, 15), f"wall {'open' if w == 0 else ('-' if w is None else f'{w:.4f}')}", fill="black")
        tiles.append(t)
    W = sum(t.width for t in tiles) + 4 * len(tiles); H = max(t.height for t in tiles) + 24
    sheet = Image.new("RGB", (W, H), "white"); x = 0
    for t in tiles:
        sheet.paste(t, (x, 24)); x += t.width + 4
    ImageDraw.Draw(sheet).text((4, 4), f"{void}: cross-sections looking along the axis (+u right, up at top). grey = outer body, magenta = void", fill="black")
    sheet.save(path)


def draw_long(parts_side, parts_plan, void, px, path):
    import numpy as np
    from PIL import Image, ImageDraw
    tiles = []
    for (env, vm, org), lab in ((parts_side, "side section (axis right, up at top)"), (parts_plan, "plan section (axis right)")):
        a = np.full(env.shape + (3,), 255, np.uint8); a[env] = (150, 150, 150)
        if vm is not None:
            a[vm] = (220, 40, 160)
        a[boundary(env)] = (40, 40, 40)
        im = Image.fromarray(a); s = max(1, 900 // max(im.size)); im = im.resize((im.width * s, im.height * s), Image.NEAREST)
        dr = ImageDraw.Draw(im)
        mo = mouth(env, vm, px, org) if vm is not None else None
        if mo:
            b, c = mo["line"]; a0, o0 = org; no = env.shape[0]
            pts = [((b * y + c - a0) / px * s, (no - (y - o0) / px) * s) for y in mo["span"]]
            dr.line(pts, fill=(250, 210, 0), width=3)
        t = Image.new("RGB", (im.width, im.height + 18), "white"); t.paste(im, (0, 18))
        ImageDraw.Draw(t).text((2, 2), lab + (f"   mouth rake {mo['rake_deg']} deg, length {mo['length']}" if mo else ""), fill="black")
        tiles.append(t)
    H = sum(t.height for t in tiles) + 30; W = max(t.width for t in tiles)
    sheet = Image.new("RGB", (W, H), "white"); y = 24
    for t in tiles:
        sheet.paste(t, (0, y)); y += t.height + 6
    ImageDraw.Draw(sheet).text((4, 4), f"{void}: grey = outer body, magenta = void, yellow = fitted mouth line (void edge touching the outside)", fill="black")
    sheet.save(path)


def draw_area(st, series, fl, path):
    from PIL import Image, ImageDraw
    W, H, m = 900, 420, 50
    im = Image.new("RGB", (W, H), "white"); dr = ImageDraw.Draw(im)
    x0, x1 = min(st), max(st); ymax = max(max(v) for v in series.values()) * 1.05
    X = lambda s: m + (s - x0) / (x1 - x0) * (W - 2 * m)
    Y = lambda a: H - m - a / ymax * (H - 2 * m)
    dr.rectangle([m, m, W - m, H - m], outline="black")
    cols = [(30, 30, 30), (220, 40, 160), (30, 140, 220), (40, 170, 60), (230, 120, 20)]
    for k, (name, A) in enumerate(series.items()):
        c = cols[k % len(cols)]
        dr.line([(X(s), Y(a)) for s, a in zip(st, A)], fill=c, width=2)
        e = fl[name]
        txt = f"{name}: " + ("; ".join(f"JUMP {j['pct']}% at {j['at']}" for j in e["jumps"][:3]) or "no jump")
        if "pinch" in e:
            txt += f"; pinch {e['pinch']}" + (f" at {e['pinch_at']}" if e["pinch_at"] is not None else "") + (f"; GAP {e['gap_stations']} stations" if e["gap_stations"] else "")
        dr.text((m + 4, m + 4 + 14 * k), txt, fill=c)
        for j in e["jumps"]:
            dr.line([(X(j["at"]), m), (X(j["at"]), H - m)], fill=c, width=1)
        if e.get("pinch_at") is not None and e["pinch"] > 0:
            dr.ellipse([X(e["pinch_at"]) - 4, Y(A[st.index(min(st, key=lambda s: abs(s - e['pinch_at'])))]) - 4,
                        X(e["pinch_at"]) + 4, Y(A[st.index(min(st, key=lambda s: abs(s - e['pinch_at'])))]) + 4], outline=c)
    dr.text((m, H - m + 8), f"station along the axis {x0:.3f} .. {x1:.3f}; area 0 .. {ymax:.4f} (model units^2)", fill="black")
    im.save(path)


# ---------------------------------------------------------------- main
def run(glb, out, axis="x", up="z", res=512, n=480, n_show=8, void_prefix="void_", exclude=(), do_flow=False, jump_min=1.0, quiet=False):
    import numpy as np
    parts = [(nm, t) for nm, t in load_glb(glb) if not any(nm.lower().startswith(x.lower()) for x in exclude)]
    if not parts:
        sys.exit("no mesh parts in the GLB")
    voids = [nm for nm, _ in parts if nm.lower().startswith(void_prefix)]
    grid = Grid(parts, AX[axis], AX[up], res, n)
    rows, masks = stations(parts, voids, grid, keep_masks=True)
    os.makedirs(out, exist_ok=True)
    rep = dict(glb=glb, axis=axis, up=up, pixel=grid.px, stations=rows, voids={})
    for v in voids:
        idx = [i for i, r in enumerate(rows) if r["voids"][v]["area"] > 0]
        if not idx:
            continue
        sel = [idx[int(round(k * (len(idx) - 1) / max(n_show - 1, 1)))] for k in range(min(n_show, len(idx)))]
        draw_sections(masks, rows, sel, v, os.path.join(out, f"sections_{v}.png"))
        side, plan = long_section(parts, v, grid, "side"), long_section(parts, v, grid, "plan")
        draw_long(side, plan, v, grid.px, os.path.join(out, f"long_{v}.png"))
        tv = dict(parts)[v].reshape(-1, 3)
        walls = [rows[i]["voids"][v]["wall"] for i in idx if rows[i]["voids"][v].get("wall")]
        ms, mp = mouth(*side[:2], grid.px, side[2]), mouth(*plan[:2], grid.px, plan[2])
        rep["voids"][v] = dict(start=float(tv[:, grid.ax].min()), end=float(tv[:, grid.ax].max()),
                               depth_along_axis=float(np.ptp(tv[:, grid.ax])),
                               max_width=max(rows[i]["voids"][v]["width"] for i in idx), max_height=max(rows[i]["voids"][v]["height"] for i in idx),
                               min_wall=min(walls) if walls else None,
                               mouth_side={k: ms[k] for k in ("rake_deg", "length", "fit_rms")} if ms else None,
                               mouth_plan={k: mp[k] for k in ("rake_deg", "length", "fit_rms")} if mp else None)
    if do_flow:
        fl, series = flow(rows, voids, jump_min)
        rep["flow"] = fl
        draw_area([r["station"] for r in rows], series, fl, os.path.join(out, "area.png"))
    json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1)
    if not quiet:
        for v, e in rep["voids"].items():
            print(f"{v}: {e['start']:.3f}..{e['end']:.3f} along {axis} (depth {e['depth_along_axis']:.3f}), max width {e['max_width']:.3f}, "
                  f"max height {e['max_height']:.3f}, thinnest wall {e['min_wall']}, mouth side {e['mouth_side']}, plan {e['mouth_plan']}")
        for k, e in rep.get("flow", {}).items():
            print(f"flow {k}: " + ("; ".join(e["flags"]) if e["flags"] else "no jump, pinch or gap")
                  + f"   (largest change {e['largest_change']['pct']} % at {e['largest_change']['at']}"
                  + (f", pinch {e['pinch']}, duct from {e['enclosed_from']}" if "pinch" in e else "") + ")")
        print(f"wrote {out}/report.json and the sheets")
    return rep


def self_test():
    """A tube with a blind bore: wall, depth and a straight mouth (rake 0) must come out right."""
    import numpy as np
    import tempfile

    def cyl(r, z0, z1, n=48):     # along x, closed, outward normals; returns triangles in GLB (Y-up) space
        a = np.linspace(0, 2 * np.pi, n, endpoint=False); ring = np.stack([np.cos(a) * r, np.sin(a) * r], 1)
        V = [(z0, 0, 0), (z1, 0, 0)] + [(z0, y, z) for y, z in ring] + [(z1, y, z) for y, z in ring]
        F = []
        for i in range(n):
            j = (i + 1) % n
            F += [(0, 2 + j, 2 + i), (1, 2 + n + i, 2 + n + j), (2 + i, 2 + j, 2 + n + j), (2 + i, 2 + n + j, 2 + n + i)]
        V = np.array(V, np.float32)[:, [0, 2, 1]] * [1, 1, -1]     # Z-up (x,y,z) -> glTF (x, z, -y)
        return V.astype(np.float32), np.array(F, np.uint32)
    parts = {"body": cyl(0.5, 0, 4), "void_bore": cyl(0.3, 0, 1.5)}
    g = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0, 1]}], "nodes": [], "meshes": [], "accessors": [], "bufferViews": []}
    blob = b""
    for k, (nm, (V, F)) in enumerate(parts.items()):
        for arr, typ, ct in ((V, "VEC3", 5126), (F.ravel(), "SCALAR", 5125)):
            g["bufferViews"].append(dict(buffer=0, byteOffset=len(blob), byteLength=arr.nbytes)); blob += arr.tobytes()
            acc = dict(bufferView=len(g["bufferViews"]) - 1, componentType=ct, count=len(arr), type=typ)
            if typ == "VEC3":
                acc.update(min=V.min(0).tolist(), max=V.max(0).tolist())
            g["accessors"].append(acc)
        g["meshes"].append(dict(name=nm, primitives=[dict(attributes=dict(POSITION=2 * k), indices=2 * k + 1)]))
        g["nodes"].append(dict(name=nm, mesh=k))
    g["buffers"] = [dict(byteLength=len(blob))]
    d = tempfile.mkdtemp(); p = os.path.join(d, "t.glb")
    js = json.dumps(g).encode(); js += b" " * (-len(js) % 4)
    open(p, "wb").write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + blob)
    rep = run(p, os.path.join(d, "out"), res=200, n=80, do_flow=True, quiet=True)
    v = rep["voids"]["void_bore"]
    wall = min(r["voids"]["void_bore"]["wall"] or 9 for r in rep["stations"] if r["voids"]["void_bore"]["area"] > 0)
    print(f"depth {v['depth_along_axis']:.3f} (1.5), wall {wall:.3f} (0.2), mouth rake {v['mouth_side']['rake_deg']} (0), flow {rep['flow']['void_bore']}")
    assert abs(v["depth_along_axis"] - 1.5) < 1e-3 and abs(wall - 0.2) < 0.02 and abs(v["mouth_side"]["rake_deg"]) < 2
    A = [r["voids"]["void_bore"]["area"] for r in rep["stations"] if r["voids"]["void_bore"]["area"] > 0]
    assert abs(np.median(A) - math.pi * 0.09) / (math.pi * 0.09) < 0.03
    assert not rep["flow"]["outer body"]["jumps"] and rep["flow"]["void_bore"]["pinch"] < 0.05
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb", nargs="?"); ap.add_argument("--out")
    ap.add_argument("--axis", default="x", choices="xyz", help="flow axis (stations are planes across it)")
    ap.add_argument("--up", default="z", choices="xyz", help="up axis, for the side section")
    ap.add_argument("--res", type=int, default=512, help="raster pixels across the object")
    ap.add_argument("--n", type=int, default=480, help="stations along the axis")
    ap.add_argument("--n-show", type=int, default=8, help="cross-sections drawn per void")
    ap.add_argument("--void-prefix", default="void_"); ap.add_argument("--exclude", default="", help="part-name prefixes to leave out")
    ap.add_argument("--flow", action="store_true", help="area distribution check (jump, pinch, gap)")
    ap.add_argument("--jump-min", type=float, default=1.0, help="smallest jump to report, %% of the largest area")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    try:
        import numpy  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        sys.exit("needs numpy and pillow")
    if a.self_test:
        return self_test()
    if not (a.glb and a.out):
        ap.error("give model.glb and --out (or --self-test)")
    run(a.glb, a.out, a.axis, a.up, a.res, a.n, a.n_show, a.void_prefix.lower(), [x for x in a.exclude.split(",") if x], a.flow, a.jump_min)


if __name__ == "__main__":
    main()
