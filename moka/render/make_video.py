#!/usr/bin/env python3
"""Video: the moka pot comes apart on the stone worktop (choreography: explode.py).

Six shots (SHOTS), each a locked-off camera seen through a virtual camera that zooms and
reframes inside it (`view` keys): O, low hero of the assembled pot, slow push-in; A, 3/4 from
above while the collector starts unscrewing, push-in toward the thread; T, macro at the joint:
the boiler's thread comes out from under the skirt, the collector lifts out of frame, the
valve starts turning, the funnel rises; B, wide 3/4 while the stack opens; U, the upper half
from the handle side (hinge pin, screws, lid, handle, knob), pulling back as they rise; W,
wide from the handle side, the last parts, then a slow push-in over the final hold.
Why locked-off cameras: on 4 CPU cores a frame gets ~24 samples, and the denoised stone keeps
~10 % grain.  With a fixed camera and the same seeds in every frame, static pixels render
IDENTICALLY frame to frame, so that grain is frozen into the stone like texture; a camera that
travels (dolly, orbit: parallax) would slide it over the image ("shower door") or make it boil
unless every frame got several times the samples.  A zoom or a reframe from a fixed position
has no parallax: it is a crop of the fixed camera's frame.  So the final renders each shot's
source frame (fixed camera, its largest zoom x the output size) and crops it per frame (VIEW:
pending until the animatic is approved -- main() refuses finals until then); the grain then
moves with the surfaces, as texture does.  The animatic renders the virtual camera directly
(window_text: lens + shift, the same framing to the pixel, depth of field included).
framing() checks every frame: the shot's `keep` parts inside the frame with a 4.5 % border.

Every plate is an independent path-traced still of the SAME scene: the assembled GLB
(out/moka.glb), each part posed in model space with the ops from explode.py, then the
asset yaw/rest as in the hero.  Lights stay fixed in the world (hero rig, hero azimuth).
Motion blur: 3 full-frame sub-renders spread over a 180-degree shutter (1/6, 1/2, 5/6),
averaged in linear light (3 x 8 spp = the same samples as one 24 spp render, measured: same
noise), seeds 42-44 in EVERY frame.  Where parts move faster than BLUR_STEP px per sample
(the 4-turn twist: the handle sweeps ~30 px per shutter), the motion pass renders N
sub-frames (one per BLUR_STEP px, up to MAX_SUBFRAMES) only in a window around the moving
parts, plus an emissive coverage mask of those parts at each sub-time, and puts their
average over the plate only where the moving parts pass: static pixels keep the plate's
frozen grain whatever N is (see MOTION PASS).
Bakelite pass: handle and knob are re-rendered at 192 spp in small off-axis windows and
composited through an emissive mask (frames/ -> frames_bk/, see BK_SPP); the MP4 is
encoded from frames_bk/.

Resumable and parallel: a frame is done when its PNG exists and its .key sidecar matches
the hash of the scenes it is made of (so a choreography change re-renders exactly the frames
it touches); PNGs are written to a temp name and renamed; plates, motion windows and
bakelite windows are cached by scene hash.  --stride k:n splits the frames over n workers.

python3 render/make_video.py --still 6.5 --res 1280x720 --spp 24 --tag ld1   # one look
python3 render/make_video.py --animatic       # 480x270, 4 spp, <= 6 blur samples -> out/video
python3 render/make_video.py                  # final -> renders/moka_desarme.mp4
python3 render/make_video.py --stride 0:2 & python3 render/make_video.py --stride 1:2
python3 render/make_video.py --qa --res 640x360 --spp 256   # strict stills, 1 per second
python3 render/make_video.py --threads        # turns vs travel to free / lead, per part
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
SUBFRAMES = 3                               # full-frame sub-renders per frame (blur samples)
SUB_SPP = 8
SHUTTER = 0.5                               # fraction of the frame interval (180 deg)
SEED0 = 42                                  # sub k uses SEED0 + k in EVERY frame -> frozen grain
# MOTION PASS: where a moving part travels more than BLUR_STEP px between blur samples, 3
# samples show as 3 copies.  Those frames get N = travel / BLUR_STEP sub-frames (<= MAX) as
# windows around the moving parts' screen box (+ MW_MARGIN, so the denoiser's border never
# reaches the composited pixels), each with an emissive coverage mask of the moving parts.
# The windows' average replaces the plate only where some moving part passes during the
# shutter (union of the masks, grown 1 px): everywhere else the frame is the plate, so static
# grain stays frozen whatever N is.  Windows cost their area, not the frame's (measured:
# 640x360 at 8 spp = 4.1 s vs 17 s for 1280x720; fixed cost per render ~0.25 s).
MAX_SUBFRAMES = 16
BLUR_STEP = 3.0
MW_MARGIN = 48
MW_SEED0 = 2000
# ACTION WINDOW: outside the box where anything moves in a shot (+ ACTION_MARGIN for its
# shadows and bounces) the picture is the same in every frame of that shot, measured on the
# previous version's frames: outside the moving parts' boxes nothing changed by more than
# isolated 1-2 level flips of the grain.  So the frame is a static plate of the shot (full
# frame, rendered once) with that fixed window re-rendered per frame over it (the same camera
# made off-axis, as the bakelite pass): ~40 % of the pixels, and the grain outside stays
# exactly frozen.  The window enters the plate on a SEAM_W ramp that starts SEAM_IN px inside
# its edges (clear of the denoiser's border); edges on the frame border need no ramp.
ACTION_MARGIN = 96
SEAM_IN, SEAM_W = 40, 8

# SHOTS: each a locked-off camera (world frame; target = (tx, ty, tz)) seen through a
# virtual camera: `view` keys (t, zoom >= 1, cx, cy) frame part of the shot's source frame
# (zoom 1 = all of it; cx, cy = the frame centre, 0..1 across / down the source), interpolated
# by `ease` ("linear", "in": from rest, "inout").  Zoom and reframing from a fixed camera
# position are exactly what a zoom lens and a shift do (no parallax), so the final renders the
# shot's source frame once per frame, grain frozen as before, and crops it (see VIEW).
# `keep`: parts that must stay inside the frame (default all; the macro and the upper-half
# shot frame part of the pot on purpose).  Lights stay fixed in the world; `lights_off` drops
# a light that misbehaves from that angle.
UPPER = ("collector", "lid", "knob", "knob_screw", "handle", "handle_screw", "hinge_pin")
SHOTS = [
    # O: low hero from the spout side, the assembled pot; slow push-in (the 2 s start hold)
    dict(name="O", t0=0.0, t1=2.0, cam=dict(az=55.0, el=2.0, dist=1.1, tz=0.078, fov=12.0),
         view=[(0.0, 1.0, 0.5, 0.5), (2.0, 1.15, 0.5, 0.5)], ease="in"),
    # A: 3/4 from above, the twist's first 2 turns; push-in toward the thread
    dict(name="A", t0=2.0, t1=4.6, cam=dict(az=18.0, el=12.0, dist=0.95, tz=0.082, fov=15.0),
         view=[(2.0, 1.0, 0.5, 0.5), (4.6, 1.18, 0.5, 0.53)]),
    # T: macro at the joint, low: the boiler thread comes out from under the skirt (last 2
    # turns), the collector lifts out of frame, the valve starts turning, the funnel rises
    dict(name="T", t0=4.6, t1=8.4, cam=dict(az=-20.0, el=4.0, dist=0.45, tz=0.054, fov=9.0,
                                            fstop=16.0, focus=0.415),
         view=[(4.6, 1.0, 0.5, 0.5), (8.4, 1.08, 0.5, 0.55)], keep=("valve_body",)),
    # B: wide 3/4 (the previous wide shot): the stack opens -- funnel, gasket, filter plate.
    # It drops rim_l: from this angle it no longer reaches a facet the camera sees (pot within
    # 1-3 % with it off), but the plane of its panel crosses the visible worktop at the
    # light's foot -> a hard-edged wedge of light on the left
    dict(name="B", t0=8.4, t1=10.4, cam=dict(az=30.0, el=10.0, dist=1.55, tz=0.166, fov=15.0),
         view=[(8.4, 1.12, 0.501, 0.562), (10.4, 1.18, 0.501, 0.562)], lights_off=("rim_l",)),
    # U: the upper half from the handle side: hinge pin, handle screw, lid, handle, knob;
    # pulls back as the lid and knob rise
    dict(name="U", t0=10.4, t1=12.2, cam=dict(az=-65.0, el=16.0, dist=1.15, tz=0.262, fov=9.0,
                                              tx=-0.03),
         view=[(10.4, 1.12, 0.533, 0.56), (12.2, 1.06, 0.533, 0.50)], keep=UPPER),
    # W: wide from the handle side: the last parts come off; in the final hold, slow push-in
    dict(name="W", t0=12.2, t1=X.DURATION, cam=dict(az=-35.0, el=12.0, dist=2.0, tz=0.17, fov=15.0,
                                                    tx=-0.045),
         view=[(13.0, 1.18, 0.503, 0.50), (X.DURATION, 1.30, 0.503, 0.50)], ease="in"),
]
BG_AZ = 24.0                                # warm background pool: placed for the hero side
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
# temp files and generated .jolt names of this worker (two workers must not share them)
WORKER = ""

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
    """World-space (m) corners of the parts' model AABBs, posed at time t, asset yaw applied.
    Invisible turning of round fasteners about their own axis is left out (X.pose spin=False):
    it moves the corners of their boxes, not a pixel of the parts."""
    boxes = part_boxes()
    yaw = math.radians(MOKA_YAW)
    cy, sy = math.cos(yaw), math.sin(yaw)
    pts = []
    for part in parts:
        lo, hi = boxes[part]
        ops = X.pose(part, t, spin=False)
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
    mid_az = BG_AZ
    r_mid, f_mid = image_axes(mid_az)
    pool = (-f_mid[0] * 0.75 + r_mid[0] * 0.10, -f_mid[1] * 0.75 + r_mid[1] * 0.10, 0.05)
    sc.area("bg", pool, az=mid_az - 10, el=35, dist=0.6, size=(0.5, 0.5), ev=_ev("bg", c["bg_ev"]),
            temp=3800, spread=60)

    target = cam_target(cam)
    pos = sph(target, cam["az"], cam["el"], cam["dist"])
    dof = ""
    if cam.get("fstop"):                    # focus: distance from the camera (m)
        dof = f", fstop={f(cam['fstop'])}, focus={f(cam.get('focus', cam['dist']))}"
    sc.add("", "# --- camera (locked off)",
           f"camera(fov={f(cam['fov'])}, pos={t3(pos)}, target={t3(target)}{dof})")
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


def jolt_name(base):
    """This worker's own copy of a generated scene file (imports resolve from render/)."""
    stem, ext = os.path.splitext(base)
    return f"{stem}{WORKER}{ext}"


