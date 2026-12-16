#!/usr/bin/env python3
"""make_shot.py SHOT MODEL GRASS POSE ENGINE RES SPP > shot.jolt

Inlines lookdev.jolt.in into shot_SHOT.jolt.in and resolves everything that
depends on the rest pose (pose.json from gen_grass.py): the import transform,
the stencil decals and the soot around the nozzles, all given in world space.
Every part gets its library material (../materials.py) plus field weathering.
"""
import json
import math
import pathlib
import sys

here = pathlib.Path(__file__).parent
sys.path.insert(0, str(here.parent))
from materials import LIB, jolt, part_materials, srgb2lin  # noqa: E402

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
SOOT = (f"d1=length(pos-rgb({nz[0][0]:.4f},{nz[0][1]:.4f},{nz[0][2]:.4f})); "
        f"d2=length(pos-rgb({nz[1][0]:.4f},{nz[1][1]:.4f},{nz[1][2]:.4f})); "
        "k=max(0, 1-(min(d1,d2)-0.046)*9); k=k*k*(0.75+0.25*noise(pos*90)); "
        "base=mix(base, rgb(0.035,0.032,0.03), min(k,1)); rough=mix(rough, 0.85, min(k,1))")
# field dirt: low-frequency mottling, streaks, earth splashed on the underside
DIRT = ("g=noise(pos*2.5); st=noise(rgb(x(pos)*38, y(pos)*38, z(pos)*2.5)); low=max(0, 1-z(pos)*2.3); "
        "base=base*(0.88+0.12*g-0.12*max(0, st*2-1)); "
        "base=mix(base, rgb(0.28,0.24,0.16), min(0.65, low*low*(0.5+0.9*g)))")
EARTH = (0.42, 0.37, 0.28)
FIELD = {   # weathering on top of each library material, for a round lying in a field
    "paint_white": dict(dust=0.35, dust_color=EARTH, wear_bias=(0, 0, 1), edge_wear=0.4, wear_mm=1.2,
                        joint_grime=0.8, joint_mm=5, cavity=0.7, scratches=0.3, scratch_mm=0.08,
                        smudge=0.3, shader=DIRT),
    "paint_white_surface": dict(dust=0.3, dust_color=EARTH, edge_wear=0.7, wear_mm=1.6, scratches=0.4,
                                scratch_mm=0.08, shader=DIRT),
    "band_navy": dict(dust=0.25, dust_color=EARTH, edge_wear=0.5, wear_mm=1.0, scratches=0.4),
    "radome_grey": dict(dust=0.3, dust_color=EARTH, scratches=0.25, smudge=0.4),
    "burnt_steel": dict(dust=0.2, dust_color=EARTH,   # carbon deposit over the heat-tinted steel
                        shader="k=0.72+0.2*noise(pos*60); base=mix(base, rgb(0.03,0.028,0.026), k); "
                               "rough=mix(rough, 0.85, k)"),
    "zinc_steel": dict(dust=0.3, dust_color=EARTH, edge_wear=0.6, scratches=0.5),
}
# on a service round the skin screws are painted over with the topcoat; the steel shows
# where the paint has chipped off the head
_pw = LIB["paint_white"]
FIELD["fastener_steel"] = dict(base=srgb2lin(_pw["color"]), metallic=0, rough=_pw["rough"], ior=1.5,
                               coat=0.15, coat_rough=0.3, substrate="metal", edge_wear=0.7, wear_mm=0.4,
                               cavity=0.8, dust=0.35, dust_color=EARTH)
mats = []
for part, mat in sorted(part_materials(here / model).items()):
    extra = dict(FIELD.get(mat, dict(dust=0.2, dust_color=EARTH)))
    if part == "aft_closure":
        extra.update(rough=0.5, edge_wear=0.5, joint_mm=4, cavity=0.7, scratches=0.4, shader=SOOT)
    mats.append(jolt(part, mat, **extra))
MATERIALS = "\n".join(mats)

look = (here / "lookdev.jolt.in").read_text()
look = (look.replace("@MODEL@", model).replace("@GRASS@", grass)
        .replace("@PITCH@", f"{pose['pitch_deg']:.4f}")
        .replace("@MOVE@", f"{T[0]:.4f}, {T[1]:.4f}, {T[2]:.4f}")
        .replace("@MATERIALS@", MATERIALS).replace("@DECALS@", DECALS))
src = (here / f"shot_{shot}.jolt.in").read_text()
print(src.replace("@LOOKDEV@", look).replace("@ENGINE@", engine)
      .replace("@RES@", res).replace("@SPP@", spp))
