#!/usr/bin/env python3
"""Disassembly video of the moka pot: choreography (explode.py) -> per-frame .jolt -> jolteon (pt) -> motion blur ->
grade -> ffmpeg.

Jolteon has no animation command, so every frame is its own still: explode.py owns the poses of every GLB node as a
function of time, this script owns the camera (a slow auto-framed orbit plus three close-up cut-ins for the small
parts), emits one .jolt per frame (materials only through materials.py), renders K sub-frames per frame for motion blur
(averaged in linear light), logs every strict check per frame, and encodes the PNG sequence with ffmpeg.

  make_video.py --plan                              timeline, exploded layout, shots, framing check, sub-frame counts
  make_video.py --frame N [--res WxH] [--spp S]     render output frame N (-> out/video/test/)
  make_video.py --anim [--every N --from A]         animatic: 480x270, pt, 4 spp, every frame -> out/video/anim/
  make_video.py --render [--from A] [--to B]        final frames -> out/video/frames/f%04d.png (resumable) + frames.csv
  make_video.py --sheet DIR OUT [--every N]         contact sheet of every Nth PNG in DIR
  make_video.py --encode [--out FRAMES_DIR] [--video X.mp4] [--crf N]   grade + ffmpeg -> renders/disassembly.mp4
  make_video.py --verify X.mp4                      decode the mp4: PSNR vs the graded frames, temporal stability
Everything runs from out/video (absolute paths inside the .jolt).
"""
import argparse
import csv
import glob
import math
import os
import re
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import explode as E            # noqa: E402
import make_env as ENV         # noqa: E402
import materials as M          # noqa: E402
import params as P             # noqa: E402
from explode import HOLD0, T, chain_matrix, chains, clamp01, seg, smooth, smoother, state   # noqa: E402

OUT = os.path.join(ROOT, "out")
VID = os.path.join(OUT, "video")
REN = os.path.join(ROOT, "renders")
GLB = os.path.join(OUT, "moka.glb")
n = M._n

FPS = 24
NFRAMES = int(round(E.DURATION * FPS))
FOV_V = 20.0                       # vertical field of view (deg), constant: a long lens compresses the stack
ASPECT = 16 / 9
MARGIN = 0.085                     # free border around the posed assembly in the wide shot (fraction of the half-frame)
SHUTTER = 0.5                      # shutter angle 180 deg: exposure = half a frame interval
MIN_SUB_SPP = 12                   # a sub-frame never gets fewer samples than this (the denoiser darkens dark surfaces below ~8)
SUB_PX = 4.0                       # max distance (px) between neighbouring sub-frame exposures of the fastest corner
KMAX = 8                           # max sub-frames per output frame
CTX_MIN = 8                        # floor of the focus() context spp of a sub-frame (see render_frame)
HIDDEN = ("funnel", "filter_plate", "gasket", "handle_rivet", "rivet_0", "rivet_1", "hinge_pin", "valve",
          "lid_screw", "bracket", "handle")    # hero(false): hidden or tiny at some point of the film (strict VIS_OK)


def tm_of(f):
    """Motion-clock time (explode.py) of output frame f: the film starts HOLD0 seconds before the first move."""
    return f / FPS - HOLD0


F_END = int(math.ceil((E.END + HOLD0) * FPS - 1e-9))      # first frame of the closing hold (all moves done, no cut-in)


def hold_key(f):
    """The frame that is actually rendered for output frame f.  While nothing moves and the camera is at rest (the opening
    hold, the closing hold, and the seconds of a cut-in before and after its action) the pictures are identical, so they
    share ONE render (bit-identical by construction).  Everything else renders itself."""
    tm = tm_of(f)
    if tm <= 1e-9:
        return 0
    sh = shot_at(tm)
    if tm >= E.END - 1e-9 and sh is None:
        return F_END
    if sh is not None:                         # a cut-in rests (camera and part) before and after its action
        if tm <= sh["act"][0] + 1e-9:
            return int(math.ceil((sh["t"][0] + HOLD0) * FPS - 1e-9))
        if tm >= sh["act"][1] - 1e-9:
            return int(math.ceil((sh["act"][1] + HOLD0) * FPS - 1e-9))
    return f


def fill_holds(outdir, tag="f", csv_path=None):
    """Copy the held render to every frame that shares it (atomic copies).  Returns the number of copies made."""
    import shutil
    n_copied = 0
    rows = {}
    if csv_path and os.path.exists(csv_path):
        with open(csv_path, newline="") as fh:
            rows = {int(r["frame"]): r for r in csv.DictReader(fh)}
    for f in range(NFRAMES):
        k = hold_key(f)
        if k == f:
            continue
        src, dst = os.path.join(outdir, f"{tag}{k:04d}.png"), os.path.join(outdir, f"{tag}{f:04d}.png")
        if os.path.exists(dst) or not os.path.exists(src):
            continue
        tmp = dst + ".part"
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
        n_copied += 1
        if csv_path and k in rows and f not in rows:
            r = rows[k]
            with open(csv_path, "a", newline="") as fh:
                csv.writer(fh).writerow([f, f"{f / FPS:.3f}", f"{tm_of(f):.3f}", f"hold (copy of f{k:04d})", 0, "0.0",
                                         r["noise_p95_max"], r["black_pct_max"], r["blown_pct_max"], r["clip_px_max"],
                                         r["nan_px_max"], r["strict_failures_other_than_noise"]])
    return n_copied


