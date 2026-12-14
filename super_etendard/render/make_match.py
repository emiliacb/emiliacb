#!/usr/bin/env python3
"""Reference-matching views (matching-reference-photos skill, steps 3-4).

Writes render/match_<view>.jolt for near-orthographic straight views (fov=5 from
200 m, transparent background) and a low-res azimuth sweep, all with even light
and the GLB's own library materials. `compare.py` then scales each straight view
to the 3-view drawing (known px/m) and builds side-by-side + overlay sheets.

usage: make_match.py            (writes all scenes; run them with jolteon --no-strict)
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import params as P  # noqa: E402

GLB = "../out/match/level_split.glb"   # --level variant for the straight views
GLB_POSED = "../out/super_etendard_split.glb"
D = 200.0          # camera distance for the straight views (m)
FOV = 5.0          # vertical fov (deg) -> px/m = H / (2 D tan(fov/2))
CX, CZ = 7.15, 1.9

VIEWS = {
    # name: (pos, target, res)
    "side":  ((CX, -D, CZ), (CX, 0, CZ), (1200, 600)),
    "top":   ((CX, -0.02, D), (CX, 0, 0), (1200, 600)),
    "front": ((-D, 0, CZ), (0, 0, CZ), (1200, 600)),
    "rear":  ((D, 0, CZ), (0, 0, CZ), (1200, 600)),
}


def scene(pos, target, res, fov, spp=16, transparent=True, glb=GLB):
    o = [f'import("{glb}", as="se")',
         'rig = env("studio_soft", ev=0.6)',
         f"camera(fov={fov}, pos=({pos[0]:.3f}, {pos[1]:.3f}, {pos[2]:.3f}), "
         f"target=({target[0]:.3f}, {target[1]:.3f}, {target[2]:.3f}))",
         f'render(engine="fast", res=({res[0]}, {res[1]}), spp={spp}, tone="agx", ev=0.4, '
         f'transparent={"true" if transparent else "false"})']
    return "\n".join(o) + "\n"


meta = {}
for name, (pos, tgt, res) in VIEWS.items():
    open(os.path.join(HERE, f"match_{name}.jolt"), "w").write(scene(pos, tgt, res, FOV))
    meta[name] = dict(pos=pos, target=tgt, res=res, px_per_m=res[1] / (2 * D * math.tan(math.radians(FOV / 2))))

# sweep (r4c): 8 azimuths x 2 elevations + straight side, front, rear, top and bottom, each
# framed TIGHT: the lens is computed from the posed model's vertices so that the aircraft
# fills ~88 % of the frame's limiting side (skill: >= 70 %). 480 x 320, even light.
import numpy as np  # noqa: E402
sys.path.insert(0, HERE)
import glb_points  # noqa: E402
_V = np.concatenate(list(glb_points.part_vertices(os.path.join(HERE, GLB_POSED)).values()))
_V = _V[::max(1, len(_V) // 60000)]
_C = (_V.min(0) + _V.max(0)) / 2
SW, SH, FILL = 480, 320, 0.88


def framed(direction, dist):
    """camera at centre + direction*dist looking at the bbox centre; lens (mm, 36 mm
    sensor line, vertical) so that the projected model fills FILL of the frame."""
    f = -np.asarray(direction, float) / np.linalg.norm(direction)
    if abs(f[2]) < 0.99:
        r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r)
    else:                       # straight down/up: Jolteon puts the x axis across the frame
        r = np.array([1.0, 0, 0])
    u = np.cross(r, f)
    pos = _C - f * dist
    d = _V - pos
    z = d @ f
    tx, ty = np.abs(d @ r / z).max(), np.abs(d @ u / z).max()
    th = max(ty, tx * SH / SW) / FILL                   # tan(vfov/2)
    lens = 18.0 / th
    up_s = ""
    return pos, _C, lens, up_s


def sweep_scene(pos, tgt, lens, up_s):
    return "\n".join([f'import("{GLB_POSED}", as="se")', 'rig = env("studio_soft", ev=0.6)',
                      f"camera(lens={lens:.4f}, pos=({pos[0]:.3f}, {pos[1]:.3f}, {pos[2]:.3f}), "
                      f"target=({tgt[0]:.3f}, {tgt[1]:.3f}, {tgt[2]:.3f}){up_s})",
                      f'render(engine="fast", res=({SW}, {SH}), spp=16, tone="agx", ev=0.4, transparent=false)']) + "\n"


SWEEP = []
k = 0
for el in (8, 35):
    for az in range(0, 360, 45):
        a, e = math.radians(az), math.radians(el)
        SWEEP.append((f"sweep_{k:02d}", az, el, (math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)), 40.0))
        k += 1
for name, az, el in (("side_port", 270, 0), ("side_stbd", 90, 0), ("front", 180, 0), ("rear", 0, 0), ("top", 0, 90), ("bottom", 0, -90)):
    a, e = math.radians(az), math.radians(el)
    SWEEP.append((f"sweep_{k:02d}", az, el, (math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)), 250.0))
    k += 1
sweep_meta = []
for name, az, el, dvec, dist in SWEEP:
    pos, tgt, lens, up_s = framed(dvec, dist)
    open(os.path.join(HERE, f"{name}.jolt"), "w").write(sweep_scene(pos, tgt, lens, up_s))
    sweep_meta.append(dict(name=name, az=az, el=el, dist=dist, lens=round(lens, 3), straight=dist > 100))
meta["sweep"] = sweep_meta
json.dump(meta, open(os.path.join(HERE, "match_meta.json"), "w"), indent=1)
print("wrote match_*.jolt, sweep_*.jolt")
