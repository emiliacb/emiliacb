#!/usr/bin/env python3
"""Video: the moka pot comes apart on the stone worktop (choreography: explode.py).

Eight shots (SHOTS), every one a real camera move with parallax (directing-videos): S1 low
hero, dolly in + arc (50 mm); S2 orbit against the collector's turn (85 mm); S3 macro on the
thread coming out from under the skirt, arc + crane (135 mm f/11); S4 follow cam riding up with
the lifted upper half (35 mm); S5 wide probe from the turning valve, crane + tilt up under the
opening stack (24 mm); S6 arc + crane on the upper half: hinge pin, then lid; handle screw,
then handle (85 mm f/8); S7 macro push-in on the valve coming out, focus riding it (135 mm
f/11); S8 pull back + orbit + crane down to the whole exploded pot, held 2.4 s (50 mm).  Cuts
on action between shots; fades from / to black only at the ends.  `--threads` prints the shot
list, the mechanics and the final render plan.  framing() checks every frame: the shot's
`keep` parts inside the frame with a 4.5 % border (wide shots: every part).

Every frame is path-traced from the SAME scene: the assembled GLB (out/moka.glb), each part
posed in model space with the ops from explode.py, then the asset yaw/rest as in the hero.
Lights stay fixed in the world (hero rig, hero azimuth).
Animatic (approved): 480x270, 4 spp per shutter sample, up to 6 samples where things move.
Final (moving camera, so the grain cannot be frozen; see FINAL FRAMES): each frame is the
linear-light average of N full-frame sub-renders spread over a 180-degree shutter.  N is fixed
per shot (4 px rule at the shot's fastest frame, capped), the spp per frame per shot comes
from the option (A by default; B, C, E with --option), seeds SEED0 + k in every frame.
The frame key includes the jolteon backend: CPU and GPU (Metal) frames are never mixed.

Resumable and parallel: a frame is done when its PNG exists and its .key sidecar matches the
hash of the scenes it is made of (+ backend); its sub-renders are kept in subs/ until the
frame is written, so an interrupted frame resumes at the sub-render it stopped at; every PNG
is written to a temp name and renamed.  --stride k:n makes this process worker k of n.
`render_local.sh` (moka/) runs the workers, then --finalize (encode + the video checks).

python3 render/make_video.py --still 6.5 --res 1280x720 --spp 24 --tag ld1   # one look
python3 render/make_video.py --animatic       # 480x270 -> out/video/animatic.mp4
python3 render/make_video.py --plan [--option B]   # sub-renders and spp per shot
python3 render/make_video.py --backend gpu    # final frames, then encode + checks
python3 render/make_video.py --backend gpu --stride 0:2 & ... --stride 1:2   # two workers
python3 render/make_video.py --finalize --backend gpu   # renders/moka_desarme.mp4 + checks
python3 render/make_video.py --test --backend cpu   # the final path on 3 frames at 320x180
python3 render/make_video.py --grain-test --backend gpu   # 12 final frames per shot + grain
python3 render/make_video.py --threads        # turns vs travel to free / lead, per part
"""
import argparse
import csv
import glob
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time

import numpy as np
from PIL import Image

from make_hero import CFG, image_axes
from scene import OUT, ROOT, Scene, f, sph, t3

sys.path.insert(0, ROOT)
import explode as X  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.join(OUT, "video")
REF_AZ = CFG["cam_az"]                      # light rig + set orientation (hero azimuth)
MOKA_YAW = REF_AZ + CFG["moka_yaw_rel"]
OUT_RES = (1280, 720)
SHUTTER = 0.5                               # fraction of the frame interval (180 deg)
SEED0 = 42                                  # sub k uses SEED0 + k in EVERY frame
# FINAL FRAMES (moving camera): the average, in linear light, of N full-frame sub-renders at
# times spread over the shutter.  N is FIXED THROUGH A SHOT: ceil(longest screen path in the
# shutter / BLUR_STEP) at the shot's fastest frame, capped (rendering-animations-with-jolteon:
# a change of N reshuffles the grain for a frame; with N chosen per frame S2 changed N 22
# times in 43 frames).  Each sub-render gets max(S / N, MIN_SUB_SPP) spp, S = the shot's
# samples per frame from the option.  The fixed seeds keep the grain pattern stuck to the
# screen, so a frame-to-frame change of the grain stays < 1-2 levels at these spp (moving-
# camera grain test, 1280x720; README).
BLUR_STEP = 4.0                             # px between consecutive blur samples
MAX_SUB = 16
MAX_SUB_E = {"S3": 32}                      # option E: the 135 mm macro of the twist
MIN_SUB_SPP = 8                             # below 8 spp the denoiser darkens dark surfaces
OPTIONS = {                                 # samples per frame, per shot
    "A": dict(S1=128, S2=128, S3=128, S4=128, S5=256, S6=256, S7=128, S8=128),
    "B": dict(S1=256, S2=192, S3=256, S4=256, S5=256, S6=512, S7=128, S8=256),
    "C": dict(S1=128, S2=128, S3=128, S4=128, S5=128, S6=128, S7=128, S8=128),
}

# SHOTS: every shot is a real camera move (directing-videos: parallax is the default; a zoom
# or a reframe of a fixed camera is not used).  `keys`: camera keyframes spread evenly over
# the shot (Catmull-Rom through them), each az / el (deg) and dist (m) around a target (tx,
# ty, tz: world m), `f` the focal length (mm, full-frame equivalent: vertical fov = 2 atan(12
# / f); Jolteon's lens= is 1.5 f), `N` the f-number (full-frame; 0 / absent = pinhole) and
# `focus_off` (m added to the camera-target distance: the focus plane in front of the target).
# `ease` (a, b): the camera's own speed ramp (explode.ramp2): a = 0 enters the shot already
# moving (a cut on a moving camera), b = 0 leaves it moving.  `follow`: (track, k) the camera
# and target ride k x the smoothed rise of that track (follow cam).  `focus_part`: the focus
# follows that part's centre (a focus pull as it moves).  `keep`: parts that must stay inside
# the frame (close shots frame part of the pot on purpose; default all).  Lights stay fixed in
# the world; `lights_off` drops a light that misbehaves from that angle.
UPPER = ("collector", "lid", "knob", "knob_screw", "handle", "handle_screw", "hinge_pin")
SHOTS = [
    dict(name="S1", t0=0.0, t1=2.2, ease=(0.3, 0.0), move="dolly in + arc (orbit) left",
         what="hold: the assembled pot; the collector starts turning at 2.0 s",
         why="opener: low hero angle introduces the product; the arc gives parallax on the stone",
         keys=[dict(az=68.0, el=2.5, dist=0.62, tz=0.074, f=50.0),
               dict(az=48.0, el=6.0, dist=0.46, tz=0.080, f=50.0)]),
    dict(name="S2", t0=2.2, t1=4.0, ease=(0.0, 0.0), move="orbit against the turn",
         what="twist: the upper half turns on the boiler, the handle sweeps round",
         why="the camera orbits clockwise while the collector turns counter-clockwise: the turn "
             "and its direction read at once",
         keys=[dict(az=32.0, el=15.0, dist=0.82, tz=0.083, f=85.0),
               dict(az=2.0, el=15.0, dist=0.82, tz=0.083, f=85.0)]),
    dict(name="S3", t0=4.0, t1=6.95, ease=(0.0, 0.0), move="macro: arc + crane up with the skirt",
         what="twist: the boiler thread comes out from under the skirt turn by turn; the last turn "
              "slows; the skirt lifts off at 6.9 s",
         why="the reviewer's point: 4 turns of a 2.5 mm thread, shown where they happen",
         # el 11-14, not eye level: at el 3-5 the turning facets mirror the horizon (dark set,
         # then the key/rim glints) and the collector strobed at 8 Hz (57 % swing per facet
         # period); from above they mirror the lit worktop: 14 %, a glint, not a flash
         keys=[dict(az=-16.0, el=11.0, dist=0.32, tz=0.0670, f=135.0, N=11.0, focus_off=-0.031),
               dict(az=-28.0, el=14.0, dist=0.29, tz=0.0720, f=135.0, N=11.0, focus_off=-0.031)],
         keep=()),
    dict(name="S4", t0=6.95, t1=8.25, ease=(0.0, 0.5), move="follow cam: crane up with the lift",
         what="lift: the upper half rises 125 mm off the boiler and settles",
         why="the camera rides with the upper half: it holds its place in frame while the "
             "boiler drops away below",
         keys=[dict(az=-40.0, el=4.0, dist=0.36, tz=0.105, f=35.0),
               dict(az=-46.0, el=10.0, dist=0.34, tz=0.105, f=35.0)],
         follow=("lift", 1.0), keep=UPPER),
    dict(name="S5", t0=8.25, t1=9.95, ease=(0.15, 0.35),
         move="wide probe: from the valve, crane up + tilt up under the stack",
         what="the valve turns in the foreground; the funnel is pulled out of the boiler; gasket "
              "and filter plate drop out of the collector",
         why="worm's-eye wide lens: the small valve big in the foreground, then the parts that "
             "come out of the middle of the pot, with strong perspective",
         keys=[dict(az=-25.0, el=4.0, dist=0.10, tx=-0.0040, ty=-0.0465, tz=0.040, f=24.0),
               dict(az=-35.0, el=-12.0, dist=0.30, tx=0.0, ty=0.0, tz=0.175, f=24.0)],
         keep=()),
    dict(name="S6", t0=9.95, t1=11.3, ease=(0.2, 0.0), move="arc + crane up on the upper half",
         what="hinge pin slides out, then the lid lifts; handle screw backs out and comes out "
              "through the handle, then the handle slides off",
         why="the small fasteners (hinge pin 2 mm, screw 7 mm) need a close shot; the arc "
             "shows the pin and the screw leaving along their axes",
         keys=[dict(az=-60.0, el=18.0, dist=0.64, tx=-0.03, tz=0.268, f=85.0, N=8.0),
               dict(az=-42.0, el=24.0, dist=0.58, tx=-0.03, tz=0.278, f=85.0, N=8.0)],
         keep=("lid", "knob", "handle", "handle_screw", "hinge_pin")),
    dict(name="S7", t0=11.3, t1=12.2, ease=(0.0, 0.3), move="macro push-in, focus pulled with the valve",
         what="valve: the last turn slows, the thread comes free, the valve comes out toward the "
              "lens and its pin out of it",
         why="the valve is 10 mm: a macro; the focus rides the valve as it comes out",
         keys=[dict(az=-28.0, el=2.0, dist=0.29, tx=-0.0040, ty=-0.0465, tz=0.040, f=135.0, N=11.0),
               dict(az=-28.0, el=2.0, dist=0.24, tx=-0.0040, ty=-0.0465, tz=0.040, f=135.0, N=11.0)],
         focus_part="valve_body", keep=("valve_body",)),
    dict(name="S8", t0=12.2, t1=X.DURATION, ease=(0.0, 0.25),
         move="pull back + orbit + crane down (closer)",
         what="the knob lifts off; the whole exploded pot holds (2.4 s)",
         why="closer pulls back to reveal every part's place; off the valve (-Y) and handle (-X) "
             "axes so both displacements show",
         keys=[dict(az=-30.0, el=10.0, dist=0.46, tx=-0.01, tz=0.30, f=50.0),
               dict(az=-44.0, el=10.0, dist=0.90, tx=-0.02, ty=-0.005, tz=0.172, f=50.0),
               dict(az=-52.0, el=9.0, dist=0.94, tx=-0.02, ty=-0.005, tz=0.170, f=50.0)],
         keep_from=13.35),
]
CUTS = [s["t0"] for s in SHOTS[1:]]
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
VIDEO_LIGHTS = {
    # mirrored by the lid top and the -50 deg facets for the handle-side cameras (S6, S8: az -40
    # to -60) and by the valve facet for the low opener (S1): those went black under the hero rig
    "kick_r": (105.0, 18.0, 0.80, (0.8, 0.45), 2.0, 5600, 0.15),
}
# a light moved k times farther with a k times bigger panel keeps its angular size and
# direction -> the same reflections on the facets; only its footprint on the table grows
VIDEO_LIGHT_SCALE = {}
LIGHT_EV, LIGHT_KW = {}, {}                 # lookdev overrides (--light, --light-kw)
MOKA_CTX = {}                               # shot material ctx for the pot (--mat lookdev)
# temp files and generated .jolt names of this worker (two workers must not share them);
# always set (.w0 by default): render/video_*.w<k>.jolt are git-ignored
WORKER = ".w0"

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