# ----------------------------------------------------------------------------- node bounds (Jolteon world, Z-up, m)
def node_boxes(path=GLB):
    js = M.read_glb_json(path)
    out = {}
    for nd in js["nodes"]:
        if "mesh" not in nd:
            continue
        mn, mx = np.full(3, 1e9), np.full(3, -1e9)
        for prim in js["meshes"][nd["mesh"]]["primitives"]:
            acc = js["accessors"][prim["attributes"]["POSITION"]]
            mn, mx = np.minimum(mn, acc["min"]), np.maximum(mx, acc["max"])
        t = np.array(nd.get("translation", [0, 0, 0]), float)
        qx, qy, qz, qw = nd.get("rotation", [0, 0, 0, 1])
        r = np.array([[1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
                      [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
                      [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)]])
        corners = np.array([[x, y, z] for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])])
        w = corners @ r.T + t
        out[nd["name"]] = np.stack([w[:, 0], -w[:, 2], w[:, 1]], axis=1)     # glTF Y-up -> Jolteon Z-up
    return out


BOXES = None


def boxes():
    global BOXES
    if BOXES is None:
        BOXES = node_boxes()
    return BOXES


def posed_points(st, nodes=None):
    """node -> (8,3) world corners of its bounding box at this state."""
    ch = chains(st)
    pts = {}
    for nm, bx in boxes().items():
        if nodes is not None and nm not in nodes:
            continue
        m = chain_matrix(ch.get(nm, []))
        pts[nm] = (np.c_[bx, np.ones(8)] @ m.T)[:, :3]
    return pts


# ----------------------------------------------------------------------------- camera
AZ0, AZ1 = -34.0, -8.0             # wide orbit; the strip ring (make_env.VIDEO_BOXES) was searched on -38..-8 (+ k x 45 deg)


def az_el(tm):
    """Wide shot: the orbit starts with the first move and comes to rest with the last one (smoother ease at both ends), so
    the opening and closing holds are fixed-camera, fixed-pose frames; elevation rises while the stack grows."""
    tc = min(max(tm, 0.0), E.END)
    return AZ0 + (AZ1 - AZ0) * smoother(tc / E.END), 8.5 + 11.5 * smooth(seg(tc, 1.5, 7.0))


def view_basis(az, el):
    a, e = math.radians(az), math.radians(el)
    pos_dir = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    f = -pos_dir
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return pos_dir, f, r, u


def fit_frame(pts, az, el, margin=MARGIN):
    """Target + distance that keep every posed box corner inside the frame with `margin`."""
    allp = np.concatenate(list(pts.values()))
    pos_dir, f, r, u = view_basis(az, el)
    tv, th = math.tan(math.radians(FOV_V) / 2), math.tan(math.radians(FOV_V) / 2) * ASPECT
    tgt = (allp.min(0) + allp.max(0)) / 2
    for _ in range(4):
        rel = allp - tgt
        uu, rr = rel @ u, rel @ r
        tgt = tgt + u * (uu.max() + uu.min()) / 2 + r * (rr.max() + rr.min()) / 2
    rel = allp - tgt
    uu, rr, ww = rel @ u, rel @ r, rel @ f
    d = max(((np.abs(uu) / (tv * (1 - margin))) - ww).max(), ((np.abs(rr) / (th * (1 - margin))) - ww).max())
    return tgt, d


def gauss(series, sigma_frames):
    k = int(4 * sigma_frames) + 1
    x = np.arange(-k, k + 1)
    w = np.exp(-0.5 * (x / sigma_frames) ** 2)
    w /= w.sum()
    pad = np.pad(series, ((k, k),) + ((0, 0),) * (series.ndim - 1), mode="edge")
    out = np.zeros_like(series, dtype=float)
    for i, wi in zip(x, w):
        out += wi * pad[k + i:k + i + len(series)]
    return out


def maxfilter(series, half):
    out = series.copy()
    for i in range(len(series)):
        out[i] = series[max(0, i - half):i + half + 1].max()
    return out


_CAM = None


def camera_track():
    """Wide shot: per-time (target, dist) on a fine grid (4 samples per frame) over the motion (0..END), smoothed +
    framing-safe.  Outside that interval the camera is clamped, i.e. at rest."""
    global _CAM
    if _CAM is not None:
        return _CAM
    ts = np.arange(0.0, E.END + 1e-9, 1 / (FPS * 4))          # the camera is at rest before 0 and after END
    raw_t, raw_d = [], []
    for t in ts:
        az, el = az_el(t)
        tgt, d = fit_frame(posed_points(state(t)), az, el)
        raw_t.append(tgt)
        raw_d.append(d)
    raw_t, raw_d = np.array(raw_t), np.array(raw_d)
    sig = 0.45 * FPS * 4
    win = int(0.55 * FPS * 4)
    d_s = gauss(maxfilter(raw_d, win)[:, None], sig)[:, 0]
    t_s = gauss(raw_t, sig * 0.9)
    # smoothing can lag a fast-growing assembly: push the distance back out wherever the raw requirement exceeds it
    # (with 3 % extra) and smooth again, so the framing margin holds at every frame
    for _ in range(6):
        d_s = gauss(np.maximum(d_s, raw_d * 1.03)[:, None], sig * 0.35)[:, 0]
    _CAM = (ts, t_s, d_s, raw_t, raw_d)
    return _CAM


