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

# sweep: 8 azimuths x 2 elevations, 480x320
k = 0
for el in (8, 35):
    for az in range(0, 360, 45):
        r = 24.0
        a, e = math.radians(az), math.radians(el)
        pos = (CX + r * math.cos(e) * math.cos(a), r * math.cos(e) * math.sin(a), 1.6 + r * math.sin(e))
        open(os.path.join(HERE, f"sweep_{k:02d}.jolt"), "w").write(
            scene(pos, (CX, 0, 1.6), (480, 320), 36, spp=16, transparent=False, glb=GLB_POSED))
        k += 1
json.dump(meta, open(os.path.join(HERE, "match_meta.json"), "w"), indent=1)
print("wrote match_*.jolt, sweep_*.jolt")
