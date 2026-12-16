#!/usr/bin/env python3
"""Bake base / roughness-metal / normal maps for the atlases written by glb_uv.py.

Every atlas texel gets the world position P and normal N (Jolteon frame, Z up, metres) of the
surface it maps to, by rasterising the triangles in UV space. Where two surfaces overlap in
the projection, the texel belongs to the one furthest out along the region's axis. Texels in
the gutter copy their nearest covered neighbour, so bilinear lookups at island edges are clean.

Your paint rules are a Python file with

    def paint(group, P, N, mask, info):      # P, N: (H, W, 3) float32; mask: (H, W) bool
        ...                                   # info: ppm, W, H, regions, parts, REG (H, W) region names
        return dict(base=lin_rgb,             # (H, W, 3) LINEAR albedo (required)
                    rough=r,                  # (H, W) roughness, default 0.5
                    metal=m,                  # (H, W) 0..1, default 0
                    height=h)                 # (H, W) metres, + = out of the surface, default 0

Content written as a function of P is continuous across region seams.
Outputs per group, in --out:
  <group>_base.png  sRGB albedo            -> Jolteon mat(base_map=, base=(1,1,1))
  <group>_mr.png    R=1, G=rough, B=metal  -> mat(rough_map= or mr_map=, rough=1.0)
  <group>_nrm.png   tangent-space normals from height, frame of glb_uv.py -> mat(normal_map=)
Jolteon multiplies the factors into the maps, so pass base=(1,1,1) and rough=1.0 with them;
metallic=0 keeps the part dielectric whatever B holds.

Without --paint it writes an orientation test pattern (one colour per region, a grid every
--grid-m metres, an arrow towards +X) and a raised grid in the normal map.

  bake_textures.py out.glb atlas.json --out textures/ --paint my_paint.py [--group body]
  bake_textures.py out.glb atlas.json --out textures_test/     # test pattern
  bake_textures.py --self-test
"""
import argparse
import importlib.util
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb_uv as GU  # noqa: E402

OUTWARD = {"+X": (0, 1), "-X": (0, -1), "+Y": (1, 1), "-Y": (1, -1), "+Z": (2, 1), "-Z": (2, -1)}
REG_COL = {"+X": (0.60, 0.10, 0.10), "-X": (0.10, 0.45, 0.45), "+Y": (0.10, 0.50, 0.10),
           "-Y": (0.50, 0.10, 0.50), "+Z": (0.10, 0.15, 0.60), "-Z": (0.55, 0.45, 0.05)}


def group_tris(g, binb, L):
    """per-triangle UV (px), world corners, world corner normals, region of the centroid."""
    byname = GU.mesh_nodes(g)
    UV, PW, NW = [], [], []
    for pn in L["parts"]:
        node = byname[pn]
        for p in g["meshes"][node["mesh"]]["primitives"]:
            if "TEXCOORD_0" not in p["attributes"]:
                raise SystemExit(f"{pn}: no TEXCOORD_0 - run glb_uv.py first and pass its output GLB")
            v, n, vw, nw, M3, _ = GU.world_tris(g, binb, node, p)
            uv = GU.accessor(g, binb, p["attributes"]["TEXCOORD_0"]).astype(np.float64)
            if "indices" in p:
                uv = uv[GU.accessor(g, binb, p["indices"]).reshape(-1).astype(np.int64)]
            UV.append(uv * [L["W"], L["H"]])
            PW.append(vw)
            NW.append(nw)
    return (np.concatenate(UV).reshape(-1, 3, 2), np.concatenate(PW).reshape(-1, 3, 3),
            np.concatenate(NW).reshape(-1, 3, 3))


def region_map(L):
    REG = np.full((L["H"], L["W"]), "", "<U2")
    for rn, R in L["regions"].items():
        REG[R["y0"]:R["y0"] + R["h"], R["x0"]:R["x0"] + R["w"]] = rn
    return REG