# Cut-in shots.  The hinge pin (10 px wide), the lid screw (12 px) and the valve (20 px) are too small in the wide frame,
# so each gets its own closer shot from the side that shows its motion (side views of axis-parallel moves), cut in for the
# length of the move.  Azimuths are the wide orbit's (-38..-8) plus multiples of 45 deg: the four facet-reflection
# directions are the same set, so the strip ring (make_env.VIDEO_BOXES) lights these shots the same way.
# A shot's target and distance are fitted once on the posed boxes of its nodes over the whole interval, then a slow
# push-in; the nodes listed stay inside the frame, everything else may be cut by it.
SHOTS = [
    dict(name="pin", t=(T["pin"][0] - 0.25, T["pin"][1] + 0.35), act=T["pin"], az=78.0, el=24.0, drift=-5.0,
         nodes=("hinge_pin", "bracket"), margin=0.16, push=0.05),
    dict(name="knob", t=(T["knob"][0] - 0.25, T["knob"][1] + 0.35), act=T["knob"], az=-20.0, el=10.0, drift=6.0,
         nodes=("lid", "lid_knob", "lid_screw"), margin=0.14, push=0.04),
    dict(name="valve", t=(T["valve"][0] - 0.25, E.END), act=T["valve"], az=-62.0, el=12.0, drift=5.0,
         nodes=("valve",), margin=0.30, push=0.04),
    # closing view of the exploded pose.  The wide orbit ends at az -8, where the valve's 50 mm travel is along the line of
    # sight (it would look installed), so the last hold is a three-quarter view from the azimuth the film opened on.
    dict(name="final", t=(E.END, E.END + 10.0), act=(E.END, E.END), az=-34.0, el=20.0, drift=0.0, nodes=E.NODES,
         margin=0.11, push=0.0),
]
_SHOT_FIT = {}


def shot_at(tm):
    for s in SHOTS:
        if s["t"][0] <= tm < s["t"][1]:
            return s
    return None


def shot_fit(s):
    if s["name"] not in _SHOT_FIT:
        pts = []
        for tt in np.linspace(s["t"][0], s["t"][1], 25):
            pts += list(posed_points(state(tt), s["nodes"]).values())
        _SHOT_FIT[s["name"]] = fit_frame({i: p for i, p in enumerate(pts)}, s["az"], s["el"], s["margin"])
    return _SHOT_FIT[s["name"]]


def camera_at(tm, shot=-1):
    """(az, el, target, distance) at motion-clock time tm; `shot` = the shot dict (or None for the wide shot) chosen
    for the whole frame, default: whatever shot tm falls in."""
    if shot == -1:
        shot = shot_at(tm)
    if shot is not None:
        tgt, d0 = shot_fit(shot)
        u = seg(tm, *shot["act"]) if shot["act"][1] > shot["act"][0] else 1.0   # drift and push-in run with the action; the camera rests before and after it
        az = shot["az"] + shot["drift"] * (u - 0.5)
        return az, shot["el"], tgt, d0 * (1.0 - shot["push"] * smooth(u))
    ts, t_s, d_s, _, _ = camera_track()
    az, el = az_el(tm)
    tgt = np.array([np.interp(tm, ts, t_s[:, i]) for i in range(3)])     # np.interp clamps outside [0, END]: camera at rest
    d = float(np.interp(tm, ts, d_s))
    return az, el, tgt, d


def project_check(tm, shot=-1):
    """Worst-case border (0 = centre .. 1 = edge) of the posed assembly (wide) or of the shot's nodes at time tm."""
    if shot == -1:
        shot = shot_at(tm)
    az, el, tgt, d = camera_at(tm, shot)
    pos_dir, f, r, u = view_basis(az, el)
    pos = tgt + pos_dir * d
    allp = np.concatenate(list(posed_points(state(tm), shot["nodes"] if shot else None).values()))
    rel = allp - pos
    w = rel @ f
    tv = math.tan(math.radians(FOV_V) / 2)
    return float(np.abs((rel @ u) / w / tv).max()), float(np.abs((rel @ r) / w / (tv * ASPECT)).max())


# ----------------------------------------------------------------------------- scene text
def mm3(v):
    return ", ".join(n(x) for x in v)


def op_dsl(ops):
    s = ""
    for kind, v in ops:
        if kind == "move" and max(abs(c) for c in v) < 1e-9:
            continue
        if kind == "rot" and max(abs(c) for c in v) < 1e-9:
            continue
        s += f" | {kind}({', '.join(f'{c:.6f}'.rstrip('0').rstrip('.') or '0' for c in v)})"
    return s


def pot_lines(st):
    pm = M.part_materials(GLB)
    ch = chains(st)
    L = [f'pot = import("{GLB}", as="moka")']
    for node in pm:
        if ch.get(node):
            body = op_dsl(ch[node])
            if body:
                L.append(f"{node} = {node}{body}")
    sb = (P.B_A_TOP - P.B_A_BOT) / P.B_Z_TOP
    sc = (P.C_A_TOP - P.C_A_BOT) / (P.C_Z_TOP - P.C_Z_BOT)
    rim_b = P.B_Z_TOP / 1000 - 0.0008
    rim_c = P.C_Z_TOP / 1000 - 0.0008
    group = {}
    for node, mats_ in pm.items():
        if node == "boiler":
            L.append(M.jolt_dual("boiler", "alu_polished", "alu_cast_raw", 0, 0, 0.0, P.B_A_BOT / 1000, sb, rim_z=rim_b))
        elif node == "collector":
            L.append(M.jolt_dual("collector", "alu_polished", "alu_cast_raw", 0, 0, P.C_Z_BOT / 1000 + st["coll_dz"],
                                 P.C_A_BOT / 1000, sc, rim_z=rim_c + st["coll_dz"], rot_deg=st["theta"]))
        elif node.startswith("rivet_"):
            group.setdefault(mats_[0], []).append(node)
        else:
            assert len(mats_) == 1, (node, mats_)
            L.append(M.jolt(node, mats_[0]))
    for mname, nodes in group.items():
        L.append(M.jolt_group("rivets", nodes, mname))
    for node in HIDDEN:                       # parts that are hidden or tiny at some point: strict VIS_OK is not about them
        if node in pm and not node.startswith("rivet_"):
            L.append(f"{node} = {node} | hero(false)")
    if group:
        L.append("rivets = rivets | hero(false)")
    return L