_PTS = {}


def part_points(n=240):
    """Up to n surface points per part (model mm), sampled from the assembled GLB's vertices
    (GLB metres, Y up -> model (x, -z, y) x 1000): the motion-blur estimate follows real
    surfaces, which box corners do not do near the lens."""
    if not _PTS:
        import struct
        data = open(os.path.join(OUT, "moka.glb"), "rb").read()
        jlen = struct.unpack_from("<I", data, 12)[0]
        import json
        gltf = json.loads(data[20:20 + jlen])
        bin0 = 20 + jlen + 8
        rng = np.random.default_rng(7)
        for node in gltf["nodes"]:
            pts = []
            for prim in gltf["meshes"][node["mesh"]]["primitives"]:
                acc = gltf["accessors"][prim["attributes"]["POSITION"]]
                bv = gltf["bufferViews"][acc["bufferView"]]
                off = bin0 + bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
                stride = bv.get("byteStride", 12)
                raw = np.frombuffer(data, dtype=np.uint8, count=stride * acc["count"], offset=off)
                v = raw.reshape(acc["count"], stride)[:, :12].copy().view(np.float32).reshape(-1, 3)
                pts.append(v)
            v = np.concatenate(pts).astype(float)
            if len(v) > n:
                v = v[rng.choice(len(v), n, replace=False)]
            _PTS[node["name"]] = np.stack([v[:, 0], -v[:, 2], v[:, 1]], axis=1) * 1000.0
    return _PTS


def part_surface(part, t):
    """World (m) surface sample points of a part posed at time t (asset yaw applied)."""
    ops = X.pose(part, t, spin=False)
    yaw = math.radians(MOKA_YAW)
    cy, sy = math.cos(yaw), math.sin(yaw)
    q = np.array([apply_ops(p, ops) for p in part_points()[part]]) / 1000.0
    return np.stack([q[:, 0] * cy - q[:, 1] * sy, q[:, 0] * sy + q[:, 1] * cy, q[:, 2]], axis=1)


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
    c, cam = CFG, cam_at(shot, t)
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

    dof = ""
    if cam["fstop"]:                        # focus: distance from the camera (m)
        dof = f", fstop={f(cam['fstop'])}, focus={f(cam['focus'])}"
    sc.add("", f"# --- camera: shot {shot['name']}, {cam['f']:.0f} mm full-frame equivalent"
               + (f" f/{cam['N']:.1f}" if cam["N"] else ""),
           f"camera(lens={f(cam['lens'])}, pos={t3(cam['pos'])}, target={t3(cam['target'])}{dof})")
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
    """jolteon eval of a generated scene (written next to the others: imports resolve from
    render/).  subprocess.run kills jolteon if this process is interrupted (SIGINT, or SIGTERM /
    SIGHUP through _on_signal), so no render keeps running behind a stopped worker."""
    jolt = os.path.join(HERE, jolt_name(jolt))
    with open(jolt, "w") as fh:
        fh.write(text)
    cmd = [JOLTEON, "eval", jolt, "--out", png] + ([] if strict else ["--no-strict"])
    if BACKEND:
        cmd += ["--backend", BACKEND]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        raise RenderError(f"no puedo ejecutar jolteon ({JOLTEON}): {e}")
    return r.returncode, r.stdout + r.stderr


def failed_checks(log):
    """Names of the strict checks a log lists as failed (also with --no-strict)."""
    return sorted(set(re.findall(r"^\s+- ([A-Z][A-Z_]*)", log, re.M)))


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

def _catmull(vals, u):
    """Catmull-Rom through evenly spaced vals at u in [0, 1] (linear for two keys)."""
    n = len(vals)
    if n == 2:
        return vals[0] + (vals[1] - vals[0]) * u
    x = u * (n - 1)
    i = min(int(x), n - 2)
    w = x - i
    p0, p1, p2, p3 = (vals[max(i - 1, 0)], vals[i], vals[i + 1], vals[min(i + 2, n - 1)])
    return 0.5 * ((2 * p1) + (-p0 + p2) * w + (2 * p0 - 5 * p1 + 4 * p2 - p3) * w * w
                  + (-p0 + 3 * p1 - 3 * p2 + p3) * w ** 3)


def smooth_rise(track, t):
    """Follow cam: the part's rise without its overshoot (m): the camera eases, the part
    settles inside the frame."""
    t0, t1 = X.TRACKS[track]
    travel = X.TRAVEL[track] / 1000.0
    return travel * X.settle((t - t0) / (t1 - t0), c=0.0)


def part_centre(part, t):
    """World centre (m) of a part's posed model box at time t."""
    c = part_corners([part], t)
    return c.mean(axis=0)