def run_jolteon(text, png, strict, jolt="video_frame.jolt"):
    jolt = os.path.join(HERE, jolt_name(jolt))
    open(jolt, "w").write(text)
    cmd = ["jolteon", "eval", jolt, "--out", png] + ([] if strict else ["--no-strict"])
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def failed_checks(log):
    return sorted(set(re.findall(r"^\s+- (\w+):", log, re.M)))


def save_png(arr_or_im, path):
    """Write to a temp name, then rename: a killed render never leaves a truncated PNG."""
    tmp = f"{path}.{os.getpid()}.tmp.png"
    im = arr_or_im if isinstance(arr_or_im, Image.Image) else Image.fromarray(arr_or_im)
    im.save(tmp)
    os.replace(tmp, path)


def write_key(path, key):
    tmp = f"{path}.{os.getpid()}.tmp"
    open(tmp, "w").write(key + "\n")
    os.replace(tmp, path)


def done(png, key):
    k = png + ".key"
    return os.path.exists(png) and os.path.exists(k) and open(k).read().strip() == key


# ----------------------------------------------------------------------------- framing

def cam_target(cam):
    return (cam.get("tx", 0.0), cam.get("ty", 0.0), cam["tz"])


def camera_basis(cam, res):
    target = np.array(cam_target(cam))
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