def jolt_text(tm, res, spp, seed, env_path, strict=False, adaptive=None, focus_ctx=0, shot=-1):
    st = state(tm)
    az, el, tgt, d = camera_at(tm, shot)
    pos_dir, f, r, u = view_basis(az, el)
    pos = tgt + pos_dir * d
    L = ["# generated by render/make_video.py -- do not edit by hand",
         f'rig = env("{env_path}", ev=0.0, rot={n(-az)}, bg_ev=0)',
         "floor = plane(30)",
         M.jolt("floor", "studio_floor"),
         "floor = floor | shadow_catcher(true)"]
    L += pot_lines(st)
    if focus_ctx:
        names = ",".join(M.part_materials(GLB))
        L.append(f'focus(parts="{names}", context_spp={focus_ctx}, dilate=2)')
    L.append(f"cam = camera(fov={n(FOV_V)}, pos=({mm3(pos)}), target=({mm3(tgt)}))")
    ad = f", adaptive={n(adaptive)}" if adaptive else ""
    L.append(f'render(engine="pt", res=({res[0]}, {res[1]}), spp={spp}, tone="agx_punchy", denoise="atrous", '
             f'seed={seed}, ev=0{ad}, strict={"true" if strict else "false"})')
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------- motion blur: how many sub-frames
def sub_count(f, res, kmax=None, sub_px=None):
    """Sub-frames needed so that neighbouring exposures are <= SUB_PX apart (max projected motion inside the shutter)."""
    kmax = kmax or KMAX
    sub_px = sub_px or SUB_PX
    t0 = tm_of(f)
    dt = SHUTTER / FPS
    shot = shot_at(t0)
    pa, pb = posed_points(state(t0 - dt / 2)), posed_points(state(t0 + dt / 2))
    az, el, tgt, d = camera_at(t0, shot)
    pos_dir, fw, r, u = view_basis(az, el)
    pos = tgt + pos_dir * d
    tv = math.tan(math.radians(FOV_V) / 2)

    def px(p):
        rel = p - pos
        w = rel @ fw
        return np.stack([(rel @ r) / w / (tv * ASPECT), (rel @ u) / w / tv], axis=1) * np.array([res[0], res[1]]) / 2

    worst = 0.0
    for nm in pa:
        worst = max(worst, np.linalg.norm(px(pa[nm]) - px(pb[nm]), axis=1).max())
    return max(1, min(kmax, int(math.ceil(worst / sub_px))))


# ----------------------------------------------------------------------------- rendering
_ENV_DONE = None


def env_file(force=False):
    """env_video.hdr: written atomically, and only when make_env.py is newer (several workers may run at once)."""
    global _ENV_DONE
    path = os.path.join(VID, "env_video.hdr")
    src = os.path.join(HERE, "make_env.py")
    stale = (not os.path.exists(path)) or os.path.getmtime(path) < os.path.getmtime(src)
    if (_ENV_DONE is None and stale) or force:
        os.makedirs(VID, exist_ok=True)
        tmp = f"{path}.{os.getpid()}.part"
        ENV.write_hdr(tmp, ENV.build_video())
        os.replace(tmp, path)
    _ENV_DONE = path
    return path


def parse_log(log):
    """Everything the strict oracle printed, per render: noise, exposure, clipping, failures (also with --no-strict)."""
    g = lambda pat: (re.search(pat, log) or [None, None])[1]
    fails = []
    m = re.search(r"strict_failures:\n((?:  - .*\n?)+)", log)
    if m:
        fails = [ln.strip()[2:] for ln in m.group(1).splitlines()]
    return dict(noise=float(g(r"noise_p95=([0-9.]+)") or -1), black=float(g(r"black=([0-9.]+)%") or -1),
                blown=float(g(r"blown=([0-9.]+)%") or -1), clip=int(g(r"clip=(\d+)") or 0), nan=int(g(r"nan=(\d+)") or 0),
                fails=fails)


def render_still(jolt_path, png, strict=False, extra=()):
    cmd = ["jolteon", "eval", jolt_path, "--out", png] + ([] if strict else ["--no-strict"]) + list(extra)
    t0 = time.time()
    r = subprocess.run(cmd, cwd=VID, capture_output=True, text=True)
    log = r.stdout + r.stderr
    if r.returncode != 0 or not os.path.exists(png):
        raise RuntimeError(f"jolteon failed for {jolt_path}:\n{log[-2500:]}")
    return time.time() - t0, log


def srgb_to_lin(a):
    a = a / 255.0
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - 0.055) * 255.0