def cam_at(shot, t):
    """The shot's camera at time t: dict(pos, target, lens (Jolteon), fstop (Jolteon) or 0,
    focus (m), f, N)."""
    u = (t - shot["t0"]) / (shot["t1"] - shot["t0"])
    u = X.ramp2(u, *shot.get("ease", (0.5, 0.5)))
    keys = shot["keys"]
    v = {k: _catmull([kk.get(k, 0.0) for kk in keys], u)
         for k in ("az", "el", "dist", "tx", "ty", "tz", "f", "N", "focus_off")}
    target = np.array([v["tx"], v["ty"], v["tz"]])
    if shot.get("follow"):
        track, k = shot["follow"]
        target[2] += k * (smooth_rise(track, t) - smooth_rise(track, shot["t0"]))
    pos = np.array(sph(tuple(target), v["az"], v["el"], v["dist"]))
    focus = v["dist"] + v["focus_off"]
    if shot.get("focus_part"):
        fw = (target - pos) / np.linalg.norm(target - pos)
        focus = float((part_centre(shot["focus_part"], t) - pos) @ fw)
    lens = 1.5 * v["f"]
    return dict(pos=pos, target=target, lens=lens, f=v["f"], N=v["N"],
                fstop=1.5 * v["N"] if v["N"] > 0 else 0.0, focus=focus)


def camera_basis(cam, res):
    pos, target = np.asarray(cam["pos"], float), np.asarray(cam["target"], float)
    fw = target - pos
    fw /= np.linalg.norm(fw)
    rt = np.cross(fw, [0.0, 0.0, 1.0])
    rt /= np.linalg.norm(rt)
    up = np.cross(rt, fw)
    return pos, fw, rt, up, 18.0 / cam["lens"], res[0] / res[1]


def project(points, cam, res):
    """Pixel coordinates of world points for a camera from cam_at (z <= 0: behind -> nan)."""
    pos, fw, rt, up, th, aspect = camera_basis(cam, res)
    d = np.asarray(points) - pos
    z = d @ fw
    z = np.where(z > 1e-4, z, np.nan)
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


def subject_bbox(t, shot, res, boxes):
    """Projected bbox (pixels) of the parts' posed AABB corners at time t, shot camera."""
    uv = project(part_corners(list(boxes), t), cam_at(shot, t), res)
    return np.nanmin(uv[:, 0]), np.nanmin(uv[:, 1]), np.nanmax(uv[:, 0]), np.nanmax(uv[:, 1])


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


# static world points that show the camera's own motion (the worktop around the pot)
_SET_PTS = np.array([(r * math.cos(a), r * math.sin(a), 0.0)
                     for r in (0.07, 0.15, 0.3) for a in np.linspace(0, 2 * math.pi, 12, endpoint=False)])


def motion(t, shot, res):
    """(longest screen path of a point within the shutter, in px; screen box of the parts that
    move) -- the camera's own motion included (every point moves when the camera does).
    Points out of the frame for the whole shutter are left out."""
    moving, t0, t1 = moving_parts(t, shot)
    times = np.linspace(t0, t1, 9)
    cams = [cam_at(shot, tt) for tt in times]
    cam_moves = any(np.linalg.norm(c["pos"] - cams[0]["pos"]) > 1e-7 or
                    np.linalg.norm(c["target"] - cams[0]["target"]) > 1e-7 or
                    abs(c["lens"] - cams[0]["lens"]) > 1e-7 for c in cams)
    parts = list(part_boxes()) if cam_moves else moving
    paths, pts = [0.0], []
    groups = [(p, [part_surface(p, tt) for tt in times]) for p in parts]
    if cam_moves:
        groups.append((None, [_SET_PTS for _tt in times]))
    for part, world in groups:
        uv = [project(w, c, res) for w, c in zip(world, cams)]
        # a point counts where it is in the frame at both ends of the shutter and not closer
        # to the lens than 1 cm (nan = behind the camera)
        ok = np.ones(len(uv[0]), bool)
        for q in (uv[0], uv[-1]):
            ok &= ((q[:, 0] > 0) & (q[:, 0] < res[0]) & (q[:, 1] > 0) & (q[:, 1] < res[1]))
        near = np.array([(w - c["pos"]) @ ((c["target"] - c["pos"]) / np.linalg.norm(c["target"] - c["pos"]))
                         for w, c in ((world[0], cams[0]),)])[0]
        ok &= near > 0.01
        if not ok.any():
            continue
        steps = [np.linalg.norm(b - a, axis=1) for a, b in zip(uv, uv[1:])]
        path = np.nansum(steps, axis=0)[ok]
        paths.append(float(np.nanmax(path)))
        if part in moving:
            pts.append(np.concatenate([q[ok] for q in uv]))
    if not pts:
        return max(paths), None
    allp = np.concatenate(pts)
    return max(paths), (np.nanmin(allp[:, 0]), np.nanmin(allp[:, 1]), np.nanmax(allp[:, 0]),
                        np.nanmax(allp[:, 1]))


ANIM_SPP = 4                                # animatic: 480x270, pt, 4 spp per sample
ANIM_BLUR_STEP, ANIM_MAX_SUB = 4.0, 6       # ... and a few shutter samples where things move


def animatic_jobs(t, res):
    """Scene texts of an animatic frame: the shot's camera at res, ANIM_SPP per sample, with up
    to ANIM_MAX_SUB shutter samples where the picture moves fast (camera or parts), so a fast
    move reads as blur (as in the final) and not as strobing when the motion is judged."""
    s = shot_at(t)
    blur = motion(t, s, res)[0]
    n = int(min(max(math.ceil(blur / ANIM_BLUR_STEP), 1), ANIM_MAX_SUB))
    return [build_scene(tt, s, res, ANIM_SPP, SEED0 + k).text()
            for k, tt in enumerate(shutter_times(t, s, n))]


def framing(frames, res=OUT_RES):
    """Every kept part inside the frame with a MARGIN border, per frame (directing-videos: in a
    wide shot nothing leaves the frame; in a close shot only what it is about must stay in)."""
    warn = []
    for i, t in frames:
        s = shot_at(t)
        keep = s.get("keep")
        keep = list(part_boxes()) if keep is None else list(keep)
        if not keep or t < s.get("keep_from", -1.0):
            continue
        b = subject_bbox(t, s, res, keep)
        m = MARGIN * res[1]
        if b[0] < m or b[2] > res[0] - m or b[1] < m or b[3] > res[1] - m:
            warn.append(f"f{i:04d} t={t:.2f} shot {s['name']}: kept parts {np.round(b, 0)} "
                        f"outside the frame - {m:.0f} px margin")
    return warn


# ----------------------------------------------------------------------------- images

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


FADE_IN, FADE_OUT = 0.4, 0.6                # s, from/to black, applied in the encode only


def key_times():
    """Times the encoder must start a key frame at: the first frame, each cut, the final
    hold's start (rendering-animations-with-jolteon: encode)."""
    hold = max(t1 for _t0, t1 in X.TRACKS.values())
    return [0.0] + CUTS + [hold]


def encode(frames_dir, out, fades=True, keys=None, crf=16):
    """frames_dir/f%04d.png -> out (H.264 High, BT.709 tagged; fades in the same -vf chain as
    the colour matrix; key frames at the first frame and each cut)."""
    vf = (fade_chain() + "," if fades else "") + "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
    tmp = out[:-4] + f".{os.getpid()}.tmp.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(X.FPS),
           "-i", os.path.join(frames_dir, "f%04d.png"), "-vf", vf,
           "-c:v", "libx264", "-profile:v", "high", "-crf", str(crf),
           "-force_key_frames", ",".join(f"{t:.4f}" for t in (key_times() if keys is None else keys)),
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-color_range", "tv", "-movflags", "+faststart", tmp]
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
    """Every `every`-th frame, labelled frame / time / shot / lens."""
    picks = []
    for i, t in X.frames()[::every]:
        s = shot_at(t)
        picks.append((i, f"f{i:04d} {t:5.2f}s {s['name']} {cam_at(s, t)['f']:.0f}mm"))
    save_png(_thumbs(frames_dir, picks, cols, tw), out)
    print("->", out)