def moving_parts(t, shot):
    """Parts whose (visible) pose changes during the shutter around t."""
    dt = SHUTTER / X.FPS
    t0, t1 = max(t - dt / 2, shot["t0"]), min(t + dt / 2, shot["t1"] - 1e-6)
    return [p for p in part_boxes() if X.pose(p, t0, spin=False) != X.pose(p, t1, spin=False)], t0, t1


def motion(t, shot, res):
    """(longest screen path of a moving box corner within the shutter, in px; screen box of
    everything that moves) -- None when nothing moves.  A part that stays out of the frame for
    the whole shutter is left out (the macro: the collector lifting far above it)."""
    moving, t0, t1 = moving_parts(t, shot)
    paths, pts = [], []
    for part in moving:
        uv = [project(part_corners([part], tt), shot["cam"], res) for tt in np.linspace(t0, t1, 9)]
        allp = np.concatenate(uv)
        if (allp[:, 0].max() < 0 or allp[:, 0].min() > res[0] or allp[:, 1].max() < 0
                or allp[:, 1].min() > res[1]):
            continue
        paths.append(float(sum(np.linalg.norm(b - a, axis=1) for a, b in zip(uv, uv[1:])).max()))
        pts.append(allp)
    if not pts:
        return 0.0, None
    allp = np.concatenate(pts)
    return max(paths), (allp[:, 0].min(), allp[:, 1].min(), allp[:, 0].max(), allp[:, 1].max())


def n_subframes(t, shot, res):
    blur, _ = motion(t, shot, res)
    return int(min(max(math.ceil(blur / BLUR_STEP), SUBFRAMES), MAX_SUBFRAMES))


ANIM_SPP = 4                                # animatic: 480x270, pt, 4 spp per sample
ANIM_BLUR_STEP, ANIM_MAX_SUB = 4.0, 6       # ... and a few shutter samples where things move


def animatic_jobs(t, res):
    """Scene texts of an animatic frame: the shot's virtual camera rendered directly at res,
    with up to ANIM_MAX_SUB shutter samples where parts move fast, so a fast turn reads as
    blur (as in the final) and not as strobing when the motion is judged."""
    s = shot_at(t)
    box = view_box(s, t, OUT_RES)
    blur = motion(t, s, OUT_RES)[0] * res[0] / (box[2] - box[0])     # in animatic pixels
    n = int(min(max(math.ceil(blur / ANIM_BLUR_STEP), 1), ANIM_MAX_SUB))
    return [window_text(build_scene(tt, s, OUT_RES, ANIM_SPP, SEED0 + k).text(), box, OUT_RES,
                        out=res) for k, tt in enumerate(shutter_times(t, s, n))]


def view_at(shot, t):
    """(zoom, cx, cy) of the shot's virtual camera at time t (see SHOTS)."""
    keys = shot["view"]
    if t <= keys[0][0]:
        return keys[0][1:]
    for k0, k1 in zip(keys, keys[1:]):
        if t <= k1[0]:
            u = (t - k0[0]) / (k1[0] - k0[0])
            mode = shot.get("ease", "linear")
            u = X.ease(u) if mode == "inout" else u * u if mode == "in" else u
            return tuple(a + (b - a) * u for a, b in zip(k0[1:], k1[1:]))
    return keys[-1][1:]


