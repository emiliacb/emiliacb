#!/usr/bin/env python3
"""Video: the moka pot comes apart on the stone worktop (choreography: explode.py).

Two locked-off shots with a cut on the lift: A, close, while the collector unscrews;
B, wide, while everything comes apart.  Why locked-off: on 4 CPU cores a frame gets
~24 samples, and the denoised stone keeps ~10 % grain.  With a fixed camera and the same
seeds in every frame, static pixels render IDENTICALLY frame to frame, so that grain is
frozen into the stone like texture; a moving camera would slide it over the image
("shower door") or make it boil.  No digital zoom either: resampling a slowly moving
crop would make that pixel-sized grain shimmer, and 1440x810 plates cost 27 % more.
The crop machinery stays as the framing check (every part inside a 4.5 % border).

Every plate is an independent path-traced still of the SAME scene: the assembled GLB
(out/moka.glb), each part posed in model space with the ops from explode.py, then the
asset yaw/rest as in the hero.  Lights stay fixed in the world (hero rig, hero azimuth).
Motion blur: 3 sub-renders across a 180-degree shutter, averaged in linear light
(3 x 8 spp = the same samples as one 24 spp render, measured: same noise); up to 8 where
parts move fast, blended in only over the moving parts (see MAX_SUBFRAMES).
Bakelite pass: handle and knob are re-rendered at 192 spp in small off-axis windows and
composited through an emissive mask (frames/ -> frames_bk/, see BK_SPP); the MP4 is
encoded from frames_bk/.

python3 render/make_video.py --still 6.5 --res 1280x720 --spp 24 --tag ld1   # one look
python3 render/make_video.py --animatic       # 480x270 plates, 4 spp, no blur -> out/video
python3 render/make_video.py                  # final -> renders/moka_desarme.mp4
python3 render/make_video.py --qa --res 640x360 --spp 256   # strict stills, 1 per second
"""
import argparse
import csv
import hashlib
import math
import os
import re
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageFilter

from make_hero import CFG, image_axes
from scene import OUT, ROOT, Scene, f, sph, t3

sys.path.insert(0, ROOT)
import explode as X  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.join(OUT, "video")
REF_AZ = CFG["cam_az"]                      # light rig + set orientation (hero azimuth)
MOKA_YAW = REF_AZ + CFG["moka_yaw_rel"]
OUT_RES = (1280, 720)
PLATE_RES = OUT_RES
SUBFRAMES = 3                               # sub-renders per frame (motion blur samples)
SUB_SPP = 8
SHUTTER = 0.5                               # fraction of the frame interval (180 deg)
SEED0 = 42                                  # sub k uses SEED0 + k in EVERY frame -> frozen grain
# where parts move fast (the twist: the handle sweeps ~20 px per frame) 3 samples show as 3
# copies; those frames get up to 8 sub-renders, one per BLUR_STEP px of travel.  Only the
# screen box of the moving parts takes the average of all of them; everywhere else the
# frame keeps the average of the first SUBFRAMES subs (same seeds as every other frame),
# so the static grain does not change when the sample count does.
MAX_SUBFRAMES = 8
BLUR_STEP = 3.0
MASK_GROW, MASK_FEATHER = 16, 16            # px around the moving parts' box

# shots: locked-off cameras (world frame) + digital zoom keys (t, zoom>=1)
SHOTS = [
    dict(name="A", t0=0.0, t1=3.4, cam=dict(az=18.0, el=12.0, dist=0.95, tz=0.082, fov=15.0),
         zoom=[(0.0, 1.0)]),
    # B drops rim_l: from this wider angle it no longer reaches a facet the camera sees
    # (pot within 1-3 % with it off), but the plane of its panel crosses the visible
    # worktop at the light's foot -> a hard-edged wedge of light on the left
    dict(name="B", t0=3.4, t1=X.DURATION, cam=dict(az=30.0, el=10.0, dist=1.55, tz=0.166, fov=15.0),
         zoom=[(3.4, 1.0)], lights_off=("rim_l",)),
]
MARGIN = 0.045                              # min free border around the subject (of frame)

# strict judges visibility only on parts in view in EVERY frame; parts that start inside
# the pot (funnel, gasket, plate, threads, screws, pin) and the handle (it swings behind
# the pot during the twist) are hero(false)
HERO_ALWAYS = {"boiler__alu_cast_satin", "collector__alu_cast_satin", "lid__alu_cast_satin",
               "valve_body", "knob"}
