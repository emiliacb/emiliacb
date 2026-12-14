#!/usr/bin/env python3
"""Shot generator: writes out/<shot>.jolt from the GLBs + the material library and renders it.

  make_shot.py --previews [shot ...]   960x600, 24 spp, --no-strict  -> out/previews/<shot>.png
  make_shot.py --renders  [shot ...]   final size, 192+ spp, STRICT  -> renders/<shot>.png
  make_shot.py --list

Every material on every part comes from materials.py (jolt / jolt_group / jolt_dual); nothing is
painted by hand in a shot.  The only shot-level context is dust/smudge-type kwargs.
Jolteon resolves paths against the CURRENT DIRECTORY, so everything runs from out/.
"""
import math
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import make_env as ENV         # noqa: E402
import materials as M          # noqa: E402
import params as P             # noqa: E402

OUT = os.path.join(ROOT, "out")
REN = os.path.join(ROOT, "renders")
PRV = os.path.join(OUT, "previews")

BOARD_T = 0.020          # wooden board thickness (m); objects stand on top of it
n = M._n


# ----------------------------------------------------------------------------- scene pieces
def pot_block(glb, alias, at=(0.0, 0.0), z=0.0, hidden=()):
    """Import the pot GLB un-rotated at (at, z) and override every node from the library.

    No yaw on purpose: the boiler/collector two-material split is a world-space shader whose
    octagon mask is axis-aligned (see materials.jolt_dual).  The camera/env rotate instead.
    In a cutaway GLB every part also carries `section_cut` (the faces on the cut plane); those
    are re-painted by the shader (cut_y) because mat() overrides replace ALL materials of a part.
    """
    pm = M.part_materials(os.path.join(OUT, glb))
    cx, cy = at
    L = [f'pot = import("{glb}", as="{alias}") | move({n(cx)}, {n(cy)}, {n(z)})']
    # outer skin apothem a(z) = a0 + slope*(z - z0); metres, world space
    sb = (P.B_A_TOP - P.B_A_BOT) / P.B_Z_TOP
    sc = (P.C_A_TOP - P.C_A_BOT) / (P.C_Z_TOP - P.C_Z_BOT)
    dual = {
        "boiler": dict(a0=P.B_A_BOT / 1000, slope=sb, z0=z, rim_z=z + P.B_Z_TOP / 1000 - 0.0008),
        "collector": dict(a0=P.C_A_BOT / 1000, slope=sc, z0=z + P.C_Z_BOT / 1000, rim_z=z + P.C_Z_TOP / 1000 - 0.0008),
    }
    group = {}
    for node, mats_ in pm.items():
        has_cut = "section_cut" in mats_
        mats_ = [m for m in mats_ if m != "section_cut"]
        if node in dual:
            d = dual[node]
            L.append(M.jolt_dual(node, "alu_polished", "alu_cast_raw", cx, cy, d["z0"], d["a0"], d["slope"],
                                 rim_z=None if has_cut else d["rim_z"],      # 64-op shader limit: no rim term in the cutaway
                                 cut_y=cy if has_cut else None))
            continue
        if len(mats_) != 1:
            raise SystemExit(f"{glb}: node {node} has {mats_}; add an explicit split for it")
        if node.startswith("rivet_") and not has_cut:
            group.setdefault(mats_[0], []).append(node)
            continue
        L.append(M.jolt_cut(node, mats_[0], cy) if has_cut else M.jolt(node, mats_[0]))
    for mname, nodes in group.items():
        L.append(M.jolt_group("rivets", nodes, mname))
    for h in hidden:
        L.append(f"{h} = {h} | hero(false)")
    return L


def cup_block(glb, alias, at=(0.0, 0.0), yaw=0.0, z=0.0, hidden=()):
    pm = M.part_materials(os.path.join(OUT, glb))
    L = [f'cupgrp = import("{glb}", as="{alias}") | rot(0, 0, {n(yaw)}) | move({n(at[0])}, {n(at[1])}, {n(z)})']
    for node, mats_ in pm.items():
        L.append(M.jolt(node, mats_[0]))
    for h in hidden:
        L.append(f"{h} = {h} | hero(false)")
    return L


def board_block(center=(0.04, 0.0), size=(0.90, 0.62)):
    """Walnut-like serving board: Jolteon box + procedural surface shader (<= 64 shader ops).
    Material entry `walnut_board` comes from the library; the two grain colours are scaled from its base."""
    base = M.v2lin(M.LIB["walnut_board"]["color"])
    lo = ",".join(M._n(c * k) for c, k in zip(base, (0.725, 0.714, 0.6875)))
    hi = ",".join(M._n(c * k) for c, k in zip(base, (1.875, 2.0, 1.875)))
    sh = (
        "px=x(pos);py=y(pos);"
        "n1=noise(rgb(px*2.0,py*40,0.37));"
        "n2=noise(rgb(px*5,py*120,1.7));"
        "r=fract(py*14+2.2*n1+0.5*sin(px*5));"
        "t=min(1,max(0,0.42*abs(r*2-1)+0.34*n1+0.16*n2));"
        f"base=mix(rgb({lo}),rgb({hi}),t);"
        "rough=0.58+0.08*n2"
    )
    c = center
    return [
        f'board = box({n(size[0])}, {n(size[1])}, {n(BOARD_T)}, z0=0) | move({n(c[0])}, {n(c[1])}, 0)',
        M.jolt("board", "walnut_board", shader=sh),
        "board = board | hero(false)",
    ]