def view_box(shot, t, res):
    """The virtual camera's frame in source pixels (floats): zoom and centre from the view
    keys, kept inside the source frame."""
    z, cx, cy = view_at(shot, t)
    W, H = res
    w, h = W / z, H / z
    x0 = min(max(cx * W - w / 2, 0.0), W - w)
    y0 = min(max(cy * H - h / 2, 0.0), H - h)
    return x0, y0, x0 + w, y0 + h


def framing(frames, res=OUT_RES):
    """Every kept part inside the virtual camera's frame with a MARGIN border, per frame."""
    warn = []
    for i, t in frames:
        s = shot_at(t)
        x0, y0, x1, y1 = view_box(s, t, res)
        b = subject_bbox(t, s["cam"], res, s.get("keep") or part_boxes())
        m = MARGIN * (y1 - y0)
        if b[0] < x0 + m or b[2] > x1 - m or b[1] < y0 + m or b[3] > y1 - m:
            warn.append(f"f{i:04d} t={t:.2f} shot {s['name']}: kept parts {np.round(b, 0)} "
                        f"outside the frame {np.round((x0, y0, x1, y1), 0)} - margin")
    return warn


# ----------------------------------------------------------------------------- plates

def lin(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def srgb(a):
    a = np.clip(a, 0.0, 1.0)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055)


def to8(a):
    return (srgb(a) * 255.0 + 0.5).astype(np.uint8)


def read_lin(png, mode="RGB"):
    return lin(np.asarray(Image.open(png).convert(mode), dtype=np.float64) / 255.0)


def strip_comments(text):
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))


def text_key(texts, extra=""):
    return hashlib.sha1(("\n".join(strip_comments(x) for x in texts) + extra).encode()).hexdigest()[:16]


def plate_jobs(t, res, sub, spp, win=None):
    """Scene text per sub-render: `sub` samples spread over the shutter, seeds SEED0 + k (the
    same in every frame); full frame, or only the window `win` (plate pixels)."""
    s = shot_at(t)
    texts = [build_scene(tt, s, res, spp, SEED0 + k).text()
             for k, tt in enumerate(shutter_times(t, s, sub))]
    return texts if win is None else [window_text(x, win, res) for x in texts]


_ACTION = {}


def action_window(shot, res):
    """Fixed per shot: the union of the moving parts' screen boxes over every frame of the
    shot, grown by ACTION_MARGIN, in plate pixels."""
    k = (shot["name"], res)
    if k not in _ACTION:
        boxes = [motion(t, shot, res)[1] for _i, t in X.frames() if shot_at(t) is shot]
        boxes = [b for b in boxes if b is not None]
        x0 = max(int(math.floor(min(b[0] for b in boxes))) - ACTION_MARGIN, 0)
        y0 = max(int(math.floor(min(b[1] for b in boxes))) - ACTION_MARGIN, 0)
        x1 = min(int(math.ceil(max(b[2] for b in boxes))) + ACTION_MARGIN, res[0])
        y1 = min(int(math.ceil(max(b[3] for b in boxes))) + ACTION_MARGIN, res[1])
        _ACTION[k] = (x0, y0, x1, y1)
    return _ACTION[k]


def rest_time(shot):
    """The shot's static plate is rendered at its held pose: the start for A, the end for B."""
    return shot["t0"] if shot["t0"] < 1e-9 else shot["t1"] - 1e-6


def seam_weight(win, res):
    """(h, w, 1) weight of the action window over the plate: 1 inside, a smooth SEAM_W ramp
    starting SEAM_IN px in from each edge that is not on the frame border."""
    x0, y0, x1, y1 = win

    def ramp(n, lo_free, hi_free):
        d = np.arange(n, dtype=np.float64)
        u = np.ones(n)
        if not lo_free:
            u = np.minimum(u, np.clip((d + 0.5 - SEAM_IN) / SEAM_W, 0, 1))
        if not hi_free:
            u = np.minimum(u, np.clip((n - d - 0.5 - SEAM_IN) / SEAM_W, 0, 1))
        return u * u * (3 - 2 * u)
    wx = ramp(x1 - x0, x0 == 0, x1 == res[0])
    wy = ramp(y1 - y0, y0 == 0, y1 == res[1])
    return (wy[:, None] * wx[None, :])[:, :, None]


def render_plate(texts, plates_dir, frame):
    key = text_key(texts)
    png = os.path.join(plates_dir, f"{key}.png")
    if os.path.exists(png):
        return png, key, "cached", 0.0, []
    t0 = time.time()
    acc, bad = None, []
    tmp = os.path.join(plates_dir, f"_sub{WORKER}.png")
    for k, text in enumerate(texts):
        rc, log = run_jolteon(text, tmp, strict=False)
        if rc != 0 or not os.path.exists(tmp):
            raise SystemExit(f"jolteon failed on frame {frame} sub {k}:\n{log[-3000:]}")
        bad += [c for c in failed_checks(log) if c != "NOISE_OK"]   # 8 spp: noisy by design
        a = read_lin(tmp)
        acc = a if acc is None else acc + a
        os.remove(tmp)
    save_png(to8(acc / len(texts)), png)
    return png, key, "rendered", time.time() - t0, sorted(set(bad))


