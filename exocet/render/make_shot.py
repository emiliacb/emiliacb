#!/usr/bin/env python3
"""make_shot.py SHOT MODEL GRASS POSE ENGINE RES SPP > shot.jolt

Inlines lookdev.jolt.in into shot_SHOT.jolt.in and resolves everything that
depends on the rest pose (pose.json from gen_grass.py): the import transform,
the stencil decals and the soot around the nozzles, all given in world space.
"""
import json
import math
import pathlib
import sys

here = pathlib.Path(__file__).parent
shot, model, grass, pose_path, engine, res, spp = sys.argv[1:8]
pose = json.load(open(pose_path))
TH = math.radians(pose["pitch_deg"])
T = (pose["tx"], pose["ty"], pose["tz"])
R = 0.175


def world(p):
    c, s = math.cos(TH), math.sin(TH)
    x, y, z = p
    return (x * c + z * s + T[0], y + T[1], -x * s + z * c + T[2])


def wdir(v):
    c, s = math.cos(TH), math.sin(TH)
    x, y, z = v
    return (x * c + z * s, y, -x * s + z * c)


def f3(v):
    return "(" + ", ".join(f"{a:.4f}" for a in v) + ")"


def decal(part, name, png, x, phi, w, h, depth=0.07):
    a = math.radians(phi)
    n = (0.0, math.sin(a), math.cos(a))
    up = (0.0, math.cos(a), -math.sin(a))
    if up[2] < 0:                      # keep the text upright on the visible side
        up = tuple(-u for u in up)
    p = world((x, R * n[1], R * n[2]))
    return (f'{part} | decal("{name}", map="{(here.parent / "decals" / png).as_posix()}", '
            f'preset="silkscreen", at={f3(p)}, size=({w}, {h}, {depth}), '
            f'normal={f3(wdir(n))}, up={f3(wdir(up))}, scuff=0.5, opacity=0.92)')


DECALS = "\n".join([
    decal("guidance_section", "exocet_name", "exocet_am39.png", 3.40, 300, 0.64, 0.08),
    decal("tail_section", "maker", "maker.png", 0.56, 292, 0.44, 0.055),
    decal("motor_section", "data_block", "data_block.png", 0.99, 300, 0.24, 0.06),
    decal("center_section", "hoist", "hoist.png", 2.15, 332, 0.2, 0.032),
])

# soot around the twin nozzles (world-space shader on the aft closure)
nz = [world((0.0, sgn * 0.064, 0.0)) for sgn in (-1, 1)]
SOOT = ('aft_closure | mat("aft_paint", from="paint_white", rough=0.5, dust=0.35, edge_wear=0.5, '
        'joint_grime=0.8, joint_mm=4, cavity=0.7, scratches=0.4, scratch_mm=0.08, substrate="metal", '
        f'shader="d1=length(pos-rgb({nz[0][0]:.4f},{nz[0][1]:.4f},{nz[0][2]:.4f})); '
        f'd2=length(pos-rgb({nz[1][0]:.4f},{nz[1][1]:.4f},{nz[1][2]:.4f})); '
        'k=max(0, 1-(min(d1,d2)-0.046)*9); k=k*k*(0.75+0.25*noise(pos*90)); '
        'base=mix(base, rgb(0.035,0.032,0.03), min(k,1)); rough=mix(rough, 0.85, min(k,1))")')

look = (here / "lookdev.jolt.in").read_text()
look = (look.replace("@MODEL@", model).replace("@GRASS@", grass)
        .replace("@PITCH@", f"{pose['pitch_deg']:.4f}")
        .replace("@MOVE@", f"{T[0]:.4f}, {T[1]:.4f}, {T[2]:.4f}")
        .replace("@SOOT@", SOOT).replace("@DECALS@", DECALS))
src = (here / f"shot_{shot}.jolt.in").read_text()
print(src.replace("@LOOKDEV@", look).replace("@ENGINE@", engine)
      .replace("@RES@", res).replace("@SPP@", spp))
