#!/usr/bin/env python3
"""Video: the moka pot comes apart on the stone worktop (choreography: explode.py).

Two locked-off shots with a cut on the lift: A, close, while the collector unscrews;
B, wide, while everything comes apart.  Why locked-off: on 4 CPU cores a frame gets
~24 samples, and the denoised stone keeps ~9 % grain.  With a fixed camera and the same
seeds in every frame, static pixels render IDENTICALLY frame to frame, so that grain is
frozen into the stone like texture; a moving camera would slide it over the image
("shower door") or make it boil.  Camera life comes from a slow digital zoom/reframe
of 1440x810 plates into the 1280x720 frame (always a downscale or ~1:1).

Every plate is an independent path-traced still of the SAME scene: the assembled GLB
(out/moka.glb), each part posed in model space with the ops from explode.py, then the
asset yaw/rest as in the hero.  Lights stay fixed in the world (hero rig, hero azimuth).
Motion blur: 3 sub-renders across a 180-degree shutter, averaged in linear light
(3 x 8 spp = the same samples as one 24 spp render, measured: same noise).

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
PLATE_RES = (1440, 810)
SUBFRAMES = 3
SUB_SPP = 8
SHUTTER = 0.5                               # fraction of the frame interval (180 deg)
SEEDS = (42, 43, 44)                        # the same in every frame -> frozen grain

# shots: locked-off cameras (world frame) + digital zoom keys (t, zoom>=1)
SHOTS = [
    dict(name="A", t0=0.0, t1=3.4, cam=dict(az=18.0, el=12.0, dist=0.95, tz=0.082, fov=15.0),
         zoom=[(0.0, 1.00), (3.4, 1.06)]),
    dict(name="B", t0=3.4, t1=X.DURATION, cam=dict(az=30.0, el=10.0, dist=1.55, tz=0.166, fov=15.0),
         zoom=[(3.4, 1.14), (X.DURATION, 1.00)]),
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
LIGHT_EV, LIGHT_KW = {}, {}                 # lookdev overrides (--light, --light-kw)

# part AABBs in model mm (from `sculta eval out/moka.sculta`), for framing checks
_BBOX_RE = re.compile(r"^- (\w+): .*bbox=\[([-\d.,]+)\]\.\.\[([-\d.,]+)\]")


def part_boxes():
    boxes = {}
    for line in open(os.path.join(OUT, "moka.eval.txt")):
        m = _BBOX_RE.match(line)
        if m:
            boxes[m.group(1)] = (tuple(map(float, m.group(2).split(","))),
                                 tuple(map(float, m.group(3).split(","))))
    return boxes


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


def build_scene(t, cam, res, spp, seed, bounces=8):
    c = CFG
    sc = Scene("video")
    right, fwd = image_axes(REF_AZ)
    sc.set_piece(os.path.join(OUT, "set_deep.glb"), yaw=REF_AZ, ctx=SET_CTX)
    names = [n for n, _p, _l in moka_objects()]
    hidden = tuple(n for n in names if n not in HERO_ALWAYS)
    sc.asset("moka", os.path.join(OUT, "moka.glb"), yaw=MOKA_YAW, hidden=hidden, pre=pose_lines(t))

    light_c = (0.0, 0.0, 0.11)              # between the assembled and the exploded centre
    sc.add("", "# --- light: the hero rig, fixed in the world at the hero azimuth")
    sc.add(f'env("studio_soft", ev={c["env_ev"]}, rot=0)')
    for name, (l_az, el, dist, size, l_ev, temp) in c["lights"].items():
        kw = dict(VIDEO_LIGHT_KW.get(name, {}), **LIGHT_KW.get(name, {}))
        sc.area(name, light_c, az=REF_AZ + l_az, el=el, dist=dist, size=size, ev=_ev(name, l_ev),
                temp=temp, **kw)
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
    pts = []
    yaw = math.radians(MOKA_YAW)
    cy, sy = math.cos(yaw), math.sin(yaw)
    for part, (lo, hi) in boxes.items():
        ops = X.pose(part, t)
        for cx in (lo[0], hi[0]):
            for cyy in (lo[1], hi[1]):
                for cz in (lo[2], hi[2]):
                    q = apply_ops((cx, cyy, cz), ops) / 1000.0
                    pts.append((q[0] * cy - q[1] * sy, q[0] * sy + q[1] * cy, q[2]))
    uv = project(pts, cam, res)
    return uv[:, 0].min(), uv[:, 1].min(), uv[:, 0].max(), uv[:, 1].max()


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
    """Scene text per sub-render for the plate of the frame at time t."""
    s = shot_at(t)
    dt = SHUTTER / X.FPS
    times = [t] if sub == 1 else [t + dt * ((k + 0.5) / sub - 0.5) for k in range(sub)]
    # a sub-sample stays inside its shot (no blur across the cut)
    times = [min(max(tt, s["t0"]), s["t1"] - 1e-6) for tt in times]
    return [build_scene(tt, s["cam"], res, spp, SEEDS[k % len(SEEDS)]).text()
            for k, tt in enumerate(times)]


def render_plate(texts, plates_dir, frame):
    key = hashlib.sha1("\n".join(strip_comments(x) for x in texts).encode()).hexdigest()[:16]
    png = os.path.join(plates_dir, f"{key}.png")
    if os.path.exists(png):
        return png, key, "cached", 0.0, []
    t0 = time.time()
    acc, bad = None, []
    tmp = os.path.join(plates_dir, "_sub.png")
    for k, text in enumerate(texts):
        rc, log = run_jolteon(text, tmp, strict=False)
        if rc != 0 or not os.path.exists(tmp):
            raise SystemExit(f"jolteon failed on frame {frame} sub {k}:\n{log[-3000:]}")
        bad += [c for c in failed_checks(log) if c != "NOISE_OK"]   # 8 spp: noisy by design
        a = lin(np.asarray(Image.open(tmp).convert("RGB"), dtype=np.float64) / 255.0)
        acc = a if acc is None else acc + a
        os.remove(tmp)
    img = srgb(acc / len(texts))
    Image.fromarray((img * 255.0 + 0.5).astype(np.uint8)).save(png)
    return png, key, "rendered", time.time() - t0, sorted(set(bad))


def finish_frame(plate_png, box, dst):
    im = Image.open(plate_png).convert("RGB")
    im.resize(OUT_RES, Image.LANCZOS, box=box).save(dst)


def encode(frames_dir, out):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(X.FPS),
           "-i", os.path.join(frames_dir, "f%04d.png"), "-c:v", "libx264", "-preset", "slow",
           "-crf", "16", "-tune", "film", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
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
    ap.add_argument("--framing", action="store_true", help="only check the crop windows")
    ap.add_argument("--light", action="append", default=[], help="NAME=EV lookdev override")
    ap.add_argument("--light-kw", action="append", default=[], help="NAME:key=value override")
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
    for kv in a.add_light:
        k, v = kv.split("=")
        az, el, dist, w, h, ev, temp, tz = (float(x) for x in v.split(","))
        VIDEO_LIGHTS[k] = (az, el, dist, (w, h), ev, temp, tz)

    if a.still is not None:
        w, h = (int(v) for v in a.res.split("x"))
        name = f"video_t{a.still:05.2f}" + (f"_{a.tag}" if a.tag else "")
        png = os.path.join(OUT, "lookdev", name + ".png")
        os.makedirs(os.path.dirname(png), exist_ok=True)
        text = build_scene(a.still, shot_at(a.still)["cam"], (w, h), a.spp, a.seed).text()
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
            text = build_scene(t, shot_at(t)["cam"], (w, h), a.spp, SEEDS[0]).text()
            rc, log = run_jolteon(text, png, strict=True)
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
    if not a.encode_only:
        new = not os.path.exists(report)
        with open(report, "a", newline="") as fh:
            wr = csv.writer(fh)
            if new:
                wr.writerow(["frame", "t", "shot", "plate", "status", "seconds", "checks_failed"])
            for i, t in sel:
                dst = os.path.join(frames_dir, f"f{i:04d}.png")
                if os.path.exists(dst):
                    continue
                texts = plate_jobs(t, res, sub, spp)
                png, key, status, dt, bad = render_plate(texts, plates_dir, i)
                finish_frame(png, windows[i], dst)
                wr.writerow([i, f"{t:.4f}", shot_at(t)["name"], key, status, f"{dt:.1f}",
                             " ".join(bad)])
                fh.flush()
                print(f"f{i:04d} t={t:.3f} {shot_at(t)['name']} {status} {dt:.0f}s"
                      + (f" CHECKS FAILED: {bad}" if bad else ""), flush=True)
    done = sorted(p for p in os.listdir(frames_dir) if p.endswith(".png"))
    if len(done) == len(frames):
        out = (os.path.join(ROOT, "renders", "moka_desarme.mp4") if kind == "final"
               else os.path.join(VIDEO, "animatic.mp4"))
        encode(frames_dir, out)
        contact_sheet(frames_dir, os.path.join(VIDEO, f"{kind}_sheet.png"))
    else:
        print(f"{len(done)}/{len(frames)} frames done; encode when complete")


if __name__ == "__main__":
    main()