def shots_sheet(frames_dir, out, cols=3, tw=480):
    """One row per shot: its first, middle and last frame, labelled shot / frame / time / lens
    (directing-videos: animatic hand-off)."""
    picks, fr = [], X.frames()
    for s in SHOTS:
        idx = [i for i, t in fr if shot_at(t) is s]
        for i in (idx[0], idx[len(idx) // 2], idx[-1]):
            t = fr[i][1]
            c = cam_at(s, t)
            picks.append((i, f"{s['name']}  f{i:04d}  {t:5.2f}s  {c['f']:.0f}mm"
                             + (f" f/{c['N']:.0f}" if c["N"] else "")))
    save_png(_thumbs(frames_dir, picks, cols, tw), out)
    print("->", out)


def shot_table():
    """The shot list, one line per shot (time, lens, move, what, why, transition in)."""
    rows = []
    for k, s in enumerate(SHOTS):
        c0, c1 = cam_at(s, s["t0"]), cam_at(s, s["t1"] - 1e-6)
        trans = "fade from black" if k == 0 else "cut on action"
        lens = f"{c0['f']:.0f} mm" + (f" f/{c0['N']:.0f}" if c0["N"] else "")
        d0 = np.linalg.norm(c0["pos"] - c0["target"])
        d1 = np.linalg.norm(c1["pos"] - c1["target"])
        rows.append(f"{s['name']} {s['t0']:5.2f}-{s['t1']:5.2f} s ({(s['t1'] - s['t0']):.2f} s) | "
                    f"{lens} | {s['move']} (cam {d0:.2f} -> {d1:.2f} m) | {trans} | "
                    f"{s['what']} | why: {s['why']}")
    return rows


# ----------------------------------------------------------------------------- final frames

FINAL_DIR = os.path.join(VIDEO, "final")
TEST_DIR = os.path.join(VIDEO, "test")
FINAL_MP4 = os.path.join(ROOT, "renders", "moka_desarme.mp4")
TEST_FRAMES = (130, 131, 300)               # S3 (two in a row: the grain check) and S8
TEST_RES = (320, 180)
TEST_SPP_SCALE = 1.0 / 16
GRAIN_FRAMES = 12                           # grain test: consecutive frames around each shot's middle
GRAIN_SEED = 1000                           # ... + the middle one again with seeds SEED0 + 1000 + k
GRAIN_WARN = 2.0                            # levels of 255 (rendering-animations-with-jolteon: < 1-2)
PSNR_MIN = 40.0                             # dB, MP4 against the PNGs as encoded
CRFS = (16, 14, 12)                         # x264 crf tried in turn until the MP4 reaches PSNR_MIN
WORK_PER_RENDER = 8.0                       # fixed cost of one render in spp (measured: 5-12), for ETAs
BACKEND = None                              # jolteon --backend (cpu, gpu, auto, vulkan); None: its default
GPU_BACKENDS = ("gpu", "metal", "vulkan")
JOLTEON = os.environ.get("JOLTEON") or "jolteon"
# strict checks the close shots fail by design (in the README): parts out of the frame or
# cut by its edge in a close shot; the S5 / S7 camera 4.7-4.9 cm above the worktop
EXPECTED_CHECKS = ("VIS_OK", "CLIP", "CAM_CLEAR")


class RenderError(Exception):
    pass


def parse_option(opt):
    """'A' (default), 'B', 'C', 'E' (= A+E), 'B+E', 'C+E' -> (name, spp per shot, cap per shot)."""
    o = (opt or "A").upper().replace(" ", "")
    o = "A+E" if o == "E" else o
    parts = o.split("+")
    if parts[0] not in OPTIONS or len(parts) > 2 or (len(parts) == 2 and parts[1] != "E"):
        raise SystemExit(f"--option {opt}: usá A, B, C, E (= A+E), B+E o C+E")
    caps = {s["name"]: MAX_SUB for s in SHOTS}
    if len(parts) == 2:
        caps.update(MAX_SUB_E)
    return o, dict(OPTIONS[parts[0]]), caps


def run_ctx(test, option):
    """Paths and settings of a final run (test: 3 frames at 320x180 in out/video/test)."""
    name, spp, caps = parse_option(option)
    root = TEST_DIR if test else FINAL_DIR
    return dict(test=test, option=name, spp=spp, caps=caps, root=root,
                res=TEST_RES if test else OUT_RES, scale=TEST_SPP_SCALE if test else 1.0,
                frames=os.path.join(root, "frames"), subs=os.path.join(root, "subs"),
                grain=os.path.join(root, "grain"), check=os.path.join(root, "check"),
                mp4=os.path.join(root, "test.mp4") if test else FINAL_MP4,
                report=(os.path.join(root, "verify.txt") if test
                        else os.path.join(VIDEO, "final_verify.txt")),
                sheets=root if test else VIDEO, jolt="video_test.jolt" if test else "video_final.jolt")


_PLAN = {}


def shot_plan(ctx, shot):
    """dict(n, spp, S, blur, frames) of a shot: n blur sub-renders per frame (fixed through the
    shot) and spp per sub-render, for the run's option and resolution."""
    key = (shot["name"], ctx["option"], ctx["res"], ctx["scale"])
    if key not in _PLAN:
        blur = [motion(t, shot, ctx["res"])[0] for _i, t in X.frames() if shot_at(t) is shot]
        n = int(min(max(math.ceil(max(blur) / BLUR_STEP), 1), ctx["caps"][shot["name"]]))
        S = max(int(round(ctx["spp"][shot["name"]] * ctx["scale"])), 1)
        _PLAN[key] = dict(n=n, spp=max(int(math.ceil(S / n)), MIN_SUB_SPP), S=S, blur=max(blur),
                          frames=len(blur))
    return _PLAN[key]


def backend_tag():
    return f"\nbackend {BACKEND or 'default'}"


def final_texts(t, ctx, seed0=SEED0):
    """Scene text per sub-render of the final frame at time t."""
    s = shot_at(t)
    p = shot_plan(ctx, s)
    return [build_scene(tt, s, ctx["res"], p["spp"], seed0 + k).text()
            for k, tt in enumerate(shutter_times(t, s, p["n"]))]


def frame_key(texts):
    return text_key(texts, backend_tag())


def render_device(log):
    """The device jolteon rendered on, from its summary line ('cpu', 'metal(Apple M1+rr)')."""
    m = re.match(r"\s*\w+\s*\[[\d.]+\s*m?s\s+([^\]]*?):\w+", log or "")
    return m.group(1) if m else "?"


def check_device(dev):
    if BACKEND in GPU_BACKENDS and dev.startswith("cpu"):
        raise RenderError(f"pediste --backend {BACKEND} pero jolteon renderizó en {dev}: "
                          "ese binario no tiene GPU (compilalo con --features gpu)")


def render_average(name, texts, dst, key, subs_dir, jolt):
    """Average (linear light) of the sub-renders `texts` -> dst + dst.key.  Each sub-render is
    kept in subs_dir under its scene hash (+ a .txt with its device and failed checks) until
    the frame is written, so an interrupted frame resumes at the sub it stopped at."""
    t0 = time.time()
    acc, bad, devices, cached = None, set(), set(), 0
    for k, text in enumerate(texts):
        sub = os.path.join(subs_dir, f"{name}_{k:02d}_{text_key([text], backend_tag())}.png")
        if os.path.exists(sub):
            cached += 1
            if os.path.exists(sub[:-4] + ".txt"):
                dev, *chk = open(sub[:-4] + ".txt").read().split()
                devices.add(dev)
                bad.update(chk)
        else:
            tmp = os.path.join(subs_dir, f"_tmp{WORKER}.png")
            rc, log = run_jolteon(text, tmp, strict=False, jolt=jolt)
            if rc != 0 or not os.path.exists(tmp):
                raise RenderError(f"jolteon falló en {name}, sub-render {k + 1}/{len(texts)} "
                                  f"(rc={rc}):\n{log[-3000:]}")
            dev = render_device(log).replace(" ", "_")
            check_device(dev)
            chk = sorted(set(failed_checks(log)) - {"NOISE_OK"})    # video spp: noisy by design
            devices.add(dev)
            bad.update(chk)
            os.replace(tmp, sub)
            info = sub[:-4] + ".txt"
            open(info + ".tmp", "w").write(" ".join([dev] + chk) + "\n")
            os.replace(info + ".tmp", info)
        a = read_lin(sub)
        acc = a if acc is None else acc + a
    save_png(to8(acc / len(texts)), dst)
    write_key(dst + ".key", key)
    for p in glob.glob(os.path.join(subs_dir, f"{name}_*")):
        os.remove(p)
    return dict(seconds=time.time() - t0, devices=sorted(devices), bad=sorted(bad), cached=cached)


def fmt_h(secs):
    secs = max(float(secs), 0.0)
    return f"{secs / 3600:.1f} h" if secs >= 5400 else f"{secs / 60:.0f} min"


def write_json(path, data):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, ValueError, TypeError):
        return True
    return True


LOG_FIELDS = ["frame", "t", "shot", "option", "backend", "device", "subs", "spp_sub", "cached_subs",
              "seconds", "checks_failed", "finished", "frame_key"]


def frame_job(ctx, i, t, seed0=SEED0, dst=None, name=None):
    """(name, i, t, texts, dst, key, work units) of one final frame (or its second-seed copy)."""
    texts = final_texts(t, ctx, seed0)
    p = shot_plan(ctx, shot_at(t))
    return (name or f"f{i:04d}", i, t, texts, dst or os.path.join(ctx["frames"], f"f{i:04d}.png"),
            frame_key(texts), len(texts) * (WORK_PER_RENDER + p["spp"]))


def render_jobs(ctx, jobs):
    """Render (or resume) this worker's jobs; one CSV row and a status file update per frame."""
    for d in (ctx["frames"], ctx["subs"], ctx["grain"]):
        os.makedirs(d, exist_ok=True)
    todo = [j for j in jobs if not done(j[4], j[5])]
    st = dict(pid=os.getpid(), worker=WORKER, option=ctx["option"], backend=BACKEND or "default",
              frames_total=len(jobs), frames_done=len(jobs) - len(todo),
              units_todo=sum(j[6] for j in todo), units_done=0.0, secs=0.0, started=time.time(),
              current="-")
    status = os.path.join(ctx["root"], f"status{WORKER}.json")
    write_json(status, st)
    print(f"worker{WORKER or '.w0'}: {len(jobs)} cuadros, {len(jobs) - len(todo)} ya hechos, "
          f"{len(todo)} por hacer (opción {ctx['option']}, backend {BACKEND or 'default'})", flush=True)
    log = os.path.join(ctx["root"], f"log{WORKER}.csv")
    new = not os.path.exists(log)
    with open(log, "a", newline="") as fh:
        wr = csv.writer(fh)
        if new:
            wr.writerow(LOG_FIELDS)
        for name, i, t, texts, dst, key, units in todo:
            st["current"] = name
            write_json(status, st)
            s = shot_at(t)
            try:
                r = render_average(name, texts, dst, key, ctx["subs"], ctx["jolt"])
            except (KeyboardInterrupt, SystemExit):
                print(f"interrumpido en {name}: al retomar sigue desde sus sub-renders guardados",
                      flush=True)
                raise
            st["frames_done"] += 1
            st["units_done"] += units
            st["secs"] += r["seconds"]
            st["current"] = "-"
            write_json(status, st)
            wr.writerow([name, f"{t:.4f}", s["name"], ctx["option"], BACKEND or "default",
                         " ".join(r["devices"]), len(texts), shot_plan(ctx, s)["spp"], r["cached"],
                         f"{r['seconds']:.1f}", " ".join(r["bad"]), time.strftime("%Y-%m-%dT%H:%M:%S"),
                         key])
            fh.flush()
            left = (st["units_todo"] - st["units_done"]) * st["secs"] / max(st["units_done"], 1e-9)
            print(f"{name} t={t:.3f} {s['name']} {len(texts)}x{shot_plan(ctx, s)['spp']} spp "
                  f"{r['seconds']:.0f}s" + (f" (retomado: {r['cached']} sub-renders ya estaban)"
                                            if r["cached"] else "")
                  + (f" checks: {' '.join(r['bad'])}" if r["bad"] else "")
                  + f" | {st['frames_done']}/{st['frames_total']}, falta ~{fmt_h(left)}", flush=True)
    return 0


def grain_frames(ctx):
    """Per shot: GRAIN_FRAMES consecutive frames around its middle, and that middle frame."""
    fr = X.frames()
    out = []
    for s in SHOTS:
        idx = [i for i, t in fr if shot_at(t) is s]
        mid = len(idx) // 2
        lo = max(0, min(mid - GRAIN_FRAMES // 2, len(idx) - GRAIN_FRAMES))
        out.append((s, [fr[i] for i in idx[lo:lo + GRAIN_FRAMES]], fr[idx[mid]]))
    return out


def grain_second(ctx, i, t):
    return frame_job(ctx, i, t, SEED0 + GRAIN_SEED, os.path.join(ctx["grain"], f"s2_f{i:04d}.png"),
                     f"s2_f{i:04d}")


def progress(ctx, workers=0):
    """One progress line for the shell loop.  Counts every status file of this run (prepare()
    removed the stale ones), finished workers included, and waits until all `workers` wrote one."""
    sts = []
    for p in sorted(glob.glob(os.path.join(ctx["root"], "status.w*.json"))):
        try:
            st = json.load(open(p))
        except (OSError, ValueError):
            continue
        st["alive"] = pid_alive(st.get("pid"))
        sts.append(st)
    now = time.strftime("%H:%M")
    if not sts or len(sts) < workers:
        print(f"[{now}] arrancando ({len(sts)} de {workers or '?'} procesos listos; cada uno arma "
              "primero el plan de cada plano)...", flush=True)
        return 0
    total = sum(st["frames_total"] for st in sts)
    done_ = sum(st["frames_done"] for st in sts)
    run = [st for st in sts if st["units_todo"] > st["units_done"]]
    etas = [((st["units_todo"] - st["units_done"]) * st["secs"] / st["units_done"])
            if st["units_done"] > 0 else None for st in run]
    eta = "midiendo (después del primer cuadro)" if any(e is None for e in etas) else \
        f"~{fmt_h(max(etas + [0.0]))}"
    elapsed = time.time() - min(st["started"] for st in sts)
    cur = ", ".join(st["current"] + ("" if st["alive"] else " (proceso cortado)") for st in run) or "-"
    print(f"[{now}] {done_}/{total} cuadros ({100.0 * done_ / max(total, 1):.0f} %)"
          f" | renderizando: {cur} | transcurrido {fmt_h(elapsed)} | falta {eta}", flush=True)
    return 0


def print_plan(ctx):
    tr = tw = 0
    print(f"plan: opción {ctx['option']}, {ctx['res'][0]}x{ctx['res'][1]}, backend "
          f"{BACKEND or 'default'} (N sub-renders por cuadro, fijo en todo el plano; spp por sub-render)")
    for s in SHOTS:
        p = shot_plan(ctx, s)
        r = p["frames"] * p["n"]
        tr += r
        tw += r * (WORK_PER_RENDER + p["spp"])
        print(f"  {s['name']} {s['t0']:5.2f}-{s['t1']:5.2f} s: {p['frames']:2d} cuadros, desenfoque "
              f"máx {p['blur']:5.1f} px -> N={p['n']:2d} x {p['spp']:3d} spp = {p['n'] * p['spp']:3d} "
              f"spp/cuadro (pedido {p['S']}), {r} renders")
    print(f"  total: {tr} renders de {ctx['res'][0]}x{ctx['res'][1]}")
    return tr, tw


def prepare(ctx):
    """Inputs present, stale temp files removed, plan printed (run once before the workers)."""
    need = [(os.path.join(OUT, "moka.glb"), "el modelo armado"),
            (os.path.join(OUT, "set_deep.glb"), "la mesada"),
            (os.path.join(OUT, "moka.eval.txt"), "las cajas de las piezas (sculta eval)")]
    miss = [(p, w) for p, w in need if not os.path.exists(p)]
    if miss:
        for p, w in miss:
            print(f"falta {os.path.relpath(p, ROOT)} ({w}): está en git; "
                  f"`git checkout -- {os.path.relpath(p, ROOT)}` o regeneralo con ./build.sh (sculta)")
        return 1
    for d in (ctx["frames"], ctx["subs"], ctx["grain"]):
        os.makedirs(d, exist_ok=True)
        for p in glob.glob(os.path.join(d, "*.tmp*")) + glob.glob(os.path.join(d, "_tmp*")):
            os.remove(p)
    for p in glob.glob(os.path.join(ctx["root"], "status.w*.json")):
        try:
            alive = pid_alive(json.load(open(p)).get("pid"))
        except (OSError, ValueError):
            alive = False
        if not alive:
            os.remove(p)
    warn = framing(X.frames(), ctx["res"])
    print(f"encuadre: {len(warn)} cuadros con piezas clave fuera del margen del {MARGIN:.1%}")
    print_plan(ctx)
    return 0


def probe(ctx):
    """One tiny render of the real scene (64x36, 1 spp) with the chosen jolteon and backend."""
    os.makedirs(TEST_DIR, exist_ok=True)
    text = build_scene(0.0, SHOTS[0], (64, 36), 1, SEED0).text()
    png = os.path.join(TEST_DIR, "probe.png")
    try:
        rc, log = run_jolteon(text, png, strict=False, jolt="video_probe.jolt")
    except RenderError as e:
        print(e)
        return 1
    first = log.strip().splitlines()[0] if log.strip() else ""
    if rc != 0:
        print(f"{JOLTEON} --backend {BACKEND or 'default'}: rc={rc} {first or log[-500:]}")
        return 1
    dev = render_device(log)
    if BACKEND in GPU_BACKENDS and dev.startswith("cpu"):
        print(f"{JOLTEON} --backend {BACKEND}: renderizó en CPU ({first})")
        return 1
    print(f"jolteon OK: {JOLTEON} | {first}")
    return 0


def select(frames, a):
    sel = frames
    if a.frames:
        lo, hi = (int(v) for v in a.frames.split(":"))
        sel = [fr for fr in sel if lo <= fr[0] < hi]
    if a.stride:
        k, n = (int(v) for v in a.stride.split(":"))
        sel = [fr for fr in sel if fr[0] % n == k]
    return sel


def run_final(ctx, a):
    """This worker's part of the final (or --test, --grain-test) frames."""
    fr = X.frames()
    if a.grain_test:
        g = grain_frames(ctx)
        sel = select(sorted({x for _s, frs, _m in g for x in frs}), a)
        k, n = (int(v) for v in a.stride.split(":")) if a.stride else (0, 1)
        extra = [grain_second(ctx, *mid) for j, (_s, _frs, mid) in enumerate(g) if j % n == k]
    else:
        sel = select([fr[i] for i in TEST_FRAMES] if ctx["test"] else fr, a)
        extra = []
    return render_jobs(ctx, [frame_job(ctx, i, t) for i, t in sel] + extra)


# ----------------------------------------------------------------------------- video checks

def fade_chain():
    return f"fade=t=in:st=0:d={FADE_IN},fade=t=out:st={X.DURATION - FADE_OUT:.3f}:d={FADE_OUT}"


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def gblur(a, sigma=1.5):
    """Separable Gaussian blur of a 2-D float array (edges extended)."""
    r = int(3 * sigma + 0.5)
    x = np.arange(-r, r + 1, dtype=np.float64)
    k = np.exp(-x * x / (2 * sigma * sigma))
    k /= k.sum()
    p = np.pad(a, r, mode="edge")
    h, w = a.shape
    tmp = sum(k[i] * p[i:i + h, :] for i in range(2 * r + 1))
    return sum(k[i] * tmp[:, i:i + w] for i in range(2 * r + 1))


def grain_hf(png):
    """(high-pass residual, gradient of the low-pass) of a frame's grey levels (0-255): in
    flat areas the residual is the grain (measured: its RMS equals the seed-to-seed noise)."""
    g = np.asarray(Image.open(png).convert("RGB"), dtype=np.float64).mean(axis=2)
    lo = gblur(g)
    gy, gx = np.gradient(lo)
    return g - lo, np.hypot(gx, gy)


def hf_change(a, b, flat_max=2.0):
    """RMS change of the high-pass residual between two frames, on pixels flat in both."""
    flat = (a[1] < flat_max) & (b[1] < flat_max)
    if flat.mean() < 0.02:
        return float("nan"), float("nan")
    return (math.sqrt(float(((b[0] - a[0])[flat] ** 2).mean())),
            math.sqrt(float((a[0][flat] ** 2).mean())))


def grain_by_shot(frames_dir, frames):
    """{shot: (median HF change frame to frame, max, median HF amplitude, pairs)} over the
    consecutive frame pairs of each shot that are in `frames`."""
    have = {i: t for i, t in frames}
    out = {}
    prev_i, prev = None, None
    for i, t in frames:
        if i + 1 in have and shot_at(t) is shot_at(have[i + 1]):
            a = prev if prev_i == i else grain_hf(os.path.join(frames_dir, f"f{i:04d}.png"))
            b = grain_hf(os.path.join(frames_dir, f"f{i + 1:04d}.png"))
            prev_i, prev = i + 1, b
            ch, amp = hf_change(a, b)
            if not math.isnan(ch):
                out.setdefault(shot_at(t)["name"], []).append((ch, amp))
    return {k: (float(np.median([c for c, _a in v])), max(c for c, _a in v),
                float(np.median([a_ for _c, a_ in v])), len(v)) for k, v in out.items()}


def ffprobe(mp4):
    r = run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
             "stream=codec_type,codec_name,profile,width,height,r_frame_rate,pix_fmt,color_space,"
             "color_primaries,color_transfer,color_range,nb_frames,nb_read_frames:format=duration",
             "-of", "json", mp4])
    if r.returncode != 0:
        raise RenderError(f"ffprobe {mp4}: {r.stderr[-500:]}")
    return json.loads(r.stdout)


def psnr_frames(mp4, seq_dir, fades, work_dir):
    """Per-frame PSNR (dB) of the decoded MP4 against the PNG frames as encoded (fades too)."""
    ref = (fade_chain() + "," if fades else "") + "format=rgb24"
    lavfi = ("[0:v]scale=in_color_matrix=bt709:in_range=tv,format=rgb24[a];"
             f"[1:v]{ref}[b];[a][b]psnr=stats_file=psnr.log")
    r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", os.path.abspath(mp4),
             "-framerate", str(X.FPS), "-i", os.path.join(os.path.abspath(seq_dir), "f%04d.png"),
             "-lavfi", lavfi, "-f", "null", "-"], cwd=work_dir)
    if r.returncode != 0:
        raise RenderError(f"ffmpeg psnr: {r.stderr[-800:]}")
    vals = []
    for line in open(os.path.join(work_dir, "psnr.log")):
        m = re.search(r"psnr_avg:(\S+)", line)
        if m:
            vals.append(float(m.group(1)) if m.group(1) != "inf" else math.inf)
    return vals