def rasterise(L, uvp, pw, nw):
    """-> P (H,W,3), N (H,W,3), covered mask."""
    W, H = L["W"], L["H"]
    REG = region_map(L)
    cen = uvp.mean(1)
    cx = np.clip(cen[:, 0].astype(int), 0, W - 1)
    cy = np.clip(cen[:, 1].astype(int), 0, H - 1)
    reg = REG[cy, cx]
    depth = np.zeros(len(uvp))
    for rn, (ax, sg) in OUTWARD.items():
        s = reg == rn
        depth[s] = sg * pw[s, :, ax].mean(1)
    order = np.argsort(depth)                 # innermost first, outermost drawn last
    img = Image.new("I", (W, H), -1)
    dr = ImageDraw.Draw(img)
    for k in order:
        dr.polygon([tuple(x) for x in uvp[k]], fill=int(k), outline=int(k))
    tid = np.asarray(img, np.int64)
    cov = tid >= 0
    # area each triangle should cover vs texels it kept: the rest is hidden under another surface
    e1, e2 = uvp[:, 1] - uvp[:, 0], uvp[:, 2] - uvp[:, 0]
    area = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    kept = np.bincount(tid[cov], minlength=len(uvp))[:len(uvp)]
    hidden = {}
    for rn in L["regions"]:
        s = reg == rn
        if area[s].sum() > 0:
            hidden[rn] = float(np.clip(1 - kept[s].sum() / area[s].sum(), 0, 1))
    ys, xs = np.nonzero(cov)
    k = tid[ys, xs]
    a, b, c = uvp[k, 0], uvp[k, 1], uvp[k, 2]
    q = np.stack([xs + 0.5, ys + 0.5], 1)
    v0, v1, v2 = b - a, c - a, q - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    lam = np.clip(np.stack([1 - l1 - l2, l1, l2], 1), 0, 1)   # outline texels fall just outside
    lam /= lam.sum(1, keepdims=True)
    P = np.zeros((H, W, 3), np.float32)
    N = np.zeros((H, W, 3), np.float32)
    P[ys, xs] = np.einsum("ij,ijk->ik", lam, pw[k])
    nn = np.einsum("ij,ijk->ik", lam, nw[k])
    N[ys, xs] = nn / (np.linalg.norm(nn, axis=1, keepdims=True) + 1e-20)
    return dilate(P, N, cov, L["pad"] + 2), cov, REG, hidden


def dilate(P, N, cov, steps):
    have = cov.copy()
    for _ in range(steps):
        if have.all():
            break
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            src = np.roll(np.roll(have, dy, 0), dx, 1)
            sel = (~have) & src
            if sel.any():
                P[sel] = np.roll(np.roll(P, dy, 0), dx, 1)[sel]
                N[sel] = np.roll(np.roll(N, dy, 0), dx, 1)[sel]
                have |= sel
    return P, N


def test_pattern(group, P, N, mask, info, grid_m=0.25):
    REG = info["REG"]
    base = np.full(P.shape, 0.18, np.float32)
    for rn, c in REG_COL.items():
        base[REG == rn] = c
    line = np.zeros(mask.shape, bool)
    for ax in range(3):
        f = P[..., ax] / grid_m
        line |= np.abs(f - np.round(f)) * grid_m < 1.5 / info["ppm"]
    base[line] *= 0.25
    # arrow towards +X at the origin of each region (shows mirroring / rotation)
    t = P[..., 0] % (4 * grid_m)
    arrow = (t > grid_m) & (t < 2 * grid_m) & (np.abs((P[..., 1] + P[..., 2]) % (4 * grid_m) - 2 * grid_m) < (2 * grid_m - t) * 0.5)
    base[arrow] = 0.85
    height = np.where(line, 0.0005, 0.0).astype(np.float32)
    return dict(base=base, rough=np.full(mask.shape, 0.5, np.float32), height=height)