# ----------------------------------------------------------------------------- motion pass

def mw_window(box, res):
    x0, y0, x1, y1 = box
    x0 = max(int(math.floor(x0)) - MW_MARGIN, 0)
    y0 = max(int(math.floor(y0)) - MW_MARGIN, 0)
    x1 = min(int(math.ceil(x1)) + MW_MARGIN, res[0])
    y1 = min(int(math.ceil(y1)) + MW_MARGIN, res[1])
    return x0, y0, max(x1, x0 + 32), max(y1, y0 + 32)


def mw_jobs(t, res):
    """None, or (window, [(beauty text, coverage-mask text) per sub-time]) for frame time t."""
    s = shot_at(t)
    n = n_subframes(t, s, res)
    if n <= SUBFRAMES:
        return None
    _blur, box = motion(t, s, res)
    win = mw_window(box, res)
    moving, _t0, _t1 = moving_parts(t, s)
    movers = [name for name, part, _l in moka_objects() if part in moving]
    jobs = []
    for k, tt in enumerate(shutter_times(t, s, n)):
        wt = window_text(build_scene(tt, s, res, SUB_SPP, MW_SEED0 + k).text(), win, res)
        jobs.append((wt, mask_text(wt, "mw_movers", "mw_movers = " + " + ".join(movers))))
    return win, jobs


def render_motion(win, jobs, mw_dir, frame):
    """Average of the window sub-frames + union of the moving parts' coverage (cached)."""
    key = text_key([x for pair in jobs for x in pair], f"\nwin {win}")
    p_png, c_png = os.path.join(mw_dir, f"{key}.png"), os.path.join(mw_dir, f"{key}_cov.png")
    if os.path.exists(p_png) and os.path.exists(c_png):
        return p_png, c_png, key, 0.0
    t0 = time.time()
    acc, cov = 0.0, 0.0
    for k, (wt, mt) in enumerate(jobs):
        for txt, tmp, jolt in ((wt, f"_p{WORKER}.png", "video_mw.jolt"),
                               (mt, f"_m{WORKER}.png", "video_mw_mask.jolt")):
            rc, log = run_jolteon(txt, os.path.join(mw_dir, tmp), strict=False, jolt=jolt)
            if rc != 0 or not os.path.exists(os.path.join(mw_dir, tmp)):
                raise SystemExit(f"jolteon failed on motion window {win} of frame {frame} "
                                 f"sub {k}:\n{log[-3000:]}")
        acc = acc + read_lin(os.path.join(mw_dir, f"_p{WORKER}.png"))
        m = np.asarray(Image.open(os.path.join(mw_dir, f"_m{WORKER}.png")).convert("L"),
                       dtype=np.float64) / 255.0
        cov = np.maximum(cov, m)
    save_png(to8(acc / len(jobs)), p_png)
    save_png((np.clip(cov, 0, 1) * 255.0 + 0.5).astype(np.uint8), c_png)
    return p_png, c_png, key, time.time() - t0


def mw_weight(cov):
    """Composite weight of the motion windows: wherever a moving part passes during the
    shutter (coverage union), grown 1 px and softened 1 px."""
    im = Image.fromarray((np.clip(cov, 0, 1) * 255 + 0.5).astype(np.uint8))
    im = im.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    return np.clip(2.0 * np.asarray(im, dtype=np.float64) / 255.0, 0.0, 1.0)[:, :, None]


def finish_frame(plate_png, dst, action=None, mw=None):
    """Plate (+ the shot's action window over it, + motion windows composited through the
    coverage weight) -> frame."""
    if action is None and mw is None:      # locked off: the plate is the frame
        save_png(Image.open(plate_png).convert("RGB"), dst)
        return
    img = read_lin(plate_png)
    if action is not None:
        win, a_png = action
        x0, y0, x1, y1 = win
        w = seam_weight(win, (img.shape[1], img.shape[0]))
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1.0 - w) + read_lin(a_png) * w
    if mw is not None:
        win, p_png, c_png = mw
        x0, y0, x1, y1 = win
        w = mw_weight(np.asarray(Image.open(c_png), dtype=np.float64) / 255.0)
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1.0 - w) + read_lin(p_png) * w
    save_png(to8(img), dst)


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