def render_frame(f, res, spp, outdir, tag="f", kfix=None, seed0=7, strict=False, keep=False, focus_ctx=0):
    """Render output frame f with K sub-frames (total samples = spp), average in linear light -> PNG.
    Returns (png, K, seconds, [parsed log of every sub-render])."""
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    env = env_file()
    k = kfix or sub_count(f, res)
    spp_k = max(MIN_SUB_SPP, int(round(spp / k)))
    # the focus() context pixels (everything that never touches the pot) get focus_ctx samples in total, not per sub-frame:
    # they are the bulk of the cost of a sub-render, and K averaged sub-frames already add up
    ctx_k = max(min(CTX_MIN, focus_ctx), int(math.ceil(focus_ctx / k))) if focus_ctx else 0
    t0 = tm_of(f)
    shot = shot_at(t0)                        # one shot per frame: a cut never falls inside an exposure
    dt = SHUTTER / FPS
    acc = None
    stats = []
    for i in range(k):
        ts = t0 + ((i + 0.5) / k - 0.5) * dt if k > 1 else t0
        name = f"{tag}{f:04d}_{i}"
        jp = os.path.join(VID, "jolt", name + ".jolt")
        os.makedirs(os.path.dirname(jp), exist_ok=True)
        open(jp, "w").write(jolt_text(ts, res, spp_k, seed0 + i, env, strict=strict, focus_ctx=ctx_k, shot=shot))
        png = os.path.join(VID, "jolt", name + ".png")
        sec, log = render_still(jp, png, strict=strict)
        stats.append((sec, parse_log(log)))
        im = np.asarray(Image.open(png).convert("RGB"), dtype=np.float32)
        lin = srgb_to_lin(im)
        acc = lin if acc is None else acc + lin
        if not keep:
            os.remove(png)
            os.remove(jp)
    img = lin_to_srgb(acc / k)
    dst = os.path.join(outdir, f"{tag}{f:04d}.png")
    tmp = dst + ".part"
    Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8)).save(tmp, format="PNG")
    os.replace(tmp, dst)                      # atomic: a killed run never leaves a truncated frame that --render would skip
    return dst, k, sum(s[0] for s in stats), [s[1] for s in stats]


CSV_FIELDS = ["frame", "t_film", "t_motion", "shot", "K", "secs", "noise_p95_max", "black_pct_max", "blown_pct_max",
              "clip_px_max", "nan_px_max", "strict_failures_other_than_noise"]


