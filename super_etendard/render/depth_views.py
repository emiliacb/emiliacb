#!/usr/bin/env python3
"""Depth renders of the critical parts (matching-reference-photos 4d), model only.

For every critical part (refs/FEATURES.md, "Critical parts"), a body-frame box selects the
part's surface (the intake is cut into the fuselage, so parts are boxes, not GLB nodes):
  * 3 close views chosen to show its form (looking into it, along it, across it), rendered
    with Jolteon --exr (planar Z + Cryptomatte) on the level GLB (body frame);
  * every sweep view (render/sweep_XX.jolt, posed GLB) where the part has >= 400 visible px.
From Z it makes, per view: shaded relief (normals from depth gradients, raking light), a
normal map (normal -> colour) and iso-depth contours over the render.

Outputs: out/match/depth/<part>/<view>.png (render | relief | normals | contours) and
out/match/depth/<part>_sheet.png (close views + sweep views), plus depth/index.json.

usage: depth_views.py [PART ...] [--no-sweep]
"""
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import params as P  # noqa: E402
from exr_read import read_exr, crypto_ids  # noqa: E402

JOLT = os.path.expanduser(os.environ.get("STACK_BIN", "~/src")) + "/jolteon/target/release/jolteon"
OUT = os.path.join(ROOT, "out", "match", "depth")
F = P.FRL
RES = (960, 640)
FILL = 0.80

# body-frame boxes (x aft of the radome tip, y starboard, z absolute) and the 3 close views
# (az: 0 = camera behind, 90 = starboard, 180 = ahead, 270 = port; el up from the horizon)
PARTS = {
    "c1_radome_nose": dict(box=((0.0, -0.62, F - 0.62), (2.1, 0.62, F + 0.62)),
                           views=(("into_front", 188, 6), ("across_side", 270, 0), ("along_above", 235, 48))),
    "c2_intake_port": dict(box=((2.9, -1.05, F - 0.55), (5.6, -0.25, F + 0.72)),
                           views=(("into_mouth", 205, 2), ("along_side_fwd", 335, 8), ("across_side", 270, 0))),
    "c3_canopy": dict(box=((1.6, -0.62, F + 0.15), (5.4, 0.62, F + 1.25)),
                      views=(("across_side", 270, 4), ("along_front", 182, 14), ("into_above", 235, 42))),
    "c4_fin_tip": dict(box=((8.6, -0.45, F + 0.25), (14.6, 0.45, 4.40)),
                       views=(("across_side", 270, 0), ("along_rear", 2, 6), ("into_above", 300, 32))),
    "c5_wingroot_trunk_port": dict(box=((4.3, -3.1, F - 0.85), (10.8, -0.35, F + 0.65)),
                                   views=(("into_above", 245, 38), ("along_front", 182, 4), ("across_below", 270, -32))),
    "c6_dogtooth_fold_port": dict(box=((7.0, -4.95, F - 0.75), (12.2, -2.5, F + 0.35)),
                                  views=(("into_front", 200, 18), ("across_above", 270, 62), ("along_front", 180, 0))),
    "c7_tailplane_acorn": dict(box=((10.8, -2.15, F - 0.05), (14.6, 2.15, F + 1.25)),
                               views=(("into_rear34", 300, 14), ("along_rear", 2, 4), ("across_side", 270, 0))),
    "c8_jetpipe_rear": dict(box=((11.8, -0.7, F - 0.8), (14.6, 0.7, F + 0.55)),
                            views=(("into_rear", 330, 4), ("along_rear", 0, 0), ("across_side", 270, 0))),
    "c9_nose_gear": dict(box=((2.2, -0.45, 0.0), (3.7, 0.45, F - 0.25)),
                         views=(("into_front34", 220, 0), ("across_side", 270, 0), ("along_front", 180, 0))),
    "c10_tank_pylon_port": dict(box=((5.3, -2.95, F - 1.05), (10.4, -2.05, F + 0.05)),
                                views=(("into_front34", 212, -10), ("across_side", 270, 0), ("along_front", 180, 0))),
}