# Shot context (materials.jolt ctx): from 1-1.5 m on a 720p frame the stone's ~4 mm grain
# is far below a pixel, so it is prefiltered to its mean (0.035 * E[noise] = 0.0175)
# instead of being path-traced into sparkle.  The 3-15 cm mottling stays.
SET_CTX = {"stone_honed": {"shader": "w=noise(pos*9+noise(pos*29)*1.7); "
                                     "base=base*(0.8675+0.30*w); rough=rough+0.10*(w-0.5)"}}
# the key grazes the worktop: its spread cone draws a hard-edged pool that the wide
# frame shows; a fully feathered edge keeps the same light on the pot
VIDEO_LIGHT_KW = {"key": {"feather": 1.0}}
# lights only the video has: (az rel. to the hero camera, el, dist, size, ev, temp, target z)
VIDEO_LIGHTS = {}
# a light moved k times farther with a k times bigger panel keeps its angular size and
# direction -> the same reflections on the facets; only its footprint on the table grows
VIDEO_LIGHT_SCALE = {}
LIGHT_EV, LIGHT_KW = {}, {}                 # lookdev overrides (--light, --light-kw)
MOKA_CTX = {}                               # shot material ctx for the pot (--mat lookdev)

# part AABBs in model mm (from `sculta eval out/moka.sculta`), for framing checks
_BBOX_RE = re.compile(r"^- (\w+): .*bbox=\[([-\d.,]+)\]\.\.\[([-\d.,]+)\]")


_BOXES = {}


def part_boxes():
    if not _BOXES:
        for line in open(os.path.join(OUT, "moka.eval.txt")):
            m = _BBOX_RE.match(line)
            if m:
                _BOXES[m.group(1)] = (tuple(map(float, m.group(2).split(","))),
                                      tuple(map(float, m.group(3).split(","))))
    return _BOXES


def part_corners(parts, t):
    """World-space (m) corners of the parts' model AABBs, posed at time t, asset yaw applied."""
    boxes = part_boxes()
    yaw = math.radians(MOKA_YAW)
    cy, sy = math.cos(yaw), math.sin(yaw)
    pts = []
    for part in parts:
        lo, hi = boxes[part]
        ops = X.pose(part, t)
        for cx in (lo[0], hi[0]):
            for cyy in (lo[1], hi[1]):
                for cz in (lo[2], hi[2]):
                    q = apply_ops((cx, cyy, cz), ops) / 1000.0
                    pts.append((q[0] * cy - q[1] * sy, q[0] * sy + q[1] * cy, q[2]))
    return np.array(pts)


# ----------------------------------------------------------------------------- scene

def shot_at(t):
    for s in SHOTS:
        if s["t0"] <= t < s["t1"]:
            return s
    return SHOTS[-1]


def pose_lines(t):
    def lines(objs):
        by_part = {}
        for name, part, _lib in objs:
            by_part.setdefault(part, []).append(name)
        out = ["", f"# --- disassembly pose t={t:.5f} s (explode.py)"]
        for part in X.PARTS:
            ops = X.pose(part, t)
            if not ops:
                continue
            names = by_part[part]
            g = names[0] if len(names) == 1 else f"x_{part}"
            if len(names) > 1:
                out.append(f"{g} = " + " + ".join(names))
            out.append(f"{g} | " + X.fmt_ops(ops, scale=0.001))
        return out
    return lines


def _ev(name, ev):
    return LIGHT_EV.get(name, ev)