def log_row(path, f, k, secs, shot, logs):
    new = not os.path.exists(path)
    other = sorted({x.split(":")[0] + (":" + x.split("'")[1] if "'" in x else "")
                    for lg in logs for x in lg["fails"] if not x.startswith("NOISE_OK")})
    with open(path, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(CSV_FIELDS)
        w.writerow([f, f"{f / FPS:.3f}", f"{tm_of(f):.3f}", shot["name"] if shot else "wide", k, f"{secs:.1f}",
                    max(lg["noise"] for lg in logs), max(lg["black"] for lg in logs), max(lg["blown"] for lg in logs),
                    max(lg["clip"] for lg in logs), max(lg["nan"] for lg in logs), "; ".join(other)])


# ----------------------------------------------------------------------------- commands
def cmd_plan():
    print(f"{NFRAMES} frames @ {FPS} fps = {E.DURATION:.2f} s (hold {E.HOLD0} + motion {E.END} + hold {E.HOLD1} + fade {E.FADE_OUT});"
          f"  fov_v={FOV_V}  wide margin={MARGIN}")
    print("phases (motion clock s -> film frame):")
    for k, (a, b) in sorted(T.items(), key=lambda kv: kv[1]):
        print(f"  {k:9s} {a:6.2f} .. {b:6.2f} s   frames {int(round((a + HOLD0) * FPS)):3d} .. {int(round((b + HOLD0) * FPS)):3d}")
    print("shots:")
    for s in SHOTS:
        tgt, d = shot_fit(s)
        f0, f1 = int(math.ceil((s["t"][0] + HOLD0) * FPS)), min(NFRAMES, int(math.ceil((s["t"][1] + HOLD0) * FPS)))
        worst = max(max(project_check(tm_of(f), s)) for f in range(f0, f1))
        print(f"  {s['name']:6s} frames {f0:3d}..{f1 - 1:3d}  az={s['az']:6.1f} el={s['el']:4.1f} dist={d:5.3f} "
              f"target=({tgt[0]*1000:6.1f},{tgt[1]*1000:6.1f},{tgt[2]*1000:6.1f}) worst border of {','.join(s['nodes'])}: {worst:.3f}")
    pts = posed_points(state(E.END))
    print("final layout (z min..max, mm; x extent):")
    for nm in sorted(pts, key=lambda k: pts[k][:, 2].min()):
        p = pts[nm]
        print(f"  {nm:13s} z {p[:,2].min()*1000:7.1f} .. {p[:,2].max()*1000:7.1f}   x {p[:,0].min()*1000:7.1f} .. {p[:,0].max()*1000:7.1f}"
              f"   y {p[:,1].min()*1000:7.1f} .. {p[:,1].max()*1000:7.1f}")
    print("camera + framing check (worst border: 1.00 = frame edge):")
    for f in range(0, NFRAMES, 12):
        t = tm_of(f)
        az, el, tgt, d = camera_at(t)
        bu, br = project_check(t)
        sh = shot_at(t)
        print(f"  f={f:3d} t={f / FPS:5.2f}s {'wide' if sh is None else sh['name']:5s} az={az:6.1f} el={el:5.1f} dist={d:5.3f} "
              f"target=({tgt[0]*1000:6.1f},{tgt[1]*1000:6.1f},{tgt[2]*1000:6.1f}) border v={bu:.3f} h={br:.3f}")
    worst = max(max(project_check(tm_of(f))) for f in range(NFRAMES))
    print(f"worst border over all frames (wide: whole assembly; shots: their nodes): {worst:.3f} (must be < 1)")
    ks = [sub_count(f, (1280, 720)) for f in range(NFRAMES)]
    print("sub-frames per frame (1280x720):", "".join(str(min(k, 9)) for k in ks))
    print("total sub-frame renders:", sum(ks), " frames with K>1:", sum(1 for k in ks if k > 1))


def cmd_sheet(frames_dir, out, every=12, cols=6, tile_w=320):
    from PIL import Image
    files = sorted(glob.glob(os.path.join(frames_dir, "*.png")))[::every]
    if not files:
        raise SystemExit("no frames")
    im0 = Image.open(files[0])
    tw, th = tile_w, int(round(tile_w * im0.height / im0.width))
    rows = int(math.ceil(len(files) / cols))
    sheet = Image.new("RGB", (cols * tw, rows * th), (0, 0, 0))
    from PIL import ImageDraw
    dr = ImageDraw.Draw(sheet)
    for i, p in enumerate(files):
        x0, y0 = (i % cols) * tw, (i // cols) * th
        sheet.paste(Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS), (x0, y0))
        m = re.search(r"(\d+)\.png$", os.path.basename(p))
        if m:                                                   # frame number and film time in the corner
            f = int(m.group(1))
            dr.text((x0 + 4, y0 + 3), f"{f}  {f / FPS:.2f}s", fill=(255, 220, 90))
    sheet.save(out)
    print(f"{len(files)} frames -> {out} ({sheet.width}x{sheet.height})")


# ----------------------------------------------------------------------------- grade + encode
# Post chain (display-referred, after Jolteon's AgX tone map): gentle S-curve, soft vignette, fades, and a very small
# STATIC luma dither (same pattern every frame, so static regions stay bit-identical in time; the backdrop is a very
# smooth dark gradient and 8-bit 4:2:0 H.264 bands without it).  Done in numpy and piped to ffmpeg so there is no hidden
# colour-matrix conversion between filters (several ffmpeg filters only take YUV and would auto-insert a BT.601
# swscale step); ffmpeg does exactly one RGB -> YCbCr conversion with the BT.709 matrix, limited range, and tags it.
POST = dict(s_curve=0.20, vignette=0.24, dither=0.6, fade_in=E.FADE_IN, fade_out=E.FADE_OUT)
_VIG = {}
_DITHER = {}


def vignette_field(w, h, v):
    key = (w, h, v)
    if key not in _VIG:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        r2 = ((xx - (w - 1) / 2) ** 2 + (yy - (h - 1) / 2) ** 2) / ((w / 2) ** 2 + (h / 2) ** 2)   # 1 at the corners
        _VIG[key] = (1.0 - v * r2 ** 1.15)[..., None].astype(np.float32)
    return _VIG[key]


def dither_field(w, h, sigma):
    key = (w, h, sigma)
    if key not in _DITHER:
        _DITHER[key] = (np.random.default_rng(1234).standard_normal((h, w, 1)).astype(np.float32) * (sigma / 255.0))
    return _DITHER[key]


def fade_gain(f, nf, post=POST):
    t = f / FPS
    dur = nf / FPS
    k = 1.0
    if post["fade_in"] > 0:
        k *= smooth(clamp01(t / post["fade_in"]))
    if post["fade_out"] > 0:
        k *= smooth(clamp01((dur - (t + 1.0 / FPS)) / post["fade_out"]))
    return k


def grade_frame(a8, f, nf, post=POST):
    """a8: HxWx3 uint8 sRGB -> graded HxWx3 uint8 (deterministic)."""
    h, w = a8.shape[:2]
    x = a8.astype(np.float32) / 255.0
    s = post["s_curve"]
    x = (1 - s) * x + s * (x * x * (3 - 2 * x))                         # mild contrast, no hue shift to speak of
    x = x * vignette_field(w, h, post["vignette"])
    x = x * fade_gain(f, nf, post)
    x = x + dither_field(w, h, post["dither"])
    return np.clip(x * 255.0 + 0.5, 0, 255).astype(np.uint8)


def key_frames(nf=None):
    """Frames at which the encoder is forced to start a fresh intra picture: frame 0, every cut, and the first frame of every
    hold (the identical frames after it are then skips of one sharp picture instead of being refined P frame by P frame:
    measured on the first encode, the frame after a move settled by up to 39 levels, mean 0.6, because the encoder
    had spent its bits on the motion before it)."""
    nf = nf or NFRAMES
    ks = {0}
    for f in range(1, nf):
        a, b = shot_at(tm_of(f - 1)), shot_at(tm_of(f))
        if (a["name"] if a else None) != (b["name"] if b else None):
            ks.add(f)                                                   # cut
        if hold_key(f) == f and f + 1 < nf and hold_key(f + 1) == f:
            ks.add(f)                                                   # a hold starts here
    return sorted(ks)


def ffmpeg_cmd(w, h, out, crf=14, fps=FPS, keys=()):
    vf = "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p"
    force = ["-force_key_frames", "expr:" + "+".join(f"eq(n,{k})" for k in keys), "-forced-idr", "1"] if keys else []
    return ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-framerate", str(fps), "-i", "-",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "slower", "-crf", str(crf), "-profile:v", "high", "-level", "4.1",
            "-x264-params", "aq-mode=3:aq-strength=1.0:deblock=0,0:keyint=96:min-keyint=12",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", *force,
            "-movflags", "+faststart", "-an", out]


def frame_files(frames_dir, f0=0, f1=None):
    files = sorted(glob.glob(os.path.join(frames_dir, "f[0-9][0-9][0-9][0-9].png")))
    files = files[f0:f1]
    if not files:
        raise SystemExit(f"no frames in {frames_dir}")
    nums = [int(re.search(r"f(\d{4})\.png$", p).group(1)) for p in files]
    if nums != list(range(nums[0], nums[0] + len(nums))):
        raise SystemExit(f"frame sequence has holes: {sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))[:10]}")
    return files