def mp4_frames(mp4, picks, out_dir, frame_ids):
    """Frames taken from the MP4 itself: picks = [(sequence index, label)] -> {index: png}
    (named after the video's frame numbers, frame_ids[index])."""
    os.makedirs(out_dir, exist_ok=True)
    for p in glob.glob(os.path.join(out_dir, "mp4_*.png")):
        os.remove(p)
    idx = sorted({k for k, _l in picks})
    sel = "select=" + "+".join(f"eq(n\\,{k})" for k in idx)
    r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", mp4, "-vf", sel,
             "-fps_mode", "passthrough", os.path.join(out_dir, "mp4_tmp_%03d.png")])
    if r.returncode != 0:
        raise RenderError(f"ffmpeg select: {r.stderr[-800:]}")
    paths = {}
    for n, k in enumerate(idx):
        src = os.path.join(out_dir, f"mp4_tmp_{n + 1:03d}.png")
        dst = os.path.join(out_dir, f"mp4_f{frame_ids[k]:04d}.png")
        if os.path.exists(src):
            os.replace(src, dst)
            im = Image.open(dst).convert("RGB")
            w, h = im.size                  # the centre at 2x, nearest: grain, edges, steps
            im.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4)).resize((w, h), Image.NEAREST).save(
                dst[:-4] + "_crop2x.png")
            paths[k] = dst
    return paths