def build_scene(t, shot, res, spp, seed, bounces=8):
    c, cam = CFG, shot["cam"]
    sc = Scene("video")
    right, fwd = image_axes(REF_AZ)
    sc.set_piece(os.path.join(OUT, "set_deep.glb"), yaw=REF_AZ, ctx=SET_CTX)
    names = [n for n, _p, _l in moka_objects()]
    hidden = tuple(n for n in names if n not in HERO_ALWAYS)
    sc.asset("moka", os.path.join(OUT, "moka.glb"), yaw=MOKA_YAW, hidden=hidden, pre=pose_lines(t),
             ctx=MOKA_CTX)

    light_c = (0.0, 0.0, 0.11)              # between the assembled and the exploded centre
    sc.add("", "# --- light: the hero rig, fixed in the world at the hero azimuth")
    sc.add(f'env("studio_soft", ev={c["env_ev"]}, rot=0)')
    for name, (l_az, el, dist, size, l_ev, temp) in c["lights"].items():
        if name in shot.get("lights_off", ()):
            continue
        kw = dict(VIDEO_LIGHT_KW.get(name, {}), **LIGHT_KW.get(name, {}))
        k = VIDEO_LIGHT_SCALE.get(name, 1.0)
        sc.area(name, light_c, az=REF_AZ + l_az, el=el, dist=dist * k,
                size=(size[0] * k, size[1] * k), ev=_ev(name, l_ev), temp=temp, **kw)
    for name, (l_az, el, dist, size, l_ev, temp, tz) in VIDEO_LIGHTS.items():
        sc.area(name, (0.0, 0.0, tz), az=REF_AZ + l_az, el=el, dist=dist, size=size,
                ev=_ev(name, l_ev), temp=temp, **LIGHT_KW.get(name, {}))
    cd = c["card"]
    card = (fwd[0] * cd["fwd"], fwd[1] * cd["fwd"], 0.002)
    sc.add(f'area_light("card", size={cd["size"]}, ev={_ev("card", cd["ev"])}, temp={cd["temp"]}, '
           f'pos=({card[0]:.4f}, {card[1]:.4f}, {card[2]}), target=(0, 0, 0.11), spread=120)')
    # warm pool on the counter BEHIND the subject, between the two shot azimuths
    mid_az = 0.5 * (SHOTS[0]["cam"]["az"] + SHOTS[1]["cam"]["az"])
    r_mid, f_mid = image_axes(mid_az)
    pool = (-f_mid[0] * 0.75 + r_mid[0] * 0.10, -f_mid[1] * 0.75 + r_mid[1] * 0.10, 0.05)
    sc.area("bg", pool, az=mid_az - 10, el=35, dist=0.6, size=(0.5, 0.5), ev=_ev("bg", c["bg_ev"]),
            temp=3800, spread=60)

    target = (0.0, 0.0, cam["tz"])
    pos = sph(target, cam["az"], cam["el"], cam["dist"])
    sc.add("", "# --- camera (locked off)",
           f"camera(fov={f(cam['fov'])}, pos={t3(pos)}, target={t3(target)})")
    sc.add(f'render(engine="pt", res=({res[0]}, {res[1]}), spp={spp}, bounces={bounces}, '
           f'tone="agx", denoise="atrous", bloom=0.02, ev={c["ev"]}, dark_field=true, '
           f'seed={seed}, strict=true)')
    return sc


_OBJ_CACHE = {}


def moka_objects():
    if "moka" not in _OBJ_CACHE:
        from prep import prep_glb
        from scene import RENDER_OUT
        os.makedirs(RENDER_OUT, exist_ok=True)
        _OBJ_CACHE["moka"] = prep_glb(os.path.join(OUT, "moka.glb"),
                                      os.path.join(RENDER_OUT, "moka.glb"), "moka")
    return _OBJ_CACHE["moka"]


def run_jolteon(text, png, strict, jolt="video_frame.jolt"):
    jolt = os.path.join(HERE, jolt)                       # imports resolve from render/
    open(jolt, "w").write(text)
    cmd = ["jolteon", "eval", jolt, "--out", png] + ([] if strict else ["--no-strict"])
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def failed_checks(log):
    return sorted(set(re.findall(r"^\s+- (\w+):", log, re.M)))


# ----------------------------------------------------------------------------- framing

def camera_basis(cam, res):
    target = np.array([0.0, 0.0, cam["tz"]])
    pos = np.array(sph(tuple(target), cam["az"], cam["el"], cam["dist"]))
    fw = target - pos
    fw /= np.linalg.norm(fw)
    rt = np.cross(fw, [0.0, 0.0, 1.0])
    rt /= np.linalg.norm(rt)
    up = np.cross(rt, fw)
    return pos, fw, rt, up, math.tan(math.radians(cam["fov"]) / 2), res[0] / res[1]


def project(points, cam, res):
    pos, fw, rt, up, th, aspect = camera_basis(cam, res)
    d = np.asarray(points) - pos
    z = d @ fw
    x = (d @ rt) / (z * th * aspect)
    y = (d @ up) / (z * th)
    return np.stack([(x + 1) / 2 * res[0], (1 - y) / 2 * res[1]], axis=1)


def apply_ops(p, ops):
    p = np.array(p, dtype=float)
    for kind, v in ops:
        if kind == "move":
            p = p + np.array(v)
        else:
            for axis, deg in enumerate(v):
                if abs(deg) < 1e-12:
                    continue
                a = math.radians(deg)
                c, s = math.cos(a), math.sin(a)
                i, j = [(1, 2), (2, 0), (0, 1)][axis]       # right-handed about x, y, z
                pi, pj = p[i] * c - p[j] * s, p[i] * s + p[j] * c
                p[i], p[j] = pi, pj
    return p


def subject_bbox(t, cam, res, boxes):
    """Projected bbox (plate pixels) of every part's AABB corners at time t."""
    uv = project(part_corners(list(boxes), t), cam, res)
    return uv[:, 0].min(), uv[:, 1].min(), uv[:, 0].max(), uv[:, 1].max()