def basis(yaw, pitch):
    y, p = math.radians(yaw), math.radians(pitch)
    f = np.array([math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)])
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    return f, r, np.cross(r, f)


def cam_from(pos, tgt):
    d = np.asarray(tgt, float) - np.asarray(pos, float)
    yaw = math.degrees(math.atan2(d[1], d[0]))
    pitch = math.degrees(math.atan2(d[2], math.hypot(d[0], d[1])))
    return yaw, pitch


def box_corners(box):
    (x0, y0, z0), (x1, y1, z1) = box
    return np.array([(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)


def lens_for(pos, tgt, pts, aspect):
    """lens (36 mm sensor, vertical) so that the projected points fill FILL of the frame."""
    yaw, pitch = cam_from(pos, tgt)
    f, r, u = basis(yaw, pitch)
    d = pts - pos
    zf = d @ f
    tu, tv = np.abs((d @ r) / zf).max(), np.abs((d @ u) / zf).max()
    tan_half_v = max(tv, tu / aspect) / FILL
    return 18.0 / tan_half_v


def render(name, glb, pos, tgt, lens, res, ev=0.6):
    scene = os.path.join(OUT, "_jolt", f"{name}.jolt")
    os.makedirs(os.path.dirname(scene), exist_ok=True)
    rel = os.path.relpath(os.path.join(ROOT, "out", glb) if not os.path.isabs(glb) else glb, os.path.dirname(scene))
    open(scene, "w").write(
        f'import("{rel}", as="se")\nrig = env("studio_soft", ev={ev})\n'
        f"camera(lens={lens:.4f}, pos=({pos[0]:.4f}, {pos[1]:.4f}, {pos[2]:.4f}), target=({tgt[0]:.4f}, {tgt[1]:.4f}, {tgt[2]:.4f}))\n"
        f'render(engine="fast", res=({res[0]}, {res[1]}), spp=16, tone="agx", ev=0.4, transparent=false)\n')
    png = scene.replace(".jolt", ".png")
    exr = scene.replace(".jolt", ".exr")
    subprocess.run([JOLT, "eval", scene, "--no-strict", "--out", png, "--exr", exr], cwd=os.path.dirname(scene),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    ch, meta = read_exr(exr)
    ids, names = crypto_ids(ch, meta)
    img = Image.open(png).convert("RGB")
    os.remove(exr)
    os.remove(png)
    return img, ch["Z"].astype(np.float64), ids


def points(pos, tgt, lens, Z):
    W, H = Z.shape[1], Z.shape[0]
    yaw, pitch = cam_from(pos, tgt)
    f, r, u = basis(yaw, pitch)
    Fp = (H / 2) * lens / 18.0
    vv, uu = np.mgrid[0:H, 0:W].astype(np.float64)
    dx = (uu + 0.5 - W / 2) / Fp
    dy = -(vv + 0.5 - H / 2) / Fp
    return np.asarray(pos)[None, None, :] + Z[..., None] * (f + dx[..., None] * r + dy[..., None] * u), Fp


def to_body_arr(Pw):
    a = math.radians(P.PITCH)
    ca, sa = math.cos(a), math.sin(a)
    dx, dz = Pw[..., 0] - P.MAIN_X, Pw[..., 2] - P.MAIN_R
    return np.stack([P.MAIN_X + dx * ca - dz * sa, Pw[..., 1], P.MAIN_R + dx * sa + dz * ca], -1)


def in_box(Pb, box):
    (x0, y0, z0), (x1, y1, z1) = box
    return ((Pb[..., 0] >= x0) & (Pb[..., 0] <= x1) & (Pb[..., 1] >= y0) & (Pb[..., 1] <= y1)
            & (Pb[..., 2] >= z0) & (Pb[..., 2] <= z1))


def normals_from(Pc):
    """unit normals (camera-facing) from the 3D point image."""
    n = np.cross(np.gradient(Pc, axis=1), np.gradient(Pc, axis=0))
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-12
    return n


def three_images(img, Z, ids, Pc, mask, view_dir, cam_r, cam_u):
    """relief, normal map and contours for the masked part."""
    H, W = Z.shape
    obj = (ids >= 0) & np.isfinite(Z) & (Z > 0) & (Z < 1e6)
    Zs = np.where(obj, Z, np.nan)
    n = normals_from(Pc)
    n[~np.isfinite(n)] = 0
    flip = (n @ view_dir) > 0
    n[flip] *= -1
    # light from above the camera and a little to the left (raking across the part from
    # above, never from behind it)
    L = -view_dir * 0.80 + cam_u * 0.60
    L /= np.linalg.norm(L)
    s = np.clip(n @ L, 0, 1) ** 0.9
    rel = np.where(obj, 0.10 + 0.9 * s, 1.0)
    rel = np.where(obj & ~mask, 0.55 + 0.35 * rel, rel)          # context dimmed
    relief = Image.fromarray((np.stack([rel] * 3, -1) * 255).astype(np.uint8))
    # normal map in camera axes (x right, y up, z toward the camera)
    nc = np.stack([n @ cam_r, n @ cam_u, -(n @ view_dir)], -1)
    nm = np.where(obj[..., None], (nc * 0.5 + 0.5), 1.0)
    nm = np.where((obj & ~mask)[..., None], 0.6 + 0.4 * nm, nm)
    normal = Image.fromarray((nm * 255).astype(np.uint8))
    # iso-depth contours on the part only
    zm = Zs[mask]
    if zm.size < 50:
        return relief, normal, img.copy(), None
    lo, hi = np.nanpercentile(zm, [1, 99])
    step = max(0.01, round((hi - lo) / 25, 3))
    band = np.floor((np.nan_to_num(Zs, nan=hi + 10) - lo) / step)
    gy, gx = np.gradient(band)
    edge = ((np.abs(gx) + np.abs(gy)) > 0) & mask & (np.abs(gx) + np.abs(gy) < 3)
    base = np.asarray(img.convert("L"), float) * 0.55 + 60
    c = np.stack([base] * 3, -1)
    c[edge] = [255, 210, 0]
    out = Image.fromarray(np.clip(c, 0, 255).astype(np.uint8))
    return relief, normal, out, step


def panel(name, img, rel, nor, con, step, label):
    W, H = img.size
    sh = Image.new("RGB", (W * 4, H + 22), "white")
    for i, t in enumerate((img, rel, nor, con)):
        sh.paste(t, (i * W, 22))
    d = ImageDraw.Draw(sh)
    d.text((6, 5), f"{label} | render", fill=(0, 0, 0))
    d.text((W + 6, 5), "shaded relief from Z (light from just above the camera; context dimmed)", fill=(0, 0, 0))
    d.text((2 * W + 6, 5), "normal map from Z (camera axes: R=x right, G=y up, B=toward camera)", fill=(0, 0, 0))
    d.text((3 * W + 6, 5), f"iso-depth contours every {step * 100:.1f} cm (part only)" if step else "part not visible",
           fill=(0, 0, 0))
    return sh


def bbox_of(mask, pad=0.12):
    ys, xs = np.nonzero(mask)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    w, h = x1 - x0, y1 - y0
    return (int(max(0, x0 - pad * w)), int(max(0, y0 - pad * h)), int(min(mask.shape[1], x1 + pad * w + 1)),
            int(min(mask.shape[0], y1 + pad * h + 1)))


def close_views(key, spec, index):
    box = spec["box"]
    C = box_corners(box)
    tgt = C.mean(0)
    rows = []
    for vname, az, el in spec["views"]:
        a, e = math.radians(az), math.radians(el)
        dvec = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
        dist = 25.0
        pos = tgt + dvec * dist
        lens = lens_for(pos, tgt, C, RES[0] / RES[1])
        img, Z, ids = render(f"{key}_{vname}", "match/level_split.glb", pos, tgt, lens, RES)
        Pc, _ = points(pos, tgt, lens, Z)
        mask = in_box(Pc, box) & (ids >= 0)
        yaw, pitch = cam_from(pos, tgt)
        f, r, u = basis(yaw, pitch)
        rel, nor, con, step = three_images(img, Z, ids, Pc, mask, f, r, u)
        sh = panel(vname, img, rel, nor, con, step, f"{key} close view '{vname}' az {az} el {el}, level GLB")
        p = os.path.join(OUT, key, f"close_{vname}.png")
        sh.save(p)
        rows.append(dict(view=vname, az=az, el=el, lens=round(lens, 2), file=os.path.relpath(p, ROOT),
                         part_px=int(mask.sum()), contour_step_m=step))
    index[key]["close"] = rows


def sweep_views(key, spec, index, sweep_cache):
    rows = []
    tiles = []
    for name, (img, Z, ids, pos, tgt, lens) in sweep_cache.items():
        Pc, _ = points(pos, tgt, lens, Z)
        mask = in_box(to_body_arr(Pc), spec["box"]) & (ids >= 0)
        if mask.sum() < 400:
            continue
        yaw, pitch = cam_from(pos, tgt)
        f, r, u = basis(yaw, pitch)
        rel, nor, con, step = three_images(img, Z, ids, Pc, mask, f, r, u)
        bx = bbox_of(mask)
        crop = [t.crop(bx) for t in (img, rel, nor, con)]
        tiles.append((name, crop, step))
        rows.append(dict(view=name, part_px=int(mask.sum()), contour_step_m=step))
    index[key]["sweep"] = rows
    if not tiles:
        return
    th = 150
    row_imgs = []
    for name, crop, step in tiles:
        k = th / crop[0].height
        cw = max(1, int(crop[0].width * k))
        r_ = Image.new("RGB", (cw * 4 + 150, th), "white")
        for i, t in enumerate(crop):
            r_.paste(t.resize((cw, th), Image.LANCZOS), (150 + i * cw, 0))
        ImageDraw.Draw(r_).text((4, 4), f"{name}\ncontours {step * 100:.1f} cm" if step else name, fill=(0, 0, 0))
        row_imgs.append(r_)
    Wm = max(r.width for r in row_imgs)
    sh = Image.new("RGB", (Wm, sum(r.height + 4 for r in row_imgs) + 22), "white")
    ImageDraw.Draw(sh).text((6, 5), f"{key}: every sweep view where the part is seen (posed GLB) - render | relief | normals | contours",
                            fill=(0, 0, 0))
    y = 22
    for r in row_imgs:
        sh.paste(r, (0, y))
        y += r.height + 4
    p = os.path.join(OUT, key, "sweep_views.png")
    sh.save(p)
    index[key]["sweep_sheet"] = os.path.relpath(p, ROOT)


def load_sweep():
    meta = json.load(open(os.path.join(HERE, "match_meta.json")))["sweep"]
    cache = {}
    for s in meta:
        txt = open(os.path.join(HERE, s["name"] + ".jolt")).read()
        import re
        m = re.search(r"camera\(lens=([\d.]+), pos=\(([^)]*)\), target=\(([^)]*)\)", txt)
        lens = float(m.group(1))
        pos = np.array([float(v) for v in m.group(2).split(",")])
        tgt = np.array([float(v) for v in m.group(3).split(",")])
        img, Z, ids = render(s["name"], "super_etendard_split.glb", pos, tgt, lens, (720, 480))
        cache[s["name"]] = (img, Z, ids, pos, tgt, lens)
    return cache


def main():
    keys = [a for a in sys.argv[1:] if not a.startswith("--")] or list(PARTS)
    os.makedirs(OUT, exist_ok=True)
    ip = os.path.join(OUT, "index.json")
    index = json.load(open(ip)) if os.path.exists(ip) else {}
    cache = None if "--no-sweep" in sys.argv else load_sweep()
    for k in keys:
        os.makedirs(os.path.join(OUT, k), exist_ok=True)
        index[k] = dict(box=PARTS[k]["box"])
        close_views(k, PARTS[k], index)
        if cache:
            sweep_views(k, PARTS[k], index, cache)
        print(k, [r["part_px"] for r in index[k]["close"]], len(index[k].get("sweep", [])), "sweep views", flush=True)
    json.dump(index, open(ip, "w"), indent=1)


if __name__ == "__main__":
    main()