def csv_rows(root):
    rows = []
    for p in sorted(glob.glob(os.path.join(root, "log.w*.csv"))):
        with open(p, newline="") as fh:
            rows += list(csv.DictReader(fh))
    return rows


def finalize(ctx):
    """Encode the MP4 once every frame is current, then the video checks -> report."""
    fr = X.frames()
    frames = [fr[i] for i in TEST_FRAMES] if ctx["test"] else fr
    keys, missing = {}, []
    for i, t in frames:
        keys[i] = frame_key(final_texts(t, ctx))
        if not done(os.path.join(ctx["frames"], f"f{i:04d}.png"), keys[i]):
            missing.append(i)
    if missing:
        print(f"faltan {len(missing)} de {len(frames)} cuadros (o son de otra opción / backend), "
              f"p. ej. f{missing[0]:04d}: no codifico.  Corré el render y volvé a probar.")
        return 2
    os.makedirs(ctx["check"], exist_ok=True)
    if ctx["test"]:                         # the 3 test frames as a sequence f0000.. (no fades)
        seq = os.path.join(ctx["root"], "seq")
        shutil.rmtree(seq, ignore_errors=True)
        os.makedirs(seq)
        for n, (i, _t) in enumerate(frames):
            shutil.copyfile(os.path.join(ctx["frames"], f"f{i:04d}.png"), os.path.join(seq, f"f{n:04d}.png"))
    else:
        seq = ctx["frames"]
    for crf in CRFS:                        # crf 16; lower only if the MP4 misses PSNR_MIN
        encode(seq, ctx["mp4"], fades=not ctx["test"], keys=[0.0] if ctx["test"] else None, crf=crf)
        ps = psnr_frames(ctx["mp4"], seq, fades=not ctx["test"], work_dir=ctx["check"])
        mean = float(np.mean([min(p, 100.0) for p in ps])) if ps else float("nan")
        print(f"crf {crf}: PSNR medio {mean:.2f} dB", flush=True)
        if mean >= PSNR_MIN:
            break
    lines, fails, warns = verify(ctx, frames, keys, seq, ps, crf)
    if not ctx["test"]:
        contact_sheet(ctx["frames"], os.path.join(VIDEO, "final_sheet.png"))
        shots_sheet(ctx["frames"], os.path.join(VIDEO, "final_shots.png"))
        lines.append(f"   hojas de los PNG: {os.path.relpath(os.path.join(VIDEO, 'final_sheet.png'), ROOT)}, "
                     f"{os.path.relpath(os.path.join(VIDEO, 'final_shots.png'), ROOT)}")
    verdict = "FALLA: " + "; ".join(fails) if fails else "OK"
    lines += ["", f"RESULTADO: {verdict}"] + [f"AVISO: {w}" for w in warns] + [
        "Esto son verificaciones automáticas: no reemplazan mirar el video.  Abrí las imágenes "
        f"de {os.path.relpath(ctx['check'], ROOT)}/ (cuadros sacados del MP4, enteros y al 2x) "
        "y la hoja de contactos."]
    text = "\n".join(lines) + "\n"
    open(ctx["report"], "w").write(text)
    print(text + f"-> {os.path.relpath(ctx['report'], ROOT)}", flush=True)
    return 1 if fails else 0