def shutter_times(t, shot, n):
    dt = SHUTTER / X.FPS
    times = [t] if n == 1 else [t + dt * ((k + 0.5) / n - 0.5) for k in range(n)]
    # a sub-sample stays inside its shot (no blur across the cut)
    return [min(max(tt, shot["t0"]), shot["t1"] - 1e-6) for tt in times]


def motion(t, shot, res):
    """(longest screen path of a moving box corner within the shutter, in px; screen box of
    everything that moves) -- None when nothing moves."""
    dt = SHUTTER / X.FPS
    t0, t1 = max(t - dt / 2, shot["t0"]), min(t + dt / 2, shot["t1"] - 1e-6)
    moving = [p for p in part_boxes() if X.pose(p, t0) != X.pose(p, t1)]
    if not moving:
        return 0.0, None
    uv = [project(part_corners(moving, tt), shot["cam"], res) for tt in np.linspace(t0, t1, 9)]
    path = sum(np.linalg.norm(b - a, axis=1) for a, b in zip(uv, uv[1:]))
    allp = np.concatenate(uv)
    return float(path.max()), (allp[:, 0].min(), allp[:, 1].min(), allp[:, 0].max(), allp[:, 1].max())


def n_subframes(t, shot, res):
    blur, _ = motion(t, shot, res)
    return int(min(max(math.ceil(blur / BLUR_STEP), SUBFRAMES), MAX_SUBFRAMES))


def box_mask(box, shape):
    h, w = shape[:2]
    x0, y0, x1, y1 = box
    xs, ys = np.arange(w) + 0.5, np.arange(h) + 0.5
    dx = np.maximum(np.maximum(x0 - MASK_GROW - xs, xs - x1 - MASK_GROW), 0.0)
    dy = np.maximum(np.maximum(y0 - MASK_GROW - ys, ys - y1 - MASK_GROW), 0.0)
    d = np.sqrt(dy[:, None] ** 2 + dx[None, :] ** 2)
    return np.clip(1.0 - d / MASK_FEATHER, 0.0, 1.0)[:, :, None]


def zoom_at(shot, t):
    keys = shot["zoom"]
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, z0), (t1, z1) in zip(keys, keys[1:]):
        if t <= t1:
            return z0 + (z1 - z0) * X.ease((t - t0) / (t1 - t0))
    return keys[-1][1]


def crop_windows(frames, res=PLATE_RES):
    """Per frame crop box in plate pixels: zoom from the shot keys, centre on the subject
    (smoothed over time), clamped inside the plate.  Returns boxes + framing warnings."""
    boxes = part_boxes()
    W, H = res
    aspect = OUT_RES[0] / OUT_RES[1]
    out, warn = {}, []
    for shot in SHOTS:
        fr = [(i, t) for i, t in frames if shot_at(t) is shot]
        if not fr:
            continue
        bb = np.array([subject_bbox(t, shot["cam"], res, boxes) for _i, t in fr])
        cx = (bb[:, 0] + bb[:, 2]) / 2
        cyv = (bb[:, 1] + bb[:, 3]) / 2
        k = np.exp(-0.5 * (np.arange(-24, 25) / 8.0) ** 2)
        k /= k.sum()

        def smooth(v):
            return np.convolve(np.pad(v, 24, mode="edge"), k, mode="valid")
        cx, cyv = smooth(cx), smooth(cyv)
        for n, (i, t) in enumerate(fr):
            z = zoom_at(shot, t)
            h = H / z
            w = h * aspect
            x0 = min(max(cx[n] - w / 2, 0.0), W - w)
            y0 = min(max(cyv[n] - h / 2, 0.0), H - h)
            out[i] = (x0, y0, x0 + w, y0 + h)
            m = MARGIN * h
            b = bb[n]
            if b[0] < x0 + m or b[2] > x0 + w - m or b[1] < y0 + m or b[3] > y0 + h - m:
                warn.append(f"f{i:04d} t={t:.2f} shot {shot['name']}: subject {b.round(0)} "
                            f"outside crop {np.round(out[i], 0)} - margin")
    return out, warn


# ----------------------------------------------------------------------------- plates

def lin(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def srgb(a):
    a = np.clip(a, 0.0, 1.0)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055)


def strip_comments(text):
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))


def plate_jobs(t, res, sub, spp):
    """(scene text per sub-render, screen box for the all-subs average or None)."""
    s = shot_at(t)
    n = 1 if sub == 1 else max(sub, n_subframes(t, s, res))
    texts = [build_scene(tt, s, res, spp, SEED0 + k).text()
             for k, tt in enumerate(shutter_times(t, s, n))]
    box = motion(t, s, res)[1] if n > sub else None
    return texts, box