def cmd_encode(frames_dir, out, f0=0, f1=None, crf=14, post=POST):
    from PIL import Image
    files = frame_files(frames_dir, f0, f1)
    w, h = Image.open(files[0]).size
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    tmp = out + ".part.mp4"
    keys = key_frames(len(files)) if (f0, f1) == (0, None) else ()
    pr = subprocess.Popen(ffmpeg_cmd(w, h, tmp, crf=crf, keys=keys), stdin=subprocess.PIPE)
    nf = len(files)
    for i, p in enumerate(files):
        a = np.asarray(Image.open(p).convert("RGB"))
        pr.stdin.write(grade_frame(a, i, nf, post).tobytes())
    pr.stdin.close()
    if pr.wait() != 0:
        raise SystemExit("ffmpeg failed")
    os.replace(tmp, out)
    print(f"encoded {nf} frames {w}x{h} @ {FPS} fps -> {out} ({os.path.getsize(out) / 1e6:.2f} MB); forced intra frames at {list(keys)}")


def decode_frames(video, w, h):
    """Yield the mp4's frames as HxWx3 uint8 RGB, converted back with the BT.709 / limited-range matrix it was written with."""
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf",
           "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=accurate_rnd+full_chroma_int,format=rgb24",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    pr = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = w * h * 3
    while True:
        buf = pr.stdout.read(size)
        if len(buf) < size:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    pr.wait()


def psnr(a, b):
    mse = float(np.mean((a.astype(np.float32) - b.astype(np.float32)) ** 2))
    return 99.0 if mse < 1e-9 else 10 * math.log10(255.0 ** 2 / mse)