def verify(ctx, frames, keys, seq, ps, crf):
    """The video checks of rendering-animations-with-jolteon / directing-videos (ps: the
    per-frame PSNR of the MP4 as encoded, at x264 crf `crf`)."""
    mp4, res, n = ctx["mp4"], ctx["res"], len(frames)
    fails, warns = [], []
    L = [f"Verificación de {os.path.relpath(mp4, ROOT)} ({time.strftime('%Y-%m-%d %H:%M')}), opción "
         f"{ctx['option']}, backend {BACKEND or 'default'}", ""]
    L.append("1. Mecánica (explode.py): vueltas = recorrido hasta soltarse / paso; subida = vueltas x paso")
    L += ["   " + line for line in X.mechanics_report()]

    info = ffprobe(mp4)
    vs = [s for s in info["streams"] if s.get("codec_type") == "video"]
    au = [s for s in info["streams"] if s.get("codec_type") == "audio"]
    v = vs[0] if vs else {}
    dur = float(info.get("format", {}).get("duration", "nan"))
    nread = int(v.get("nb_read_frames", 0) or 0)
    L += ["", "2. Archivo (ffprobe, decodificado entero)",
          f"   {v.get('codec_name')} {v.get('profile')} {v.get('width')}x{v.get('height')} "
          f"{v.get('r_frame_rate')} fps {v.get('pix_fmt')} {v.get('color_space')}/{v.get('color_primaries')}/"
          f"{v.get('color_transfer')} rango {v.get('color_range')} | {nread} cuadros, {dur:.3f} s | "
          + ("sin sonido" if not au else f"{len(au)} pistas de audio")]
    want = [("video", len(vs) == 1), ("h264", v.get("codec_name") == "h264"),
            (f"{res[0]}x{res[1]}", (v.get("width"), v.get("height")) == res),
            (f"{X.FPS} fps", v.get("r_frame_rate") == f"{X.FPS}/1"),
            ("yuv420p", v.get("pix_fmt") == "yuv420p"), ("bt709", v.get("color_space") == "bt709"),
            (f"{n} cuadros", nread == n), (f"{n / X.FPS:.3f} s", abs(dur - n / X.FPS) < 0.5 / X.FPS)]
    bad = [w for w, ok in want if not ok]
    L.append("   " + ("OK" if not bad else "NO coincide: " + ", ".join(bad)))
    fails += [f"archivo: {', '.join(bad)}"] if bad else []

    fin = [min(p, 100.0) for p in ps]
    mean = float(np.mean(fin)) if fin else float("nan")
    worst = sorted(range(len(fin)), key=lambda k: fin[k])[:5]
    L += ["", "3. Fidelidad del encode (MP4 decodificado contra los PNG tal como se codificaron, "
              "fundidos incluidos)",
          f"   crf {crf}: PSNR medio {mean:.2f} dB (mín. pedido {PSNR_MIN:.0f}), {len(ps)} cuadros comparados; "
          f"peores: " + ", ".join(f"f{frames[k][0]:04d} {fin[k]:.1f}" for k in worst)]
    if len(ps) != n or not mean >= PSNR_MIN:
        fails.append(f"PSNR {mean:.1f} dB / {len(ps)} de {n} cuadros")

    sheet = os.path.join(ctx["sheets"], "final_mp4_sheet.png" if not ctx["test"] else "test_mp4_sheet.png")
    every = 12 if n >= 60 else 1
    cols = 5 if n >= 60 else n
    trows = max(1, -(-n // every // cols))
    r = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", mp4, "-vf",
             f"select=not(mod(n\\,{every})),scale=426:-1,tile={cols}x{trows}", "-frames:v", "1", sheet])
    L += ["", f"4. Hoja de contactos del MP4 (1 de cada {every} cuadros): "
              + (os.path.relpath(sheet, ROOT) if r.returncode == 0 else f"ERROR {r.stderr[-300:]}")]

    seq_of = {i: k for k, (i, _t) in enumerate(frames)}
    picks = []
    for c in CUTS:                          # the two frames either side of each cut
        before = [i for i, t in frames if t < c]
        after = [i for i, t in frames if t >= c]
        if before and after and before[-1] + 1 == after[0]:
            picks += [(seq_of[before[-1]], f"antes del corte {c:.2f} s"),
                      (seq_of[after[0]], f"después del corte {c:.2f} s")]
    blur = [(motion(t, shot_at(t), res)[0], i) for i, t in frames]
    fast = max(blur)[1]
    picks += [(seq_of[fast], f"movimiento más rápido ({max(blur)[0]:.0f} px en el obturador)"),
              (seq_of[frames[-1][0]], "pose final")]
    if ctx["test"]:
        picks += [(k, "cuadro de prueba") for k in range(n)]
    paths = mp4_frames(mp4, picks, ctx["check"], [i for i, _t in frames])
    labels = {}
    for k, label in picks:
        if label not in labels.setdefault(k, []):
            labels[k].append(label)
    L += ["", "5. Cuadros sacados del MP4 (enteros y el centro al 2x), para mirarlos:"]
    for k in sorted(labels):
        p = paths.get(k)
        L.append(f"   f{frames[k][0]:04d} {frames[k][1]:6.3f} s {shot_at(frames[k][1])['name']}: "
                 f"{'; '.join(labels[k])} -> " + (os.path.relpath(p, ROOT) if p else "NO SE PUDO EXTRAER"))
        if not p:
            fails.append(f"no se pudo extraer f{frames[k][0]:04d} del MP4")

    g = grain_by_shot(ctx["frames"], frames)
    L += ["", "6. Estabilidad del grano (cámara en movimiento: no hay cuadros quietos que deban ser "
              "idénticos).  Cambio del grano de un cuadro al siguiente, en zonas lisas (residuo "
              f"pasa-altos), niveles de 255, mediana por plano; aviso > {GRAIN_WARN:.0f}"]
    for s in SHOTS:
        if s["name"] in g:
            med, mx, amp, npairs = g[s["name"]]
            flag = "OK" if med <= GRAIN_WARN else "AVISO: grano inestable, subí los spp de este plano (opción B)"
            L.append(f"   {s['name']}: {med:.2f} (máx {mx:.2f}, {npairs} pares), amplitud del grano {amp:.2f} -> {flag}")
            if med > GRAIN_WARN:
                warns.append(f"grano {s['name']} {med:.2f} niveles por cuadro")
    if not g:
        L.append("   (no hay pares de cuadros consecutivos)")

    rows = [r_ for r_ in csv_rows(ctx["root"]) if re.match(r"f\d+$", r_.get("frame", ""))
            and r_.get("frame_key") == keys.get(int(r_["frame"][1:]))]
    devs = sorted({r_["device"] for r_ in rows if r_.get("device")})
    chk = {}
    for r_ in rows:
        for c in r_["checks_failed"].split():
            chk.setdefault(c, set()).add(r_["shot"])
    secs = sum(float(r_["seconds"]) for r_ in rows)
    L += ["", f"7. Render: dispositivo {', '.join(devs) or '?'}; {len(rows)} cuadros con registro, "
              f"{fmt_h(secs)} de render sumando procesos"]
    if len(devs) > 1:
        warns.append(f"cuadros renderizados en dispositivos distintos: {', '.join(devs)}")
    for c, shots in sorted(chk.items()):
        exp = "esperado (planos cerrados, ver README)" if c in EXPECTED_CHECKS else "REVISAR"
        L.append(f"   strict {c}: en {', '.join(sorted(shots))} -> {exp}")
        if c not in EXPECTED_CHECKS:
            warns.append(f"strict {c} en {', '.join(sorted(shots))}")
    L.append("   El ruido (NOISE_OK) no se exige: con cámara en movimiento no se alcanza a estos spp.")
    return L, fails, warns


