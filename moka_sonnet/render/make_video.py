#!/usr/bin/env python3
"""Disassembly video of the moka pot: timeline -> per-frame .jolt -> jolteon (pt) -> motion blur -> ffmpeg.

Jolteon has no animation command, so every frame is its own still: this script owns the timeline (poses of
every GLB node as a function of time), the camera path (auto-framed from the posed bounding boxes, smoothed),
emits one .jolt per frame (materials only through materials.py), renders K sub-frames per frame for motion
blur and encodes the PNG sequence with ffmpeg.

  make_video.py --plan                              timeline, exploded layout, camera table, framing check
  make_video.py --frame N [--res WxH] [--spp S]     render output frame N (-> out/video/test/)
  make_video.py --anim [--res WxH] [--spp S] [--every N]   low-cost animatic -> out/video/anim/
  make_video.py --render [--from A] [--to B]        final frames -> out/video/frames/f%04d.png (skips existing)
  make_video.py --encode [--out FRAMES_DIR] [--video X.mp4] [--crf N]   grade (numpy) + ffmpeg -> renders/disassembly.mp4
Everything runs from out/video (absolute paths inside the .jolt).
"""
import argparse
import glob
import json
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

import make_env as ENV         # noqa: E402
import materials as M          # noqa: E402
import params as P             # noqa: E402

OUT = os.path.join(ROOT, "out")
VID = os.path.join(OUT, "video")
REN = os.path.join(ROOT, "renders")
GLB = os.path.join(OUT, "moka.glb")
n = M._n

FPS = 24
FOV_V = 20.0                       # vertical field of view (deg), constant: a long lens compresses the stack
ASPECT = 16 / 9
MARGIN = 0.085                     # free border around the posed assembly (fraction of the half-frame)
SHUTTER = 0.5                      # shutter angle 180 deg: exposure = half a frame interval
MIN_SUB_SPP = 20                   # a sub-frame never gets fewer samples than this (atrous needs something to work with)
SUB_PX = 4.0                       # max distance (px) between neighbouring sub-frame exposures of the fastest corner
KMAX = 8                           # max sub-frames per output frame
CTX_MIN = 12                       # floor of the focus() context spp of a sub-frame (see render_frame)

# ----------------------------------------------------------------------------- math helpers
def clamp01(x):
    return min(1.0, max(0.0, x))


def smoother(u):
    u = clamp01(u)
    return u * u * u * (u * (6 * u - 15) + 10)


def smooth(u):
    u = clamp01(u)
    return u * u * (3 - 2 * u)


def out_back(u, c=0.9):
    u = clamp01(u)
    return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2


def seg(t, t0, t1):
    return clamp01((t - t0) / (t1 - t0))


def mat_t(d):
    m = np.eye(4)
    m[:3, 3] = d
    return m