def write_maps(out, gname, ppm, base_lin, rough, metal, height):
    os.makedirs(out, exist_ok=True)
    b = np.clip(base_lin, 0, 1)
    srgb = np.where(b <= 0.0031308, 12.92 * b, 1.055 * b ** (1 / 2.4) - 0.055)
    Image.fromarray((srgb * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, f"{gname}_base.png"))
    mr = np.stack([np.ones_like(rough), rough, metal], -1)
    Image.fromarray((np.clip(mr, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, f"{gname}_mr.png"))
    gy, gx = np.gradient(height.astype(np.float64), 1.0 / ppm)   # per metre; rows = bitangent direction
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    Image.fromarray(((n * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, f"{gname}_nrm.png"))
    print(f"{gname}: {b.shape[1]}x{b.shape[0]}  albedo p50 sRGB {np.median(srgb.reshape(-1, 3), 0).round(3)}"
          f"  rough p05/50/95 {np.percentile(rough, [5, 50, 95]).round(3)}")


def bake(glb, layout, out, paint=None, only=(), grid_m=0.25):
    g, binb = GU.read_glb(glb)
    lay = json.load(open(layout)) if isinstance(layout, str) else layout
    res = {}
    for gname, L in lay.items():
        if only and gname not in only:
            continue
        uvp, pw, nw = group_tris(g, binb, L)
        (P, N), cov, REG, hidden = rasterise(L, uvp, pw, nw)
        over = {rn: round(100 * h, 1) for rn, h in hidden.items() if h > 0.02}
        if over:
            print(f"WARN {gname}: % of surface area hidden under another surface in the same projection: {over}."
                  " Those faces show the outer surface's paint; put overlapping parts in separate groups if they are seen.")
        info = dict(L, REG=REG)
        r = paint(gname, P, N, cov, info) if paint else test_pattern(gname, P, N, cov, info, grid_m)
        shp = cov.shape
        rough = np.asarray(r.get("rough", np.full(shp, 0.5)), np.float32)
        metal = np.asarray(r.get("metal", np.zeros(shp)), np.float32)
        height = np.asarray(r.get("height", np.zeros(shp)), np.float32)
        write_maps(out, gname, L["ppm"], np.asarray(r["base"], np.float32), rough, metal, height)
        res[gname] = (P, N, cov, hidden)
    return res


def load_paint(path):
    spec = importlib.util.spec_from_file_location("paint_rules", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "paint"):
        raise SystemExit(f"{path}: no paint(group, P, N, mask, info) function")
    return mod.paint


def self_test():
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.glb"), os.path.join(d, "out.glb")
        q = np.sin(np.radians(20)), np.cos(np.radians(20))
        # two cubes that overlap in the X projection: the bake must report hidden area
        GU.cube_glb(src, [("a", (0, 0.5, 0), (0, 0, 0, 1), (1, 1, 1)), ("b", (2, 0.5, 0), (0, 0, 0, 1), (1, 1, 1))])
        g, binb = GU.read_glb(src)
        nb, layout = GU.add_uvs(g, binb, [("t", 40.0, ["a", "b"])])
        GU.write_glb(dst, g, nb)
        hid = bake(dst, layout, d)["t"][3]
        assert hid["+X"] > 0.4 and hid["-X"] > 0.4 and hid["+Z"] < 0.02, hid
        # separated cubes, one rotated: every texel must map back to its own surface
        GU.cube_glb(src, [("a", (0, 0.5, 0), (0, 0, 0, 1), (1, 1, 1)),
                          ("b", (2, 2.5, 2), (q[0], 0, 0, q[1]), (0.8, 0.8, 0.8))])
        g, binb = GU.read_glb(src)
        nb, layout = GU.add_uvs(g, binb, [("t", 80.0, ["a", "b"])])
        GU.write_glb(dst, g, nb)
        res = bake(dst, layout, d)
        P, N, cov, hid = res["t"]
        assert max(hid.values()) < 0.02, hid
        g, binb = GU.read_glb(dst)
        L = layout["t"]
        worst = 0.0
        for node in g["nodes"]:
            p = g["meshes"][node["mesh"]]["primitives"][0]
            v, n, vw, nw, M3, _ = GU.world_tris(g, binb, node, p)
            uv = GU.accessor(g, binb, p["attributes"]["TEXCOORD_0"]).astype(np.float64)
            # texel centres just inside each corner: position must match the corner within 1 texel
            c = vw.reshape(-1, 3, 3).mean(1).repeat(3, 0)
            uvc = (uv.reshape(-1, 3, 2).mean(1).repeat(3, 0))
            inner = vw + (c - vw) * 0.25
            uvi = uv + (uvc - uv) * 0.25
            px = np.clip((uvi[:, 0] * L["W"]).astype(int), 0, L["W"] - 1)
            py = np.clip((uvi[:, 1] * L["H"]).astype(int), 0, L["H"] - 1)
            err = np.linalg.norm(P[py, px] - inner, axis=1)
            worst = max(worst, float(err.max()))
            assert (np.sum(N[py, px] * nw, 1) > 0.99).all(), "baked normal differs from the mesh normal"
        tol = 1.0 / L["ppm"]
        assert worst < tol, f"position map off by {worst:.4f} m (tolerance {tol:.4f})"
        for suf in ("base", "mr", "nrm"):
            assert os.path.exists(os.path.join(d, f"t_{suf}.png"))
        print(f"bake_textures self-test OK: position map within {worst * 1000:.1f} mm "
              f"(1 texel = {1000 / L['ppm']:.1f} mm), normals match, 3 maps written")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb", nargs="?", help="GLB written by glb_uv.py")
    ap.add_argument("layout", nargs="?", help="layout JSON written by glb_uv.py")
    ap.add_argument("--out", help="output folder for <group>_{base,mr,nrm}.png")
    ap.add_argument("--paint", help="Python file defining paint(group, P, N, mask, info)")
    ap.add_argument("--group", action="append", default=[], help="bake only these groups")
    ap.add_argument("--grid-m", type=float, default=0.25, help="test-pattern grid spacing in metres")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.glb and a.layout and a.out):
        ap.error("need GLB LAYOUT --out DIR (or --self-test)")
    bake(a.glb, a.layout, a.out, load_paint(a.paint) if a.paint else None, a.group, a.grid_m)


if __name__ == "__main__":
    main()