def render_plate(texts, plates_dir, frame, box=None, base=SUBFRAMES):
    tag = "" if box is None else f"\nmask {np.round(box, 1).tolist()} {MASK_GROW} {MASK_FEATHER} {base}"
    key = hashlib.sha1(("\n".join(strip_comments(x) for x in texts) + tag).encode()).hexdigest()[:16]
    png = os.path.join(plates_dir, f"{key}.png")
    if os.path.exists(png):
        return png, key, "cached", 0.0, []
    t0 = time.time()
    acc, acc_base, bad = None, None, []
    tmp = os.path.join(plates_dir, "_sub.png")
    for k, text in enumerate(texts):
        rc, log = run_jolteon(text, tmp, strict=False)
        if rc != 0 or not os.path.exists(tmp):
            raise SystemExit(f"jolteon failed on frame {frame} sub {k}:\n{log[-3000:]}")
        bad += [c for c in failed_checks(log) if c != "NOISE_OK"]   # 8 spp: noisy by design
        a = lin(np.asarray(Image.open(tmp).convert("RGB"), dtype=np.float64) / 255.0)
        acc = a if acc is None else acc + a
        if k == base - 1:
            acc_base = acc.copy()
        os.remove(tmp)
    img = acc / len(texts)
    if box is not None:      # all subs inside the moving parts' box, the usual subs elsewhere
        m = box_mask(box, img.shape)
        img = m * img + (1.0 - m) * (acc_base / base)
    Image.fromarray((srgb(img) * 255.0 + 0.5).astype(np.uint8)).save(png)
    return png, key, "rendered", time.time() - t0, sorted(set(bad))


def finish_frame(plate_png, box, dst):
    im = Image.open(plate_png).convert("RGB")
    if im.size == OUT_RES and tuple(round(v) for v in box) == (0, 0) + OUT_RES:
        im.save(dst)                       # locked off: the plate is the frame
    else:
        im.resize(OUT_RES, Image.LANCZOS, box=box).save(dst)


# ----------------------------------------------------------------------------- bakelite pass

# The handle and knob (black phenolic, semi-gloss) get most of their light by reflecting the
# bright aluminium beside them: glossy-to-glossy paths a path tracer finds rarely.  At the
# frames' 24 spp the denoised bakelite is salt-and-pepper (seed-to-seed correlation of its
# grain 0.13: sampling noise, not texture; a rougher bakelite did not help).  So every frame
# re-renders only small windows around those two parts at BK_SPP, split over the frame's own
# shutter times, plus an emissive mask of their exact pixels, and composites the windows over
# the frame through that mask: the rest of the frame keeps its frozen grain.  A window is the
# same camera made off-axis: vertical fov scaled to the window height, shift = offset of the
# window centre in window widths / heights (measured on mask renders: pixel-exact).
BK_PARTS = ("handle", "knob")
BK_GROUP = "g_moka_phenolic_black"          # their material group in the scene text
BK_SPP = 192                                # per frame, like the hero
BK_MARGIN = 10                              # px around the parts' projected boxes
BK_SEED0 = 1000
# the pass imports its own copies of the render GLBs: it can run beside the frame render,
# whose scene builds rewrite out/render/*.glb
BK_RENDER = os.path.join(OUT, "render_bk")
_BK_GLBS = (("set_deep.glb", "set"), ("moka.glb", "moka"))


def bk_windows(times, shot, res):
    boxes = []
    for part in BK_PARTS:
        uv = np.concatenate([project(part_corners([part], tt), shot["cam"], res) for tt in times])
        x0 = int(math.floor(uv[:, 0].min())) - BK_MARGIN
        y0 = int(math.floor(uv[:, 1].min())) - BK_MARGIN
        x1 = int(math.ceil(uv[:, 0].max())) + BK_MARGIN
        y1 = int(math.ceil(uv[:, 1].max())) + BK_MARGIN
        if x1 <= 0 or y1 <= 0 or x0 >= res[0] or y0 >= res[1]:
            continue
        g = max(0, 32 - (x1 - x0))                 # jolteon renders at least 32 x 32
        x0, x1 = x0 - g // 2, x1 + g - g // 2
        g = max(0, 32 - (y1 - y0))
        y0, y1 = y0 - g // 2, y1 + g - g // 2
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, res[0]), min(y1, res[1])
        boxes.append((x0, y0, x1, y1))
    if len(boxes) == 2:
        a, b = boxes
        if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
            boxes = [(min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))]
    return boxes