def grain_report(ctx):
    """The moving-camera grain test: per shot, frame-to-frame grain change over its test
    frames, grain amplitude from two seeds, and the measured render time -> ETA."""
    g = grain_frames(ctx)
    rows = csv_rows(ctx["root"])
    keyrow = {r_["frame_key"]: r_ for r_ in rows}
    L = [f"Prueba de grano (opción {ctx['option']}, backend {BACKEND or 'default'}, "
         f"{ctx['res'][0]}x{ctx['res'][1]}): {GRAIN_FRAMES} cuadros seguidos por plano + el del medio "
         "con otras semillas.  Niveles de 255 en zonas lisas; el criterio es cambio por cuadro "
         f"< 1-2 (aviso > {GRAIN_WARN:.0f})."]
    tot_one, missing, warns, untimed = 0.0, 0, [], []
    for s, frs, (mi, mt) in g:
        jobs = [frame_job(ctx, i, t) for i, t in frs]
        j2 = grain_second(ctx, mi, mt)
        if not all(done(j[4], j[5]) for j in jobs + [j2]):
            missing += 1
            L.append(f"  {s['name']}: incompleto")
            continue
        gs = grain_by_shot(ctx["frames"], frs).get(s["name"])
        a = grain_hf(os.path.join(ctx["frames"], f"f{mi:04d}.png"))
        b = grain_hf(j2[4])
        ch, _amp = hf_change(a, b)
        sigma = ch / math.sqrt(2.0)          # two independent seeds: difference = sqrt(2) sigma
        sec = [float(keyrow[j[5]]["seconds"]) for j in jobs if j[5] in keyrow and
               int(keyrow[j[5]]["cached_subs"] or 0) == 0]
        per = float(np.mean(sec)) if sec else float("nan")
        p = shot_plan(ctx, s)
        tot_one += per * p["frames"] if sec else 0.0
        if not sec:                         # its test frames resumed from cached sub-renders
            untimed.append(s["name"])
        verdict = "OK" if gs and gs[0] <= GRAIN_WARN else "AVISO: subí los spp de este plano"
        if not (gs and gs[0] <= GRAIN_WARN):
            warns.append(s["name"])
        L.append(f"  {s['name']}: cambio por cuadro {gs[0]:.2f} (máx {gs[1]:.2f}) | grano (2 semillas) "
                 f"{sigma:.2f} | {p['n']}x{p['spp']} spp | {per:.0f} s/cuadro -> {verdict}" if gs else
                 f"  {s['name']}: sin pares medibles")
    if missing:
        L.append(f"{missing} planos incompletos: corré la prueba de nuevo (retoma).")
    else:
        L.append(f"Tiempo medido para el video entero con esta opción: {'más de ' if untimed else '~'}"
                 f"{fmt_h(tot_one)} en un proceso" + (f" (sin contar {', '.join(untimed)}: sus cuadros se "
                                                      "retomaron de sub-renders guardados)" if untimed else "")
                 + "; con --jobs N en paralelo, algo menos; los cuadros de esta prueba ya cuentan.")
        L.append("Resultado: " + ("OK, podés renderizar el resto." if not warns else
                                  f"grano alto en {', '.join(warns)}: probá --option B."))
    text = "\n".join(L) + "\n"
    out = os.path.join(VIDEO, "final_grain_test.txt") if not ctx["test"] else os.path.join(ctx["root"], "grain_test.txt")
    open(out, "w").write(text)
    print(text + f"-> {os.path.relpath(out, ROOT)}", flush=True)
    return 0 if not missing else 2


# ----------------------------------------------------------------------------- checks

def threads_check(res=OUT_RES):
    """Motion against the mechanism (explode.mechanics_report, from the frames the video has),
    the shot list and the final render plan (option A)."""
    print("mechanics (explode.py):")
    for line in X.mechanics_report():
        print("  " + line)
    print("shots:")
    for line in shot_table():
        print("  " + line)
    print_plan(run_ctx(False, "A"))


# ----------------------------------------------------------------------------- main

def _on_signal(signum, _frame):
    raise SystemExit(128 + signum)          # subprocess.run kills the jolteon child on the way out


def run_animatic(a):
    res = (480, 270)
    kind_dir = os.path.join(VIDEO, "animatic")
    frames_dir, subs_dir = os.path.join(kind_dir, "frames"), os.path.join(kind_dir, "subs")
    for d in (frames_dir, subs_dir):
        os.makedirs(d, exist_ok=True)
    frames = X.frames()
    warn = framing(frames)
    for w_ in warn[:40]:
        print("!! framing:", w_)
    if a.framing:
        print(f"framing: {len(warn)} frames violate the {MARGIN:.1%} margin")
        return 0
    if not a.encode_only:
        for i, t in select(frames, a):
            texts = animatic_jobs(t, res)
            dst = os.path.join(frames_dir, f"f{i:04d}.png")
            if not done(dst, text_key(texts)):
                r = render_average(f"f{i:04d}", texts, dst, text_key(texts), subs_dir, "video_frame.jolt")
                print(f"f{i:04d} t={t:.3f} {shot_at(t)['name']} x{len(texts)} {r['seconds']:.0f}s"
                      + (f" checks: {r['bad']}" if r["bad"] else ""), flush=True)
    ready = [i for i, t in frames if done(os.path.join(frames_dir, f"f{i:04d}.png"),
                                          text_key(animatic_jobs(t, res)))]
    if len(ready) == len(frames):
        encode(frames_dir, os.path.join(VIDEO, "animatic.mp4"))
        contact_sheet(frames_dir, os.path.join(VIDEO, "animatic_sheet.png"))
        shots_sheet(frames_dir, os.path.join(VIDEO, "animatic_shots.png"))
    else:
        missing = sorted(set(i for i, _t in frames) - set(ready))
        print(f"{len(ready)}/{len(frames)} frames current in {frames_dir} (missing or stale, e.g. "
              f"f{missing[0]:04d}); encode when complete")
    return 0


def main():
    global WORKER, BACKEND, JOLTEON
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--still", type=float, default=None, help="one lookdev render at time t (s)")
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--spp", type=int, default=24)
    ap.add_argument("--tag", default="")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--animatic", action="store_true", help="480x270, 4 spp per shutter sample")
    ap.add_argument("--qa", action="store_true", help="strict single renders, one per second")
    ap.add_argument("--frames", default="", help="a:b frame range to render")
    ap.add_argument("--stride", default="", help="k:n -> this process is worker k of n (frames i %% n == k)")
    ap.add_argument("--encode-only", action="store_true", help="animatic: encode; final: = --finalize")
    ap.add_argument("--framing", action="store_true", help="only check the crop windows")
    ap.add_argument("--threads", action="store_true", help="only the thread / blur / plan check")
    ap.add_argument("--light", action="append", default=[], help="NAME=EV lookdev override")
    ap.add_argument("--light-kw", action="append", default=[], help="NAME:key=value override")
    ap.add_argument("--light-scale", action="append", default=[], help="NAME=k: dist and size x k")
    ap.add_argument("--mat", action="append", default=[], help="lookdev: LIBMAT:key=value")
    ap.add_argument("--add-light", action="append", default=[],
                    help="lookdev: NAME=az,el,dist,w,h,ev,temp,target_z (az rel. to hero camera)")
    g = ap.add_argument_group("final")
    g.add_argument("--option", default="A", help="spp per shot: A (default), B, C; E = A with 32 blur "
                                                 "sub-renders in S3 (also B+E, C+E)")
    g.add_argument("--backend", default=None, help="jolteon --backend: cpu, gpu (Metal / Vulkan), auto")
    g.add_argument("--jolteon", default=None, help="jolteon binary (default: $JOLTEON, else on the PATH)")
    g.add_argument("--final", action="store_true", help="render the final frames (default without "
                                                        "--animatic), then encode + check if complete")
    g.add_argument("--test", action="store_true", help=f"the final path on frames {TEST_FRAMES} at "
                                                       f"{TEST_RES[0]}x{TEST_RES[1]}, spp / 16 -> out/video/test")
    g.add_argument("--grain-test", action="store_true", help=f"{GRAIN_FRAMES} final frames per shot + "
                                                             "a second seed of each middle one, then the grain report")
    g.add_argument("--grain-report", action="store_true", help="only the grain report")
    g.add_argument("--finalize", action="store_true", help="encode the MP4 + video checks")
    g.add_argument("--progress", action="store_true", help="frames done / ETA of the running workers")
    g.add_argument("--workers", type=int, default=0, help="with --progress: how many workers were started")
    g.add_argument("--plan", action="store_true", help="sub-renders and spp per shot")
    g.add_argument("--prepare", action="store_true", help="check inputs, clean temp files, plan")
    g.add_argument("--probe", action="store_true", help="one tiny render with this jolteon / backend")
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
    WORKER = ".w" + (a.stride.split(":")[0] if a.stride else "0")
    BACKEND = a.backend
    if a.jolteon:
        JOLTEON = a.jolteon
    if not os.path.exists(os.path.join(OUT, "moka.eval.txt")):
        raise SystemExit("falta out/moka.eval.txt (cajas de las piezas, de `sculta eval`): está en git, "
                         "`git checkout -- out/moka.eval.txt`, o regeneralo con ./build.sh")
    try:
        return dispatch(a)
    except RenderError as e:
        print(f"ERROR: {e}", flush=True)
        return 1


def dispatch(a):
    if a.threads:
        threads_check()
        return 0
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
        return 0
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
        return 0
    if a.animatic:
        return run_animatic(a)
    ctx = run_ctx(a.test, a.option)
    if a.probe:
        return probe(ctx)
    if a.plan:
        print_plan(ctx)
        return 0
    if a.progress:
        return progress(ctx, a.workers)
    if a.prepare:
        return prepare(ctx)
    if a.framing:
        warn = framing(X.frames(), ctx["res"])
        for w_ in warn[:40]:
            print("!! framing:", w_)
        print(f"framing: {len(warn)} frames violate the {MARGIN:.1%} margin")
        return 0
    if a.grain_report:
        return grain_report(ctx)
    if a.finalize or a.encode_only:
        return finalize(ctx)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _on_signal)
    rc = run_final(ctx, a)
    if rc or a.stride or a.frames:          # workers: render_local.sh encodes and checks at the end
        return rc
    return grain_report(ctx) if a.grain_test else finalize(ctx)


if __name__ == "__main__":
    sys.exit(main())