def window_text(text, box, res, out=None):
    """The scene's camera made off-axis to see only `box` (pixels of the `res` frame, may be
    fractional), rendered at `out` (default: the box's own size, 1:1).  Pixel-exact for the
    bakelite / motion / action windows; with `out` it is the virtual camera of a shot."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    ow, oh = out or (int(round(w)), int(round(h)))
    lines = []
    for line in text.splitlines():
        if line.startswith("camera("):
            # camera(fov=) is clamped to >= 5 deg (jolteon-dsl), a window needs less: give
            # lens= instead (36 mm sensor; camera() runs at the default square resolution,
            # so its fov_x = fov_y = 2 atan(18 / lens), unclamped)
            m = re.match(r"camera\(fov=([\d.]+), (.*)$", line)
            full = math.tan(math.radians(float(m.group(1))) / 2)
            half = full * h / res[1]
            rest = m.group(2)
            fs = re.search(r"fstop=([\d.]+)", rest)
            if fs:      # aperture = focal length / fstop: keep the shot's aperture (same blur)
                rest = rest.replace(fs.group(0), f"fstop={float(fs.group(1)) * full / half:.6f}")
            line = (f"camera(lens={18.0 / half:.6f}, shift=({(cx - res[0] / 2) / w:.6f}, "
                    f"{(res[1] / 2 - cy) / h:.6f}), {rest}")
        elif line.startswith("render("):
            line = re.sub(r"res=\(\d+, \d+\)", f"res=({ow}, {oh})", line)
            line = line.replace("strict=true", "strict=false")
        lines.append(line)
    return "\n".join(lines) + "\n"


def mask_text(wtext, group=BK_GROUP, group_def=None):
    """The window scene with every surface black and `group` emitting 1.0: its exact
    coverage, occlusion by the other parts included."""
    out = []
    for line in wtext.splitlines():
        if line.startswith(("env(", "area_light(")):
            continue
        if line.startswith("render("):
            out += ['env("studio_soft", ev=-30, rot=0)',
                    'set | mat("bk_m0", base=(0, 0, 0), metallic=0, rough=1)',
                    'moka | mat("bk_m1", base=(0, 0, 0), metallic=0, rough=1)']
            if group_def:
                out.append(group_def)
            out.append(f'{group} | mat("bk_m2", base=(0, 0, 0), metallic=0, rough=1, '
                       'emission=1, emission_color=(1, 1, 1))')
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


def bk_jobs(t, res=PLATE_RES):
    """[(window box, [window scene text per sub-time])] of frame time t."""
    s = shot_at(t)
    n = max(SUBFRAMES, n_subframes(t, s, res))
    times = shutter_times(t, s, n)
    spp = int(math.ceil(BK_SPP / n))
    texts = [build_scene(tt, s, res, spp, BK_SEED0 + k).text() for k, tt in enumerate(times)]
    return [(box, [window_text(x, box, res).replace('import("../out/render/', 'import("../out/render_bk/')
                   for x in texts]) for box in bk_windows(times, s, res)]


def bk_frame(i, jobs, src_png, dst_png, bk_dir):
    """Composite the bakelite windows of frame i over src_png -> dst_png.
    Returns (window count, rendered windows, seconds)."""
    img = read_lin(src_png)
    t0, rendered = time.time(), 0
    for box, wt in jobs:
        key = text_key(wt)
        p_png, m_png = os.path.join(bk_dir, f"{key}.png"), os.path.join(bk_dir, f"{key}_mask.png")
        if not (os.path.exists(p_png) and os.path.exists(m_png)):
            rendered += 1
            acc_p = acc_m = 0.0
            for k, x in enumerate(wt):
                for txt, tmp, jolt in ((x, f"_p{WORKER}.png", "video_bk.jolt"),
                                       (mask_text(x), f"_m{WORKER}.png", "video_bk_mask.jolt")):
                    tmp = os.path.join(bk_dir, tmp)
                    rc, log = run_jolteon(txt, tmp, strict=False, jolt=jolt)
                    if rc != 0 or not os.path.exists(tmp):
                        raise SystemExit(f"jolteon failed on bakelite window {box} of frame {i} "
                                         f"sub {k}:\n{log[-3000:]}")
                acc_p = acc_p + read_lin(os.path.join(bk_dir, f"_p{WORKER}.png"))
                acc_m = acc_m + read_lin(os.path.join(bk_dir, f"_m{WORKER}.png"), "L")
            save_png(to8(acc_p / len(wt)), p_png)
            save_png((np.clip(acc_m / len(wt), 0, 1) * 255.0 + 0.5).astype(np.uint8), m_png)
        p = read_lin(p_png)
        w = bk_weight(np.asarray(Image.open(m_png), dtype=np.float64) / 255.0)
        x0, y0, x1, y1 = box
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1.0 - w) + p * w
    save_png(to8(img), dst_png)
    return len(jobs), rendered, time.time() - t0


def bk_prep():
    os.makedirs(BK_RENDER, exist_ok=True)
    from prep import prep_glb
    for glb, asset in _BK_GLBS:
        prep_glb(os.path.join(OUT, glb), os.path.join(BK_RENDER, glb), asset)


FADE_IN, FADE_OUT = 0.4, 0.6                # s, from/to black, applied in the encode only


def encode(frames_dir, out, fades=True):
    vf = (["-vf", f"fade=t=in:st=0:d={FADE_IN},"
                  f"fade=t=out:st={X.DURATION - FADE_OUT:.3f}:d={FADE_OUT}"] if fades else [])
    tmp = out[:-4] + f".{os.getpid()}.tmp.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(X.FPS),
           "-i", os.path.join(frames_dir, "f%04d.png")] + vf + [
           "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "16", "-tune", "film",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp]
    subprocess.run(cmd, check=True)
    os.replace(tmp, out)
    print("->", out)


def _thumbs(frames_dir, picks, cols, tw):
    """Sheet of labelled thumbnails: picks = [(frame index, label)]."""
    from PIL import ImageDraw
    ims = []
    for i, label in picks:
        im = Image.open(os.path.join(frames_dir, f"f{i:04d}.png")).convert("RGB")
        th = round(tw * im.size[1] / im.size[0])
        im = im.resize((tw, th), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, tw, 13), fill=(0, 0, 0))
        d.text((4, 1), label, fill=(255, 230, 120))
        ims.append(im)
    th = ims[0].size[1]
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + 4) + 4, rows * (th + 4) + 4), (40, 40, 40))
    for n, im in enumerate(ims):
        sheet.paste(im, (4 + (n % cols) * (tw + 4), 4 + (n // cols) * (th + 4)))
    return sheet


def contact_sheet(frames_dir, out, every=12, cols=6, tw=320):
    """Every `every`-th frame, labelled frame / time / shot / zoom."""
    picks = []
    for i, t in X.frames()[::every]:
        s = shot_at(t)
        picks.append((i, f"f{i:04d} {t:5.2f}s {s['name']} x{view_at(s, t)[0]:.2f}"))
    save_png(_thumbs(frames_dir, picks, cols, tw), out)
    print("->", out)


def shots_sheet(frames_dir, out, cols=4, tw=400):
    """One row per shot: its first frame, two in between, its last -- the camera moves."""
    picks, fr = [], X.frames()
    for s in SHOTS:
        idx = [i for i, t in fr if shot_at(t) is s]
        for i in (idx[0], idx[len(idx) // 3], idx[2 * len(idx) // 3], idx[-1]):
            t = fr[i][1]
            picks.append((i, f"{s['name']}  f{i:04d}  {t:5.2f}s  zoom {view_at(s, t)[0]:.2f}"))
    save_png(_thumbs(frames_dir, picks, cols, tw), out)
    print("->", out)


# ----------------------------------------------------------------------------- checks

def threads_check(res=PLATE_RES):
    """Motion against the mechanism, from the frame times the video actually has."""
    print("threaded parts, first/last frame of the helix phase (explode.thread_report):")
    for name, part, first, last, a0, a1, z0, z1, lead, free, step, period in X.thread_report():
        turns = (a1 - a0) / 360.0
        ok = abs(turns - free / lead) < 1e-6 and abs((z1 - z0) - free) < 1e-6
        vis = (f"peak {step:.1f} deg/frame ({step / period:.2f} of its {period:.0f} deg symmetry)"
               if period else "round part: its turning cannot be seen")
        print(f"  {part:13s} f{first[0]:04d}..f{last[0]:04d}: {a0:7.1f} -> {a1:7.1f} deg, "
              f"{z0:5.2f} -> {z1:5.2f} mm: {turns:.3f} turns, travel to free / lead = "
              f"{free:.3f}/{lead} = {free / lead:.3f} -> {'OK' if ok else 'MISMATCH'}; {vis}")
    fr = X.frames()
    ns = [(i, t, n_subframes(t, shot_at(t), res)) for i, t in fr]
    print("blur samples per frame: max", max(n for _i, _t, n in ns),
          "| frames over", SUBFRAMES, ":", sum(1 for *_x, n in ns if n > SUBFRAMES))


# ----------------------------------------------------------------------------- main

def main():
    global WORKER
    ap = argparse.ArgumentParser()
    ap.add_argument("--still", type=float, default=None, help="one lookdev render at time t (s)")
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--spp", type=int, default=24)
    ap.add_argument("--tag", default="")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--animatic", action="store_true", help="480x270 plates, 4 spp, no blur")
    ap.add_argument("--qa", action="store_true", help="strict single renders, one per second")
    ap.add_argument("--frames", default="", help="a:b frame range to render")
    ap.add_argument("--stride", default="", help="k:n -> only frames with index %% n == k")
    ap.add_argument("--encode-only", action="store_true")
    ap.add_argument("--bakelite", action="store_true",
                    help="only the bakelite pass over the frames rendered so far, then encode")
    ap.add_argument("--framing", action="store_true", help="only check the crop windows")
    ap.add_argument("--threads", action="store_true", help="only the thread / blur check")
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
    if a.stride:
        WORKER = ".w" + a.stride.split(":")[0]

    if a.threads:
        threads_check()
        return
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
    sub, spp = (1, ANIM_SPP) if a.animatic else (SUBFRAMES, SUB_SPP)
    warn = framing(frames)
    for w_ in warn[:40]:
        print("!! framing:", w_)
    if a.framing:
        print(f"framing: {len(warn)} frames violate the {MARGIN:.1%} margin")
        return
    if kind == "final" and not a.encode_only:
        raise SystemExit("final: the shots' virtual camera (view keys) is not applied to the "
                         "final frames yet -- render the animatic, get it approved, then add VIEW")
    kind_dir = os.path.join(VIDEO, kind)
    plates_dir, frames_dir = os.path.join(kind_dir, "plates"), os.path.join(kind_dir, "frames")
    mw_dir, bk_dir = os.path.join(kind_dir, "mw"), os.path.join(kind_dir, "bk")
    bkf_dir = os.path.join(kind_dir, "frames_bk")
    for d in (plates_dir, frames_dir, mw_dir, bk_dir, bkf_dir):
        os.makedirs(d, exist_ok=True)
    sel = frames
    if a.frames:
        lo, hi = (int(v) for v in a.frames.split(":"))
        sel = [fr for fr in sel if lo <= fr[0] < hi]
    if a.stride:
        k, n = (int(v) for v in a.stride.split(":"))
        sel = [fr for fr in sel if fr[0] % n == k]

    def frame_jobs(t):
        """(rest plate texts or None, frame texts, action window or None, motion jobs or None,
        frame key).  Animatic: full-frame plates, nothing else."""
        if a.animatic:
            texts = animatic_jobs(t, res)
            return None, texts, None, None, text_key(texts)
        s = shot_at(t)
        win = action_window(s, res)
        rest = plate_jobs(rest_time(s), res, sub, spp)
        texts = plate_jobs(t, res, sub, spp, win)
        mw = mw_jobs(t, res)
        key = text_key(rest + texts, f"\naction {win} seam {SEAM_IN} {SEAM_W}"
                       + ("" if mw is None else text_key([x for p in mw[1] for x in p], f"{mw[0]}")))
        return rest, texts, win, mw, key

    report = os.path.join(kind_dir, f"frames{WORKER}.csv")       # one per worker (--stride)
    if not (a.encode_only or a.bakelite):
        new = not os.path.exists(report)
        with open(report, "a", newline="") as fh:
            wr = csv.writer(fh)
            if new:
                wr.writerow(["frame", "t", "shot", "subs", "plate", "status", "seconds",
                             "checks_failed", "mw_subs", "mw_seconds", "frame_key"])
            for i, t in sel:
                dst = os.path.join(frames_dir, f"f{i:04d}.png")
                rest, texts, win, mw, key = frame_jobs(t)
                if done(dst, key):
                    continue
                png, pkey, status, dt, bad = render_plate(texts, plates_dir, i)
                if rest is not None:            # window renders: VIS_OK / CLIP judge only
                    bad = [c for c in bad if c not in ("VIS_OK", "CLIP")]   # what is inside them
                    r_png, _rkey, rstatus, rdt, rbad = render_plate(rest, plates_dir, i)
                    bad += [f"rest:{c}" for c in rbad]
                    dt += rdt
                mw_info, mdt = None, 0.0
                if mw is not None:
                    p_png, c_png, _mkey, mdt = render_motion(mw[0], mw[1], mw_dir, i)
                    mw_info = (mw[0], p_png, c_png)
                if rest is None:
                    finish_frame(png, dst, None, mw_info)
                else:
                    finish_frame(r_png, dst, (win, png), mw_info)
                write_key(dst + ".key", key)
                wr.writerow([i, f"{t:.4f}", shot_at(t)["name"], len(texts), pkey, status,
                             f"{dt:.1f}", " ".join(bad), 0 if mw is None else len(mw[1]),
                             f"{mdt:.1f}", key])
                fh.flush()
                print(f"f{i:04d} t={t:.3f} {shot_at(t)['name']} x{len(texts)}"
                      f"{'' if mw is None else f' +mw{len(mw[1])}'} {status} {dt + mdt:.0f}s"
                      + (f" CHECKS FAILED: {bad}" if bad else ""), flush=True)
    def bk_key(fkey, jobs):
        return text_key([fkey] + [x for _b, wt in jobs for x in wt])

    src_dir = frames_dir
    if kind == "final":                    # the bakelite pass, then encode its frames
        if not a.encode_only:
            bk_prep()
            for i, t in sel:
                src, dst = os.path.join(frames_dir, f"f{i:04d}.png"), os.path.join(bkf_dir, f"f{i:04d}.png")
                fkey = frame_jobs(t)[-1]
                if not done(src, fkey):
                    continue
                jobs = bk_jobs(t)
                key = bk_key(fkey, jobs)
                if done(dst, key):
                    continue
                nw, nr, dt = bk_frame(i, jobs, src, dst, bk_dir)
                write_key(dst + ".key", key)
                print(f"bk f{i:04d} t={t:.3f} windows={nw} rendered={nr} {dt:.0f}s", flush=True)
        src_dir = bkf_dir

    def current(i, t):                     # the frame exists and was made from today's scenes
        fkey = frame_jobs(t)[-1]
        key = fkey if kind != "final" else bk_key(fkey, bk_jobs(t))
        return done(os.path.join(src_dir, f"f{i:04d}.png"), key)

    ready = [i for i, t in frames if current(i, t)]
    if len(ready) == len(frames):
        out = (os.path.join(ROOT, "renders", "moka_desarme.mp4") if kind == "final"
               else os.path.join(VIDEO, "animatic.mp4"))
        encode(src_dir, out)
        contact_sheet(src_dir, os.path.join(VIDEO, f"{kind}_sheet.png"))
        shots_sheet(src_dir, os.path.join(VIDEO, f"{kind}_shots.png"))
    else:
        missing = sorted(set(i for i, _t in frames) - set(ready))
        print(f"{len(ready)}/{len(frames)} frames current in {src_dir} (missing or stale, e.g. "
              f"f{missing[0]:04d}); encode when complete")


if __name__ == "__main__":
    main()