def slab_block(center=(0.0, 0.0), size=(0.70, 0.46)):
    """Black acrylic slab for the dark-field cup shot (set dressing; material `acrylic_black` from the library)."""
    return [
        f'board = box({n(size[0])}, {n(size[1])}, {n(BOARD_T)}, z0=0) | move({n(center[0])}, {n(center[1])}, 0)',
        M.jolt("board", "acrylic_black"),
        "board = board | hero(false)",
    ]


def camera_block(target, dist, az, el, lens, fstop=0.0, focus=None, shift=None):
    a, e = math.radians(az), math.radians(el)
    pos = (target[0] + dist * math.sin(a) * math.cos(e),
           target[1] - dist * math.cos(a) * math.cos(e),
           target[2] + dist * math.sin(e))
    extra = f", fstop={n(fstop)}, focus={n(focus if focus else dist)}" if fstop else ""
    if shift:
        extra += f", shift=({n(shift[0])}, {n(shift[1])})"
    return (f"cam = camera(lens={n(lens)}, pos=({n(pos[0])}, {n(pos[1])}, {n(pos[2])}), "
            f"target=({n(target[0])}, {n(target[1])}, {n(target[2])}){extra})")


# ----------------------------------------------------------------------------- shots
Z0 = BOARD_T      # standing height with the board

COOL, WARM, WHITE = (0.86, 0.93, 1.0), (1.0, 0.93, 0.84), (1.0, 0.98, 0.95)
HID = ("funnel", "filter_plate", "gasket")        # internals that a closed pot hides completely

SHOTS = {
    # three-quarter hero: pot + filled glass cup on the walnut board
    "hero": dict(
        pot=dict(glb="moka.glb", at=(0.0, 0.0), hidden=HID),
        cup=dict(glb="cup_filled.glb", at=(0.088, -0.098), yaw=-24, hidden=("coffee",)),
        board=True, cam=dict(target=(0.040, -0.02, 0.074), dist=0.62, az=-27, el=10, lens=70),
        env=dict(plan=[(3.0, 10, 16, COOL), (14.0, -10, 16, WHITE), (0.0, 0, 0, None), (8.0, -8, 12, WARM)]),
        env_rot=0, res=(1920, 1200), spp=896),
    # catalogue shot, pot alone, slightly low, lid closed
    "pot": dict(
        pot=dict(glb="moka.glb", at=(0.0, 0.0), hidden=HID),
        cup=None, board=True, cam=dict(target=(0.015, 0.0, 0.088), dist=0.85, az=-34, el=7, lens=85),
        env=dict(plan=[(3.0, 10, 16, COOL), (14.0, -10, 16, WHITE), (0.0, 0, 0, None), (9.0, -8, 12, WARM)]),
        env_rot=0, res=(1280, 1600), spp=896),
    # lid open, looking into the collector
    "open": dict(
        pot=dict(glb="moka_open.glb", at=(0.0, 0.0), hidden=HID),
        cup=None, board=True, cam=dict(target=(0.015, 0.0, 0.122), dist=0.50, az=-34, el=44, lens=70),
        env=dict(key=4.0, plan=[(3.0, 10, 16, COOL), (14.0, -10, 16, WHITE), (0.0, 0, 0, None), (8.0, -8, 12, WARM)]),
        env_rot=0, ev=-0.2, res=(1440, 900), spp=896),
    # glass cup with coffee, dark-field on black acrylic, shallow depth of field
    "cup": dict(
        pot=None, cup=dict(glb="cup_filled.glb", at=(0.0, 0.0), yaw=-32, hidden=("coffee",)),
        board="black", dark_field=True, env="cup",
        cam=dict(target=(0.010, 0.0, 0.032), dist=0.34, az=-14, el=12, lens=100, fstop=5.6),
        env_rot=0, res=(1440, 900), spp=512),
    # hinge / handle / valve detail
    "detail": dict(
        pot=dict(glb="moka.glb", at=(0.0, 0.0), hidden=HID),
        cup=None, board=True, cam=dict(target=(0.050, 0.0, 0.122), dist=0.40, az=48, el=20, lens=100, fstop=6.3),
        crop=True,
        env=dict(plan=[(3.0, 10, 16, COOL), (14.0, -10, 16, WHITE), (0.0, 0, 0, None), (8.0, -12, 10, WARM)]),
        env_rot=0, res=(1440, 900), spp=896),
    # cutaway (y>0 half removed): funnel, filter plate, gasket, riser, wall thickness
    "cut": dict(
        pot=dict(glb="moka_cut.glb", at=(0.0, 0.0), hidden=()),
        cup=None, board=True, cam=dict(target=(0.010, 0.0, 0.085), dist=0.80, az=172, el=10, lens=85),
        env_rot=0, res=(1440, 900), spp=640),
}