def window_text(text, box, res):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    out = []
    for line in text.splitlines():
        if line.startswith("camera("):
            # camera(fov=) is clamped to >= 5 deg (jolteon-dsl), a window needs less: give
            # lens= instead (36 mm sensor; camera() runs at the default square resolution,
            # so its fov_x = fov_y = 2 atan(18 / lens), unclamped)
            m = re.match(r"camera\(fov=([\d.]+), (.*)$", line)
            half = math.tan(math.radians(float(m.group(1))) / 2) * h / res[1]
            line = (f"camera(lens={18.0 / half:.6f}, shift=({(cx - res[0] / 2) / w:.6f}, "
                    f"{(res[1] / 2 - cy) / h:.6f}), {m.group(2)}")
        elif line.startswith("render("):
            line = re.sub(r"res=\(\d+, \d+\)", f"res=({w}, {h})", line)
            line = line.replace("strict=true", "strict=false")
        out.append(line)
    return "\n".join(out) + "\n"


def mask_text(wtext):
    """The window scene with every surface black and the bakelite emitting 1.0: its exact
    coverage, occlusion by the other parts included."""
    out = []
    for line in wtext.splitlines():
        if line.startswith(("env(", "area_light(")):
            continue
        if line.startswith("render("):
            out += ['env("studio_soft", ev=-30, rot=0)',
                    'set | mat("bk_m0", base=(0, 0, 0), metallic=0, rough=1)',
                    'moka | mat("bk_m1", base=(0, 0, 0), metallic=0, rough=1)',
                    f'{BK_GROUP} | mat("bk_m2", base=(0, 0, 0), metallic=0, rough=1, '
                    'emission=1, emission_color=(1, 1, 1))']
            line = re.sub(r"spp=\d+", "spp=4", line)
            line = re.sub(r"bounces=\d+", "bounces=1", line)
            line = re.sub(r"(?<![\w])ev=-?[\d.]+", "ev=0", line)
            line = (line.replace('tone="agx"', 'tone="standard"')
                    .replace('denoise="atrous"', 'denoise="off"').replace("bloom=0.02", "bloom=0"))
        out.append(line)
    return "\n".join(out) + "\n"


def bk_weight(cov):
    """Composite weight: the coverage grown by a pixel, softened, full inside."""
    im = Image.fromarray((np.clip(cov, 0, 1) * 255 + 0.5).astype(np.uint8))
    im = im.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    return np.clip(2.0 * np.asarray(im, dtype=np.float64) / 255.0, 0.0, 1.0)[:, :, None]


def bk_frame(i, t, src_png, dst_png, bk_dir, res=PLATE_RES):
    """Composite the bakelite windows of frame i over src_png -> dst_png.
    Returns (window count, rendered windows, seconds)."""
    s = shot_at(t)
    n = max(SUBFRAMES, n_subframes(t, s, res))
    times = shutter_times(t, s, n)
    spp = int(math.ceil(BK_SPP / n))
    texts = [build_scene(tt, s, res, spp, BK_SEED0 + k).text() for k, tt in enumerate(times)]
    img = lin(np.asarray(Image.open(src_png).convert("RGB"), dtype=np.float64) / 255.0)
    t0, rendered = time.time(), 0
    boxes = bk_windows(times, s, res)
    for box in boxes:
        wt = [window_text(x, box, res).replace('import("../out/render/', 'import("../out/render_bk/')
              for x in texts]
        key = hashlib.sha1("\n".join(strip_comments(x) for x in wt).encode()).hexdigest()[:16]
        p_png, m_png = os.path.join(bk_dir, f"{key}.png"), os.path.join(bk_dir, f"{key}_mask.png")
        if not (os.path.exists(p_png) and os.path.exists(m_png)):
            rendered += 1
            acc_p = acc_m = 0.0
            for k, x in enumerate(wt):
                for txt, tmp, jolt in ((x, "_p.png", "video_bk.jolt"),
                                       (mask_text(x), "_m.png", "video_bk_mask.jolt")):
                    tmp = os.path.join(bk_dir, tmp)
                    rc, log = run_jolteon(txt, tmp, strict=False, jolt=jolt)
                    if rc != 0 or not os.path.exists(tmp):
                        raise SystemExit(f"jolteon failed on bakelite window {box} of frame {i} "
                                         f"sub {k}:\n{log[-3000:]}")
                a_p = lin(np.asarray(Image.open(os.path.join(bk_dir, "_p.png")).convert("RGB"),
                                     dtype=np.float64) / 255.0)
                a_m = lin(np.asarray(Image.open(os.path.join(bk_dir, "_m.png")).convert("L"),
                                     dtype=np.float64) / 255.0)
                acc_p, acc_m = acc_p + a_p, acc_m + a_m
            Image.fromarray((srgb(acc_p / len(wt)) * 255.0 + 0.5).astype(np.uint8)).save(p_png)
            Image.fromarray((np.clip(acc_m / len(wt), 0, 1) * 255.0 + 0.5).astype(np.uint8)).save(m_png)
        p = lin(np.asarray(Image.open(p_png).convert("RGB"), dtype=np.float64) / 255.0)
        w = bk_weight(np.asarray(Image.open(m_png), dtype=np.float64) / 255.0)
        x0, y0, x1, y1 = box
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1.0 - w) + p * w
    Image.fromarray((srgb(img) * 255.0 + 0.5).astype(np.uint8)).save(dst_png)
    return len(boxes), rendered, time.time() - t0