def cmd_verify(video, frames_dir, post=POST):
    """Decode the mp4 and check it against what was encoded.
      * encode fidelity: PSNR of every decoded frame against the graded frame that went into ffmpeg (and, for reference,
        against the raw PNG: that one includes the grade and the fades, so it is NOT an encode figure);
      * temporal stability of a static backdrop box (top-left corner, never covered in the wide shot), split into the wide
        shot, the cut-ins (where the box may contain the part, so only the wide figure is the backdrop's) and the cuts;
      * held frames: the PNG sources of one hold must be bit-identical; after H.264 the decoded frames are compared too."""
    from PIL import Image
    files = frame_files(frames_dir)
    nf = len(files)
    w, h = Image.open(files[0]).size
    pg, pr_, bad = [], [], []
    wide, cutin, cuts = [], [], []                  # (frame, mean |change| of the box vs the previous frame)
    held = []                                       # (frame, max |diff|, mean |diff|, source PNGs identical)
    nonconst_gain = {i for i in range(nf) if abs(fade_gain(i, nf, post) - 1.0) > 1e-6}
    prev = prev_dec = raw_prev = None
    for i, (dec, p) in enumerate(zip(decode_frames(video, w, h), files)):
        raw = np.asarray(Image.open(p).convert("RGB"))
        gr = grade_frame(raw, i, nf, post)
        pg.append(psnr(dec, gr))
        pr_.append(psnr(dec, raw))
        if pg[-1] < 38:
            bad.append(i)
        box = dec[20:120, 20:200].astype(np.float32).mean(axis=2)
        if prev is not None:
            step = float(np.abs(box - prev).mean())
            a_, b_ = shot_at(tm_of(i - 1)), shot_at(tm_of(i))
            same = hold_key(i) == hold_key(i - 1) and i not in nonconst_gain and (i - 1) not in nonconst_gain
            if same:
                d = np.abs(dec.astype(np.int16) - prev_dec.astype(np.int16))
                held.append((i, float(d.max()), float(d.mean()), bool(np.array_equal(raw, raw_prev))))
            elif (a_["name"] if a_ else None) != (b_["name"] if b_ else None):
                cuts.append((i, step))
            elif i in nonconst_gain or (i - 1) in nonconst_gain:
                pass                                                    # fade-in / fade-out: the box changes by design
            elif hold_key(i) != hold_key(i - 1):
                (cutin if b_ else wide).append((i, step))
        prev, prev_dec, raw_prev = box, dec, raw
    print(f"decoded {len(pg)} of {nf} frames")
    print(f"PSNR decoded mp4 vs graded frames (encode fidelity): mean {np.mean(pg):.2f} dB  min {np.min(pg):.2f} (frame {int(np.argmin(pg))})")
    print(f"PSNR decoded mp4 vs raw PNGs (includes the grade and the fades, so not an encode figure): mean {np.mean(pr_):.2f} dB  min {np.min(pr_):.2f}")
    print("frames below 38 dB vs graded:", bad[:20])
    for name, rows in (("wide shot, moving frames", wide), ("cut-in shots, moving frames (box may hold the part)", cutin)):
        if rows:
            v = np.array([r[1] for r in rows])
            k = int(np.argmax(v))
            print(f"static backdrop box, {name}: {len(rows)} frames, mean |change| per frame {v.mean():.3f} levels, "
                  f"median {np.median(v):.3f}, max {v.max():.3f} (frame {rows[k][0]}); frames above 1 level: {int((v > 1.0).sum())}")
    if cuts:
        print("cuts (box changes with the picture): " + ", ".join(f"{f}: {v:.1f}" for f, v in cuts))
    if held:
        mx = np.array([r[1] for r in held])
        mn = np.array([r[2] for r in held])
        ident = int(sum(1 for r in held if r[3]))
        print(f"held frames: {len(held)} consecutive pairs at constant fade gain; source PNGs bit-identical in {ident}/{len(held)}")
        print(f"  decoded mp4: {int((mx == 0).sum())} pairs bit-identical, {int((mx <= 3).sum())} within 3 levels; "
              f"mean |diff| of the worst pair {mn.max():.3f} levels, max |diff| {mx.max():.0f} levels")
        worst = sorted(held, key=lambda r: -r[2])[:5]
        print("  largest decoded changes inside a hold (frame: max, mean): " + "; ".join(f"{r[0]}: {r[1]:.0f}, {r[2]:.3f}" for r in worst))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--frame", type=int)
    ap.add_argument("--anim", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--fill-holds", action="store_true", help="copy the held renders to the identical frames (after --render/--anim)")
    ap.add_argument("--hold-spp", type=int, default=384, help="spp of the two held renders (opening and closing hold; no focus)")
    ap.add_argument("--encode", action="store_true")
    ap.add_argument("--sheet", nargs=2, metavar=("DIR", "OUT"))
    ap.add_argument("--verify", metavar="MP4")
    ap.add_argument("--res", default=None)
    ap.add_argument("--spp", type=int, default=None)
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--from", dest="f0", type=int, default=0)
    ap.add_argument("--to", dest="f1", type=int, default=None)
    ap.add_argument("--sub", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--video", default=None, help="--encode: output mp4 (default renders/disassembly.mp4)")
    ap.add_argument("--crf", type=int, default=14)
    ap.add_argument("--subpx", type=float, default=None, help="max px between sub-frame exposures (default SUB_PX)")
    ap.add_argument("--kmax", type=int, default=None)
    ap.add_argument("--minsub", type=int, default=None, help="min spp of a sub-frame (default MIN_SUB_SPP)")
    ap.add_argument("--ctxmin", type=int, default=None, help="min focus context spp of a sub-frame (default CTX_MIN)")
    ap.add_argument("--focus", type=int, default=0, help="focus(): context spp for pixels that never touch the pot (0 = off)")
    a = ap.parse_args()
    global SUB_PX, KMAX, MIN_SUB_SPP, CTX_MIN
    SUB_PX = a.subpx or SUB_PX
    KMAX = a.kmax or KMAX
    MIN_SUB_SPP = a.minsub or MIN_SUB_SPP
    CTX_MIN = a.ctxmin or CTX_MIN
    res = tuple(int(v) for v in (a.res or ("480x270" if a.anim else "1280x720")).split("x"))
    if a.plan:
        cmd_plan()
    elif a.frame is not None:
        outdir = a.out or os.path.join(VID, "test")
        dst, k, sec, logs = render_frame(a.frame, res, a.spp or 48, outdir, tag="t", kfix=a.sub, strict=a.strict, keep=False, focus_ctx=a.focus)
        print(f"frame {a.frame}: {dst}  K={k}  {sec:.1f}s  noise_p95={[lg['noise'] for lg in logs]}  "
              f"other fails={[x for lg in logs for x in lg['fails'] if not x.startswith('NOISE_OK')]}")
    elif a.fill_holds:
        outdir = a.out or os.path.join(VID, "anim" if a.anim else "frames")
        tag = "a" if "anim" in outdir else "f"
        csv_path = None if tag == "a" else os.path.join(os.path.dirname(outdir.rstrip("/")), "frames.csv")
        print(f"{fill_holds(outdir, tag, csv_path)} held frames copied")
    elif a.anim:
        outdir = a.out or os.path.join(VID, "anim")
        for f in range(a.f0, (a.f1 if a.f1 is not None else NFRAMES), a.every):
            if hold_key(f) != f or os.path.exists(os.path.join(outdir, f"a{f:04d}.png")):
                continue
            dst, k, sec, logs = render_frame(f, res, a.spp or 4, outdir, tag="a", kfix=a.sub or 1, focus_ctx=a.focus)
            print(f"{f:4d} {sec:5.1f}s", flush=True)
        fill_holds(outdir, "a")
    elif a.render:
        outdir = a.out or os.path.join(VID, "frames")
        os.makedirs(outdir, exist_ok=True)
        csv_path = os.path.join(os.path.dirname(outdir.rstrip("/")), "frames.csv")
        f1 = a.f1 if a.f1 is not None else NFRAMES
        for f in range(a.f0, f1, a.every):
            dst = os.path.join(outdir, f"f{f:04d}.png")
            if os.path.exists(dst) or hold_key(f) != f:       # held frames are copies of one render (--fill-holds)
                continue
            held = f in (0, F_END)
            for attempt in range(3):
                try:
                    dst, k, sec, logs = render_frame(f, res, a.hold_spp if held else (a.spp or 48), outdir, tag="f", kfix=a.sub,
                                                     strict=a.strict, focus_ctx=0 if held else a.focus)
                    break
                except RuntimeError as e:
                    print(f"frame {f:4d} attempt {attempt + 1} failed: {str(e)[-300:]}", flush=True)
            else:
                raise SystemExit(f"frame {f} failed 3 times")
            log_row(csv_path, f, k, sec, shot_at(tm_of(f)), logs)
            print(f"frame {f:4d} K={k} {sec:6.1f}s noise_p95={[round(lg['noise'], 3) for lg in logs]}", flush=True)
    elif a.sheet:
        cmd_sheet(a.sheet[0], a.sheet[1], every=a.every if a.every > 1 else 12)
    elif a.encode:
        cmd_encode(a.out or os.path.join(VID, "frames"), a.video or os.path.join(REN, "disassembly.mp4"),
                   f0=a.f0, f1=a.f1, crf=a.crf)
    elif a.verify:
        cmd_verify(a.verify, a.out or os.path.join(VID, "frames"))


if __name__ == "__main__":
    main()