def write_env(name, shot):
    """out/env_<shot>.hdr: facet-derived rig when the shot has an `env` plan, else the generic studio."""
    if shot.get("env") == "cup":
        boxes = ENV.cup_rig()
    elif shot.get("env"):
        boxes, desc = ENV.facet_rig(shot["cam"]["az"], shot["env"]["plan"], key=shot["env"].get("key", 16.0))
        boxes += shot["env"].get("extra", [])
        print(f"[{name}] facets (psi_n, psi_r, level): {desc}")
    else:
        boxes = None
    ENV.write_hdr(os.path.join(OUT, f"env_{name}.hdr"), ENV.build(boxes))


def build_jolt(name, shot, res, spp, final):
    write_env(name, shot)
    L = ["# generated by render/make_shot.py -- do not edit by hand",
         f'rig = env("env_{name}.hdr", ev=0.0, rot={n(shot["env_rot"] - shot["cam"]["az"])}, bg_ev=-1)',
         ]
    if shot.get("floor"):
        L.append('floor = plane(14) | mat("lk_floor", base=(0.012, 0.012, 0.012), metallic=0, rough=0.55) | hero(false)')
    z = 0.0
    if shot["board"]:
        L += slab_block() if shot["board"] == "black" else board_block()
        z = Z0
    if shot["pot"]:
        p = shot["pot"]
        L += pot_block(p["glb"], "moka", at=p["at"], z=z, hidden=p["hidden"])
    if shot["cup"]:
        c = shot["cup"]
        L += cup_block(c["glb"], "cupg", at=c["at"], yaw=c["yaw"], z=z, hidden=c["hidden"])
    cam = dict(shot["cam"])
    if shot["board"]:
        cam["target"] = (cam["target"][0], cam["target"][1], cam["target"][2] + z)
    L.append(camera_block(**cam))
    L.append(f'render(engine="pt", res=({res[0]}, {res[1]}), spp={spp}, tone="agx", denoise="atrous", '
             f'seed=7, ev={n(shot.get("ev", 0.0))}{", dark_field=true" if shot.get("dark_field") else ""}'
             f'{", crop=true" if shot.get("crop") else ""}, '
             f'strict={"true" if final else "false"})')
    return "\n".join(L) + "\n"


def run(name, final, only_write=False, res_override=None, spp_override=None):
    shot = SHOTS[name]
    if final:
        res, spp, png = shot["res"], shot.get("spp", 768), os.path.join(REN, f"{name}.png")
    else:
        w, h = shot["res"]
        k = 960 / max(w, h) if max(w, h) > 960 else 1.0
        res, spp, png = (int(w * k) // 2 * 2, int(h * k) // 2 * 2), 24, os.path.join(PRV, f"{name}.png")
    if res_override:
        res = res_override
    if spp_override:
        spp = spp_override
    os.makedirs(os.path.dirname(png), exist_ok=True)
    path = os.path.join(OUT, f"shot_{name}.jolt")
    open(path, "w").write(build_jolt(name, shot, res, spp, final))
    if only_write:
        return True
    cmd = ["jolteon", "eval", f"shot_{name}.jolt", "--out", png] + ([] if final else ["--no-strict"])
    t0 = time.time()
    r = subprocess.run(cmd, cwd=OUT, capture_output=True, text=True)
    dt = time.time() - t0
    log = (r.stdout + r.stderr)
    open(os.path.join(OUT, f"shot_{name}.log"), "w").write(log)
    ok = r.returncode == 0 and os.path.exists(png)
    print(f"[{name}] {'ok' if ok else 'FAILED'} {res[0]}x{res[1]}@{spp}spp {dt:.0f}s -> {png}")
    if not ok:
        print(log[-2500:])
    return ok


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--list" in sys.argv:
        print("\n".join(SHOTS))
        sys.exit(0)
    final = "--renders" in sys.argv
    opt = {a.split("=")[0]: a.split("=")[1] for a in sys.argv[1:] if a.startswith("--") and "=" in a}
    ro = tuple(int(v) for v in opt["--res"].split("x")) if "--res" in opt else None
    so = int(opt["--spp"]) if "--spp" in opt else None
    names = args or list(SHOTS)
    allok = True
    for nm in names:
        allok &= bool(run(nm, final, only_write="--write" in sys.argv, res_override=ro, spp_override=so))
    sys.exit(0 if allok else 1)