def bk_pass(frames, frames_dir, kind_dir, sel=None):
    """Bakelite pass over every rendered frame not yet composited (resumable)."""
    bk_dir, out_dir = os.path.join(kind_dir, "bk"), os.path.join(kind_dir, "frames_bk")
    os.makedirs(bk_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(BK_RENDER, exist_ok=True)
    from prep import prep_glb
    for glb, asset in _BK_GLBS:
        prep_glb(os.path.join(OUT, glb), os.path.join(BK_RENDER, glb), asset)
    for i, t in (sel or frames):
        src, dst = os.path.join(frames_dir, f"f{i:04d}.png"), os.path.join(out_dir, f"f{i:04d}.png")
        if os.path.exists(dst) or not os.path.exists(src):
            continue
        nw, nr, dt = bk_frame(i, t, src, dst, bk_dir)
        print(f"bk f{i:04d} t={t:.3f} windows={nw} rendered={nr} {dt:.0f}s", flush=True)
    return out_dir


FADE_IN, FADE_OUT = 0.4, 0.6                # s, from/to black, applied in the encode only


def encode(frames_dir, out, fades=True):
    vf = (["-vf", f"fade=t=in:st=0:d={FADE_IN},"
                  f"fade=t=out:st={X.DURATION - FADE_OUT:.3f}:d={FADE_OUT}"] if fades else [])
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(X.FPS),
           "-i", os.path.join(frames_dir, "f%04d.png")] + vf + [
           "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-tune", "film",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    print("->", out)


def contact_sheet(frames_dir, out, every=12, cols=5):
    pngs = sorted(p for p in os.listdir(frames_dir) if p.endswith(".png"))[::every]
    ims = [Image.open(os.path.join(frames_dir, p)).convert("RGB") for p in pngs]
    w, h = ims[0].size
    tw, th = w // 3, h // 3
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (255, 255, 255))
    for n, im in enumerate(ims):
        sheet.paste(im.resize((tw, th), Image.LANCZOS), ((n % cols) * tw, (n // cols) * th))
    sheet.save(out)
    print("->", out)


# ----------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--still", type=float, default=None, help="one lookdev render at time t (s)")
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--spp", type=int, default=24)
    ap.add_argument("--tag", default="")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--animatic", action="store_true", help="480x270 plates, 4 spp, no blur")
    ap.add_argument("--qa", action="store_true", help="strict single renders, one per second")
    ap.add_argument("--frames", default="", help="a:b frame range to render")
    ap.add_argument("--encode-only", action="store_true")
    ap.add_argument("--bakelite", action="store_true",
                    help="only the bakelite pass over the frames rendered so far, then encode")
    ap.add_argument("--framing", action="store_true", help="only check the crop windows")
    ap.add_argument("--light", action="append", default=[], help="NAME=EV lookdev override")
    ap.add_argument("--light-kw", action="append", default=[], help="NAME:key=value override")
    ap.add_argument("--light-scale", action="append", default=[], help="NAME=k: dist and size x k")
    ap.add_argument("--mat", action="append", default=[], help="lookdev: LIBMAT:key=value")
    ap.add_argument("--add-light", action="append", default=[],
                    help="lookdev: NAME=az,el,dist,w,h,ev,temp,target_z (az rel. to hero camera)")
    a = ap.parse_args()
    for kv in a.light:
        k, v = kv.split("=")
        LIGHT_EV[k] = float(v)
    for kv in a.light_kw:
        k, rest = kv.split(":", 1)
        kk, v = rest.split("=")
        LIGHT_KW.setdefault(k, {})[kk] = float(v)
    for kv in a.mat:
        k, rest = kv.split(":", 1)
        kk, v = rest.split("=")
        MOKA_CTX.setdefault(k, {})[kk] = float(v)
    for kv in a.light_scale:
        k, v = kv.split("=")
        VIDEO_LIGHT_SCALE[k] = float(v)
    for kv in a.add_light:
        k, v = kv.split("=")
        az, el, dist, w, h, ev, temp, tz = (float(x) for x in v.split(","))
        VIDEO_LIGHTS[k] = (az, el, dist, (w, h), ev, temp, tz)

    if a.still is not None:
        w, h = (int(v) for v in a.res.split("x"))
        name = f"video_t{a.still:05.2f}" + (f"_{a.tag}" if a.tag else "")
        png = os.path.join(OUT, "lookdev", name + ".png")
        os.makedirs(os.path.dirname(png), exist_ok=True)
        text = build_scene(a.still, shot_at(a.still), (w, h), a.spp, a.seed).text()
        t0 = time.time()
        rc, log = run_jolteon(text, png, strict=False, jolt=f"video_ld_{a.tag or 'still'}.jolt")
        open(png[:-4] + ".log", "w").write(log)
        print(log.splitlines()[0] if log else "", f"({time.time() - t0:.0f} s)")
        print(next((l for l in log.splitlines() if l.startswith("photo:")), ""))
        print("->", png if rc == 0 else f"FAILED rc={rc}\n{log[-2000:]}")
        return

    frames = X.frames()
    if a.qa:   # strict single stills, one per second, at --res / --spp (e.g. 640x360 256)
        w, h = (int(v) for v in a.res.split("x"))
        for sec in range(int(X.DURATION) + 1):
            t = min(float(sec), X.DURATION - 1e-6)
            png = os.path.join(VIDEO, "qa", f"qa_t{sec:02d}.png")
            os.makedirs(os.path.dirname(png), exist_ok=True)
            text = build_scene(t, shot_at(t), (w, h), a.spp, SEED0).text()
            rc, log = run_jolteon(text, png, strict=True, jolt="video_qa.jolt")
            open(png[:-4] + ".log", "w").write(log)
            verdict = "PASS" if rc == 0 else "FAIL " + ",".join(failed_checks(log))
            print(f"qa t={t:.0f}s shot {shot_at(t)['name']}: {verdict} | {log.splitlines()[0][:70]}",
                  flush=True)
        return

    kind = "animatic" if a.animatic else "final"
    res = (480, 270) if a.animatic else PLATE_RES
    sub, spp = (1, 4) if a.animatic else (SUBFRAMES, SUB_SPP)
    windows, warn = crop_windows(frames, res)
    for w_ in warn[:40]:
        print("!! framing:", w_)
    if a.framing:
        print(f"framing: {len(warn)} frames violate the {MARGIN:.1%} margin")
        return
    plates_dir = os.path.join(VIDEO, kind, "plates")
    frames_dir = os.path.join(VIDEO, kind, "frames")
    os.makedirs(plates_dir, exist_ok=True)
    os.makedirs(frames_dir, exist_ok=True)
    report = os.path.join(VIDEO, kind, "frames.csv")
    sel = frames
    if a.frames:
        lo, hi = (int(v) for v in a.frames.split(":"))
        sel = [fr for fr in frames if lo <= fr[0] < hi]
    if not (a.encode_only or a.bakelite):
        new = not os.path.exists(report)
        with open(report, "a", newline="") as fh:
            wr = csv.writer(fh)
            if new:
                wr.writerow(["frame", "t", "shot", "subs", "plate", "status", "seconds",
                             "checks_failed"])
            for i, t in sel:
                dst = os.path.join(frames_dir, f"f{i:04d}.png")
                if os.path.exists(dst):
                    continue
                texts, box = plate_jobs(t, res, sub, spp)
                png, key, status, dt, bad = render_plate(texts, plates_dir, i, box, sub)
                finish_frame(png, windows[i], dst)
                wr.writerow([i, f"{t:.4f}", shot_at(t)["name"], len(texts), key, status,
                             f"{dt:.1f}", " ".join(bad)])
                fh.flush()
                print(f"f{i:04d} t={t:.3f} {shot_at(t)['name']} x{len(texts)} {status} {dt:.0f}s"
                      + (f" CHECKS FAILED: {bad}" if bad else ""), flush=True)
    src_dir = frames_dir
    if kind == "final":                    # the bakelite pass, then encode its frames
        if not a.encode_only:
            bk_pass(frames, frames_dir, os.path.join(VIDEO, kind), sel if a.frames else None)
        src_dir = os.path.join(VIDEO, kind, "frames_bk")
    done = sorted(p for p in os.listdir(src_dir) if p.endswith(".png")) if os.path.isdir(src_dir) else []
    if len(done) == len(frames):
        out = (os.path.join(ROOT, "renders", "moka_desarme.mp4") if kind == "final"
               else os.path.join(VIDEO, "animatic.mp4"))
        encode(src_dir, out, fades=(kind == "final"))
        contact_sheet(src_dir, os.path.join(VIDEO, f"{kind}_sheet.png"))
    else:
        print(f"{len(done)}/{len(frames)} frames done in {src_dir}; encode when complete")


if __name__ == "__main__":
    main()