def mat_r(rx, ry, rz):
    """Same convention as Jolteon Mat4::from_euler_deg: Rz * Ry * Rx (degrees)."""
    a, b, c = (math.radians(v) for v in (rx, ry, rz))
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    rx_ = np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])
    ry_ = np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
    rz_ = np.array([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = rz_ @ ry_ @ rx_
    return m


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


# ----------------------------------------------------------------------------- the timeline
# (start, end) seconds of every move; overlaps are deliberate (cascade).  Order = how it is really done: open the
# lid, unscrew the top chamber WITH the hinged lid, then pull the hinge pin, free the lid, knob and screw, and lift
# gasket, filter plate and funnel out of the boiler (top first), finally the safety valve.
T = dict(
    open=(0.80, 2.00),      # lid opens on the hinge
    unscrew=(1.95, 4.45),   # collector + handle + (hinged) lid: one full turn, then lifts away
    pin=(4.45, 5.15),       # hinge pin slides out along its axis
    lid_lift=(4.85, 5.75),  # freed lid rises off the bracket ears ...
    lid_flat=(5.25, 6.35),  # ... and swings flat again
    knob=(5.95, 6.85),      # knob lifts, screw spins out downwards
    gasket=(3.95, 4.95),
    plate=(4.35, 5.35),
    funnel=(4.75, 5.75),
    valve=(6.05, 6.85),
)
DURATION = 8.5
NFRAMES = int(round(DURATION * FPS))

LID_OPEN_DEG = 100.0
HINGE = np.array([P.HINGE_X, 0.0, P.HINGE_Z]) / 1000.0
PIN_OUT = 0.042
LID_EXTRA = 0.0366                 # lid rise above the (lifted) collector in the exploded layout
KNOB_UP, SCREW_DOWN, SCREW_TURNS = 0.022, 0.030, 3.0
COLL_DZ_THREAD, COLL_DZ_TOTAL = 0.016, 0.1314
GASKET_DZ, PLATE_DZ, FUNNEL_DZ = 0.108, 0.090, 0.072
VALVE_OUT = 0.050
_tilt = math.atan2(P.B_A_BOT - P.B_A_TOP, P.B_Z_TOP)          # facet lean (rad)
VALVE_DIR = np.array([0.0, -math.cos(_tilt), math.sin(_tilt)])  # outward normal of the front flat

COLLECTOR_GROUP = ("collector", "bracket", "handle", "handle_rivet", "rivet_0", "rivet_1")


def state(t):
    s = {}
    s["lid_open"] = LID_OPEN_DEG * out_back(smooth(seg(t, *T["open"])))
    s["lid_phi"] = s["lid_open"] * (1.0 - smoother(seg(t, *T["lid_flat"])))
    s["lid_dz"] = LID_EXTRA * smoother(seg(t, *T["lid_lift"]))
    s["pin_out"] = PIN_OUT * smoother(seg(t, *T["pin"]))
    k = smoother(seg(t, *T["knob"]))
    s["knob_up"], s["screw_down"], s["screw_turn"] = KNOB_UP * k, SCREW_DOWN * k, 360.0 * SCREW_TURNS * k
    u = seg(t, *T["unscrew"])
    s["theta"] = 360.0 * smooth(u)
    s["coll_dz"] = COLL_DZ_THREAD * smooth(u / 0.45) + (COLL_DZ_TOTAL - COLL_DZ_THREAD) * smoother((u - 0.35) / 0.65)
    s["gasket_dz"] = GASKET_DZ * smoother(seg(t, *T["gasket"]))
    s["plate_dz"] = PLATE_DZ * smoother(seg(t, *T["plate"]))
    s["funnel_dz"] = FUNNEL_DZ * smoother(seg(t, *T["funnel"]))
    s["valve_out"] = VALVE_OUT * smoother(seg(t, *T["valve"]))
    return s


def rot_about(p, rx, ry, rz):
    return [("move", tuple(-v for v in p)), ("rot", (rx, ry, rz)), ("move", tuple(p))]


def chains(st):
    """node -> ordered list of world-frame ops (Jolteon move/rot semantics: each op is applied after the previous)."""
    coll = [("rot", (0.0, 0.0, st["theta"])), ("move", (0.0, 0.0, st["coll_dz"]))]
    lid = rot_about(HINGE, 0.0, st["lid_phi"], 0.0) + [("move", (0.0, 0.0, st["lid_dz"]))] + coll
    c = {}
    c["lid"] = lid
    c["lid_knob"] = [("move", (0.0, 0.0, st["knob_up"]))] + lid
    c["lid_screw"] = [("rot", (0.0, 0.0, st["screw_turn"])), ("move", (0.0, 0.0, -st["screw_down"]))] + lid
    c["hinge_pin"] = [("move", (0.0, -st["pin_out"], 0.0))] + coll
    for nm in COLLECTOR_GROUP:
        c[nm] = coll
    c["gasket"] = [("move", (0.0, 0.0, st["gasket_dz"]))]
    c["filter_plate"] = [("move", (0.0, 0.0, st["plate_dz"]))]
    c["funnel"] = [("move", (0.0, 0.0, st["funnel_dz"]))]
    d = VALVE_DIR * st["valve_out"]
    c["valve"] = [("move", tuple(d))]
    return c


def chain_matrix(ops):
    m = np.eye(4)
    for kind, v in ops:
        m = (mat_t(v) if kind == "move" else mat_r(*v)) @ m
    return m


def posed_points(st):
    """node -> (8,3) world corners of its bounding box at this state."""
    ch = chains(st)
    pts = {}
    for nm, bx in boxes().items():
        m = chain_matrix(ch.get(nm, []))
        pts[nm] = (np.c_[bx, np.ones(8)] @ m.T)[:, :3]
    return pts


# ----------------------------------------------------------------------------- camera
def az_el(t):
    """Orbit: ease-in from the beauty angle, then keeps drifting to the end (the exploded hold is never static)."""
    u = t / DURATION
    return -34.0 + 30.0 * (0.6 * smoother(u) + 0.4 * u), 8.5 + 11.5 * smooth(seg(t, 1.8, 7.3))


def view_basis(az, el):
    a, e = math.radians(az), math.radians(el)
    pos_dir = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    f = -pos_dir
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return pos_dir, f, r, u


def fit_frame(pts, az, el):
    """Target + distance that keep every posed box corner inside the frame with MARGIN."""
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
    d = max(((np.abs(uu) / (tv * (1 - MARGIN))) - ww).max(), ((np.abs(rr) / (th * (1 - MARGIN))) - ww).max())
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
    """Per-frame (t, az, el, target, dist) at a fine grid (4 samples per frame), smoothed + framing-safe."""
    global _CAM
    if _CAM is not None:
        return _CAM
    ts = np.arange(0, DURATION + 1e-9, 1 / (FPS * 4))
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


def camera_at(t):
    ts, t_s, d_s, _, _ = camera_track()
    az, el = az_el(t)
    tgt = np.array([np.interp(t, ts, t_s[:, i]) for i in range(3)])
    d = float(np.interp(t, ts, d_s))
    return az, el, tgt, d


def project_check(t):
    """Worst-case border of the posed assembly in frame (0 = centre .. 1 = edge) at time t."""
    az, el, tgt, d = camera_at(t)
    pos_dir, f, r, u = view_basis(az, el)
    pos = tgt + pos_dir * d
    allp = np.concatenate(list(posed_points(state(t)).values()))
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
    return L


def jolt_text(t, res, spp, seed, env_path, strict=False, adaptive=None, focus_ctx=0):
    st = state(t)
    az, el, tgt, d = camera_at(t)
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
    t0 = f / FPS
    dt = SHUTTER / FPS
    pa, pb = posed_points(state(t0 - dt / 2)), posed_points(state(t0 + dt / 2))
    az, el, tgt, d = camera_at(t0)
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
    """env_video.hdr is written once per process (the pure-Python RLE writer takes ~4 s)."""
    global _ENV_DONE
    path = os.path.join(VID, "env_video.hdr")
    if _ENV_DONE is None or force or not os.path.exists(path):
        os.makedirs(VID, exist_ok=True)
        ENV.write_hdr(path, ENV.build_video())
        _ENV_DONE = path
    return path


def parse_log(log):
    m = re.search(r"noise_p95=([0-9.]+)", log)
    return float(m.group(1)) if m else None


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
    """Render output frame f with K sub-frames (total samples = spp), average in linear light -> PNG."""
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    env = env_file()
    k = kfix or sub_count(f, res)
    spp_k = max(MIN_SUB_SPP, int(round(spp / k)))
    # the focus() context pixels (everything that never touches the pot) get focus_ctx samples in total, not per sub-frame:
    # they are the bulk of the cost of a sub-render, and K averaged sub-frames already add up
    ctx_k = max(min(CTX_MIN, focus_ctx), int(math.ceil(focus_ctx / k))) if focus_ctx else 0
    t0 = f / FPS
    dt = SHUTTER / FPS
    acc = None
    stats = []
    for i in range(k):
        ts = t0 + ((i + 0.5) / k - 0.5) * dt if k > 1 else t0
        name = f"{tag}{f:04d}_{i}"
        jp = os.path.join(VID, "jolt", name + ".jolt")
        os.makedirs(os.path.dirname(jp), exist_ok=True)
        open(jp, "w").write(jolt_text(ts, res, spp_k, seed0 + i, env, strict=strict, focus_ctx=ctx_k))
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


# ----------------------------------------------------------------------------- commands
def cmd_plan():
    bx = boxes()
    st = state(DURATION)
    pts = posed_points(st)
    print(f"{NFRAMES} frames @ {FPS} fps = {DURATION:.1f} s;  fov_v={FOV_V}  margin={MARGIN}")
    print("final layout (z min..max, mm; x extent):")
    order = sorted(pts, key=lambda k: pts[k][:, 2].min())
    for nm in order:
        p = pts[nm]
        print(f"  {nm:13s} z {p[:,2].min()*1000:7.1f} .. {p[:,2].max()*1000:7.1f}   x {p[:,0].min()*1000:7.1f} .. {p[:,0].max()*1000:7.1f}"
              f"   y {p[:,1].min()*1000:7.1f} .. {p[:,1].max()*1000:7.1f}")
    print("camera + framing check (worst border: 1.00 = frame edge):")
    for f in range(0, NFRAMES + 1, 12):
        t = f / FPS
        az, el, tgt, d = camera_at(t)
        bu, br = project_check(t)
        print(f"  t={t:5.2f}s az={az:6.1f} el={el:5.1f} dist={d:5.3f} target=({tgt[0]*1000:6.1f},{tgt[1]*1000:6.1f},{tgt[2]*1000:6.1f}) border v={bu:.3f} h={br:.3f}")
    worst = max(max(project_check(f / FPS)) for f in range(NFRAMES + 1))
    print(f"worst border over all frames: {worst:.3f} (must be < 1)")
    ks = [sub_count(f, (1280, 720)) for f in range(NFRAMES)]
    print("sub-frames per frame (1280x720):", "".join(str(k) for k in ks))
    print("total sub-frame renders:", sum(ks))


# ----------------------------------------------------------------------------- grade + encode
# Post chain (display-referred, after Jolteon's AgX tone map): gentle S-curve, soft vignette, fades, and a little
# luma grain that doubles as dither (the backdrop is a very smooth dark gradient and 8-bit 4:2:0 H.264 bands
# without it). Done in numpy and piped to ffmpeg so there is no hidden colour-matrix conversion between filters
# (several ffmpeg filters only take YUV and would auto-insert a BT.601 swscale step); ffmpeg does exactly one
# RGB -> YCbCr conversion with the BT.709 matrix, limited range, and tags the stream accordingly.
POST = dict(s_curve=0.20, vignette=0.24, grain=0.85, fade_in=0.5, fade_out=0.7)
_VIG = {}


def vignette_field(w, h, v):
    key = (w, h, v)
    if key not in _VIG:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        r2 = ((xx - (w - 1) / 2) ** 2 + (yy - (h - 1) / 2) ** 2) / ((w / 2) ** 2 + (h / 2) ** 2)   # 1 at the corners
        _VIG[key] = (1.0 - v * r2 ** 1.15)[..., None].astype(np.float32)
    return _VIG[key]


def grade_frame(a8, f, nf, post=POST):
    """a8: HxWx3 uint8 sRGB -> graded HxWx3 uint8 (deterministic: grain is seeded by the frame number)."""
    h, w = a8.shape[:2]
    x = a8.astype(np.float32) / 255.0
    s = post["s_curve"]
    x = (1 - s) * x + s * (x * x * (3 - 2 * x))                         # mild contrast, no hue shift to speak of
    x = x * vignette_field(w, h, post["vignette"])
    t = f / FPS
    dur = nf / FPS
    k = 1.0
    if post["fade_in"] > 0:
        k *= smooth(clamp01(t / post["fade_in"]))
    if post["fade_out"] > 0:
        k *= smooth(clamp01((dur - (t + 1.0 / FPS)) / post["fade_out"]))
    x = x * k
    rng = np.random.default_rng(1000 + f)
    x = x + (rng.standard_normal((h, w, 1)).astype(np.float32) * (post["grain"] / 255.0))
    return np.clip(x * 255.0 + 0.5, 0, 255).astype(np.uint8)


def ffmpeg_cmd(w, h, out, crf=14, fps=FPS):
    vf = "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p"
    return ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-framerate", str(fps), "-i", "-",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "slower", "-crf", str(crf), "-profile:v", "high", "-level", "4.1",
            "-x264-params", "aq-mode=3:aq-strength=1.0:deblock=0,0:keyint=48:min-keyint=12",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart", "-an", out]


def cmd_encode(frames_dir, out, f0=0, f1=None, crf=14, post=POST):
    from PIL import Image
    files = sorted(glob.glob(os.path.join(frames_dir, "f[0-9][0-9][0-9][0-9].png")))
    if f1 is None:
        f1 = len(files)
    files = files[f0:f1]
    if not files:
        raise SystemExit(f"no frames in {frames_dir}")
    nums = [int(re.search(r"f(\d{4})\.png$", p).group(1)) for p in files]
    if nums != list(range(nums[0], nums[0] + len(nums))):
        raise SystemExit(f"frame sequence has holes: {sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))[:10]}")
    w, h = Image.open(files[0]).size
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    tmp = out + ".part.mp4"
    pr = subprocess.Popen(ffmpeg_cmd(w, h, tmp, crf=crf), stdin=subprocess.PIPE)
    nf = len(files)
    for i, p in enumerate(files):
        a = np.asarray(Image.open(p).convert("RGB"))
        pr.stdin.write(grade_frame(a, i, nf, post).tobytes())
    pr.stdin.close()
    if pr.wait() != 0:
        raise SystemExit("ffmpeg failed")
    os.replace(tmp, out)
    print(f"encoded {nf} frames {w}x{h} @ {FPS} fps -> {out} ({os.path.getsize(out) / 1e6:.2f} MB)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--frame", type=int)
    ap.add_argument("--anim", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--encode", action="store_true")
    ap.add_argument("--res", default="1280x720")
    ap.add_argument("--spp", type=int, default=64)
    ap.add_argument("--every", type=int, default=6)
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
    res = tuple(int(v) for v in a.res.split("x"))
    global SUB_PX, KMAX, MIN_SUB_SPP, CTX_MIN
    SUB_PX = a.subpx or SUB_PX
    KMAX = a.kmax or KMAX
    MIN_SUB_SPP = a.minsub or MIN_SUB_SPP
    CTX_MIN = a.ctxmin or CTX_MIN
    if a.plan:
        cmd_plan()
    elif a.frame is not None:
        outdir = a.out or os.path.join(VID, "test")
        dst, k, sec, noise = render_frame(a.frame, res, a.spp, outdir, tag="t", kfix=a.sub, strict=a.strict, keep=False, focus_ctx=a.focus)
        print(f"frame {a.frame}: {dst}  K={k}  {sec:.1f}s  noise_p95={noise}")
    elif a.anim:
        outdir = a.out or os.path.join(VID, "anim")
        for f in range(a.f0, (a.f1 if a.f1 is not None else NFRAMES + 1), a.every):
            dst, k, sec, noise = render_frame(f, res, a.spp, outdir, tag="a", kfix=a.sub or 1, focus_ctx=a.focus)
            print(f"{f:4d} {sec:5.1f}s  noise={noise}", flush=True)
    elif a.render:
        outdir = a.out or os.path.join(VID, "frames")
        os.makedirs(outdir, exist_ok=True)
        f1 = a.f1 if a.f1 is not None else NFRAMES
        for f in range(a.f0, f1):
            dst = os.path.join(outdir, f"f{f:04d}.png")
            if os.path.exists(dst):
                continue
            for attempt in range(3):
                try:
                    dst, k, sec, noise = render_frame(f, res, a.spp, outdir, tag="f", kfix=a.sub, strict=a.strict, focus_ctx=a.focus)
                    break
                except RuntimeError as e:
                    print(f"frame {f:4d} attempt {attempt + 1} failed: {str(e)[-300:]}", flush=True)
            else:
                raise SystemExit(f"frame {f} failed 3 times")
            print(f"frame {f:4d} K={k} {sec:6.1f}s noise_p95={[round(x, 3) for x in noise]}", flush=True)
    elif a.encode:
        cmd_encode(a.out or os.path.join(VID, "frames"), a.video or os.path.join(REN, "disassembly.mp4"),
                   f0=a.f0, f1=a.f1, crf=a.crf)


if __name__ == "__main__":
    main()
