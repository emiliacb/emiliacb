#!/usr/bin/env python3
"""Single source of truth for every material (Sculta mat(), Jolteon mat(), gates).

Rules (from building-pbr-material-libraries):
  * metallic is exactly 0 or 1.
  * metals are defined by measured linear F0; the sRGB colour for glTF is derived.
  * dielectrics are defined in sRGB; Jolteon gets the linear conversion.
  * `pt` holds what glTF cannot carry (aniso, scratches, smudge, finish, ...).
  * shot context layers on top (jolt(part, name, dust=..)), never edits the entry.

CLI:  python3 materials.py --check [file.glb ...]   (library gate + GLB gate)
"""
import json
import math
import re
import struct
import subprocess
import sys


# ---------------------------------------------------------------- colour maths
def srgb2lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def lin2srgb(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def v2lin(rgb):
    return tuple(srgb2lin(c) for c in rgb)


def v2srgb(rgb):
    return tuple(lin2srgb(c) for c in rgb)


# Measured F0 windows (linear) from the skill's physics table: (lo, hi) per channel max/min
F0_WINDOWS = {
    "aluminium": ((0.88, 0.95), (0.88, 0.95), (0.88, 0.95)),
    "stainless": ((0.55, 0.62), (0.55, 0.62), (0.55, 0.62)),
    "steel": ((0.54, 0.60), (0.54, 0.60), (0.54, 0.62)),
    "brass": ((0.88, 0.94), (0.74, 0.82), (0.36, 0.48)),
    "zinc": ((0.62, 0.70), (0.62, 0.70), (0.62, 0.72)),
}


def metal(desc, kind, f0, rough, pt=None, ref=None):
    return dict(desc=desc, kind="metal", metal=kind, f0=f0, color=v2srgb(f0),
                metallic=1, rough=rough, pt=pt or {}, ref=ref)


def dielectric(desc, srgb, rough, pt=None, glass=False, ior=1.5, ref=None):
    d = dict(desc=desc, kind="glass" if glass else "dielectric", color=srgb,
             metallic=0, rough=rough, pt=pt or {}, ior=ior, ref=ref)
    if glass:
        d["transmission"] = 1.0
    return d


LIB = {
    # ---- metals (all measured F0, linear) -----------------------------------
    "alu_polished": metal(
        "cast aluminium (3xx series), polished exterior, no lacquer",
        "aluminium", (0.913, 0.922, 0.925), 0.24,
        pt=dict(smudge=0.10, scratches=0.10, scratch_mm=0.01)),
    "alu_cast_raw": metal(
        "cast aluminium, unpolished as-cast interior (stipple, matte)",
        "aluminium", (0.913, 0.922, 0.925), 0.52,
        pt=dict(finish="cast_stipple", cavity=0.35)),
    "alu_satin": metal(
        "stamped / spun aluminium sheet, mill-satin (funnel, hinge strap)",
        "aluminium", (0.913, 0.922, 0.925), 0.36,
        pt=dict(scratches=0.12, scratch_mm=0.01)),
    "stainless_brushed": metal(
        "AISI 304 stainless, brushed (filter plate, hinge pin)",
        "stainless", (0.58, 0.585, 0.59), 0.30,
        pt=dict(aniso=0.35, scratches=0.15, scratch_mm=0.01)),
    "brass_valve": metal(
        "CuZn brass, machined and lightly polished (safety valve)",
        "brass", (0.91, 0.78, 0.42), 0.27,
        pt=dict(scratches=0.10, scratch_mm=0.01)),
    # ---- dielectrics (sRGB) ---------------------------------------------------
    "bakelite_black": dielectric(
        "moulded black phenolic (Bakelite), glossy", (0.050, 0.048, 0.046), 0.26,
        pt=dict(smudge=0.05)),
    "silicone_gasket": dielectric(
        "natural / white-grey silicone gasket", (0.70, 0.69, 0.65), 0.55),
    "glass_clear": dielectric(
        "soda-lime glass, fire-polished, very slight green iron tint",
        (0.965, 0.995, 0.975), 0.015, glass=True, ior=1.52),
    "coffee_liquid": dielectric(
        "brewed espresso, dark brown, glossy liquid surface",
        (0.085, 0.045, 0.030), 0.04, ior=1.34),
    # ---- set dressing (shots only; never in a GLB).  The board's grain colours are derived from this
    #      entry in render/make_shot.py (base x 0.72 .. 1.9), so the colour still lives in one place.
    "walnut_board": dielectric(
        "oiled walnut serving board, satin, procedural grain in the shot shader",
        (0.31344, 0.20591, 0.13328), 0.60, pt=dict(spec=0.3, bevel_mm=2.2)),
    "acrylic_black": dielectric(
        "gloss black cast acrylic slab for dark-field shots", (0.09981, 0.09981, 0.10606), 0.16,
        pt=dict(bevel_mm=1.2)),
    # video set: the floor is a shadow catcher (primary rays see only the backdrop + soft shadows); this entry is what
    # secondary rays see (reflections on the polished parts, bounce light).  A real satin floor with a radial fade
    # shader was tried: grainy fireflies from the glossy floor and a visible horizon, so it was dropped.
    "studio_floor": dielectric(
        "dark charcoal studio floor (shadow catcher in the video set)", (0.10, 0.10, 0.105), 0.60),
    # cutaway marker only (verification renders): flat cut faces, never part of the product
    "section_cut": dielectric(
        "cutaway section face marker (technical-drawing orange), matte", (0.80, 0.33, 0.06), 0.65),
    "coffee_crema": dielectric(
        "espresso crema foam, hazelnut tan, satin", (0.50, 0.31, 0.15), 0.55, ior=1.40),
}

# ---------------------------------------------------------------- emitters
# kwargs that jolteon spec lists for mat(...) -- misspellings are silently ignored by Jolteon,
# so jolt() refuses anything not in the spec.
_SPEC_KW = None
# Implemented by jolteon-dsl (crates/jolteon-dsl/src/lib.rs, `f32_kw("spec")`) but missing from `jolteon spec`;
# verified by a render with and without it.  Everything else must be listed by the spec.
UNLISTED_BUT_IMPLEMENTED = {"spec"}


def spec_kwargs():
    global _SPEC_KW
    if _SPEC_KW is None:
        out = subprocess.run(["jolteon", "spec"], capture_output=True, text=True).stdout
        m = re.search(r'mat\("preset_or_name",(.*?)\)\n', out, re.S)
        names = set(re.findall(r"([a-z_]+)=", m.group(1)))
        _SPEC_KW = names | {"from"} | UNLISTED_BUT_IMPLEMENTED
    return _SPEC_KW


def _n(x):
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _vec(v):
    return "(" + ", ".join(_n(c) for c in v) + ")"


def sculta(name):
    """Full-argument Sculta mat(): never a bare mat('name') (that makes a new grey)."""
    m = LIB[name]
    s = f'mat("{name}", color={_vec(m["color"])}, metallic={m["metallic"]}, roughness={_n(m["rough"])}'
    if m["kind"] == "glass":
        s += f', transmission={_n(m["transmission"])}, ior={_n(m["ior"])}'
    return s + ")"


def _jolt_kwargs(name, ctx):
    m = LIB[name]
    kw = dict(base=_vec(v2lin(m["color"])), metallic=m["metallic"], rough=_n(m["rough"]))
    if m["kind"] == "glass":
        kw["trans"] = _n(m["transmission"])
        kw["ior"] = _n(m["ior"])
    elif m["kind"] == "dielectric" and abs(m["ior"] - 1.5) > 1e-6:
        kw["ior"] = _n(m["ior"])
    for k, v in {**m["pt"], **ctx}.items():
        kw[k] = f'"{v}"' if isinstance(v, str) else (_vec(v) if isinstance(v, tuple) else _n(v))
    bad = set(kw) - spec_kwargs()
    if bad:
        raise ValueError(f"jolt({name}): kwargs not in `jolteon spec`: {sorted(bad)}")
    return kw


def jolt(part, name, **ctx):
    """Override a single-material part with library material `name`."""
    kw = _jolt_kwargs(name, ctx)
    args = ", ".join(f"{k}={v}" for k, v in kw.items())
    return f'{part} = {part} | mat("lk_{part}", {args})'


def jolt_group(var, parts, name, **ctx):
    """One mat() for several parts: `g = a + b` first (| binds tighter than +)."""
    kw = _jolt_kwargs(name, ctx)
    args = ", ".join(f"{k}={v}" for k, v in kw.items())
    return f'{var} = {" + ".join(parts)}\n{var} | mat("lk_{var}", {args})'


def jolt_cut(part, name, cy, **ctx):
    """Single-material part of a CUTAWAY variant: its own material everywhere except the cut
    plane (world y = cy), which is painted with the library's `section_cut` marker."""
    mp, ms = LIB[name], LIB["section_cut"]
    kp = _jolt_kwargs(name, ctx)
    kp.pop("base"), kp.pop("rough")
    rp, rs = v2lin(mp["color"]) if mp["kind"] != "metal" else mp["f0"], v2lin(ms["color"])
    sh = (f"ady=abs(y(pos)-({_n(cy)}));s=max(0,1-ady*4000);"
          f"base=mix(rgb({','.join(_n(c) for c in rp)}),rgb({','.join(_n(c) for c in rs)}),s);"
          f"rough=mix({_n(mp['rough'])},{_n(ms['rough'])},s)")
    if mp["metallic"] == 1:
        sh += ";metallic=1-s"
    args = ", ".join(f"{k}={v}" for k, v in kp.items())
    return f'{part} = {part} | mat("lk_{part}", {args}, shader="{sh}")'


def jolt_dual(part, outer, inner, cx, cy, z0, a0, slope, rim_z=None, cut_y=None, rot_deg=0.0, **ctx):
    """Two-material hollow cast part (octagonal skin outside, raw casting inside).

    The Jolteon mat() override replaces EVERY material of the part, so the outside/inside
    split is rebuilt in a surface shader.  Mask = octagonal norm of the horizontal offset
    from the pot axis compared with the outer skin apothem a(z)=a0+slope*(z-z0): points on
    the skin are 'outer', everything deeper (cavity walls, floors, riser) is 'inner'.
    rim_z: everything above this world height is 'outer' too (machined top rim).
    cut_y: world y of a cutaway plane; faces on it get the `section_cut` marker colour.
    All lengths in METRES, world space (cx, cy, z0 = where the pot is placed).
    The program must stay under Jolteon's 64-op shader limit (this one is ~50, ~62 with cut_y).
    rot_deg != 0 (animation): the part is turned by rot_deg about the vertical axis through (cx, cy); the
    octagon mask is rotated back by -rot_deg (cos/sin as named constants, ~52 ops with rim_z).  Not combined
    with cut_y.  For a part that also moves vertically pass z0 / rim_z already shifted.
    """
    mo, mi = LIB[outer], LIB[inner]
    ko = _jolt_kwargs(outer, ctx)
    ko.pop("base"), ko.pop("rough"), ko.pop("metallic")
    ro, ri = v2lin(mo["color"]), v2lin(mi["color"])
    rim = f"max(m-a+0.0016,zz-({_n(rim_z)}))" if rim_z is not None else "(m-a+0.0016)"
    lin = lambda c: ",".join(_n(x) for x in c)
    if abs(rot_deg) > 1e-9:
        assert cut_y is None, "rotated dual shader has no cutaway variant"
        th = math.radians(rot_deg)
        sh = (
            f"p=pos; px=x(p)-({_n(cx)}); py=y(p)-({_n(cy)}); zz=z(p); cc={_n(math.cos(th))}; ss={_n(math.sin(th))};"
            f"dx=px*cc+py*ss; dy=py*cc-px*ss; adx=abs(dx); ady=abs(dy);"
            f"m=max(max(adx,ady),(adx+ady)*0.70710678);"
            f"a=({_n(a0)})+({_n(slope)})*(zz-({_n(z0)}));"
            f"t=min(1,max(0,{rim}*1200));"
        )
    else:
        sh = (
            f"dx=x(pos)-({_n(cx)}); dy=y(pos)-({_n(cy)}); zz=z(pos); adx=abs(dx); ady=abs(dy);"
            f"m=max(max(adx,ady),(adx+ady)*0.70710678);"
            f"a=({_n(a0)})+({_n(slope)})*(zz-({_n(z0)}));"
            f"t=min(1,max(0,{rim}*1200));"
        )
    if cut_y is None:
        sh += f"base=mix(rgb({lin(ri)}),rgb({lin(ro)}),t);rough=mix({_n(mi['rough'])},{_n(mo['rough'])},t)"
    else:
        ms = LIB["section_cut"]
        # section plane: |y - cut_y| < 0.25 mm; dy above is relative to the pot axis (cy == cut_y here)
        assert abs(cut_y - cy) < 1e-9, "dual+cut assumes the cut plane passes through the pot axis"
        sh += (f"s=max(0,1-ady*4000);"
               f"base=mix(mix(rgb({lin(ri)}),rgb({lin(ro)}),t),rgb({lin(v2lin(ms['color']))}),s);"
               f"rough=mix(mix({_n(mi['rough'])},{_n(mo['rough'])},t),{_n(ms['rough'])},s);metallic=1-s")
    kw = dict(metallic=mo["metallic"], **{k: v for k, v in ko.items()})
    args = ", ".join(f"{k}={v}" for k, v in kw.items())
    return f'{part} = {part} | mat("lk_{part}", {args}, shader="{sh}")'


# ---------------------------------------------------------------- GLB reading
def read_glb_json(path):
    b = open(path, "rb").read()
    magic, ver, length = struct.unpack("<4sII", b[:12])
    off = 12
    while off < length:
        cl, ct = struct.unpack("<II", b[off:off + 8])
        off += 8
        chunk = b[off:off + cl]
        off += cl
        if ct == 0x4E4F534A:
            return json.loads(chunk)
    raise ValueError("no JSON chunk")


def part_materials(glb):
    """node name -> sorted list of material names. Raises if a primitive has no material
    or a material is not in LIB."""
    js = read_glb_json(glb)
    out = {}
    mats = js.get("materials", [])
    for node in js["nodes"]:
        if "mesh" not in node:
            continue
        names = set()
        for prim in js["meshes"][node["mesh"]]["primitives"]:
            if "material" not in prim:
                raise ValueError(f"{glb}: node {node.get('name')} has a primitive without a material")
            mn = mats[prim["material"]]["name"]
            if mn not in LIB:
                raise ValueError(f"{glb}: node {node.get('name')} uses material {mn!r} not in LIB")
            names.add(mn)
        out[node["name"]] = sorted(names)
    return out


def glb_mat_params(glb):
    js = read_glb_json(glb)
    return {m["name"]: m for m in js.get("materials", [])}


# ---------------------------------------------------------------- gates
def check_lib():
    errs = []
    for name, m in LIB.items():
        if m["metallic"] not in (0, 1):
            errs.append(f"{name}: metallic must be 0 or 1")
        if m["kind"] == "metal":
            win = F0_WINDOWS[m["metal"]]
            for ch, (lo, hi), v in zip("rgb", win, m["f0"]):
                if not lo <= v <= hi:
                    errs.append(f"{name}: F0 {ch}={v} outside {m['metal']} window {lo}-{hi}")
            if "irid" in m["pt"]:
                errs.append(f"{name}: irid on metal")
        elif m["kind"] == "dielectric":
            for ch, v in zip("rgb", m["color"]):
                if not 0.03 <= v <= 0.90:
                    errs.append(f"{name}: albedo {ch}={v} outside 0.03..0.90 (sRGB)")
        elif m["kind"] == "glass":
            if not 1.45 <= m["ior"] <= 1.55:
                errs.append(f"{name}: glass ior {m['ior']}")
        if not 1.3 <= m.get("ior", 1.5) <= 1.6:
            errs.append(f"{name}: ior out of range")
        if not m.get("desc"):
            errs.append(f"{name}: missing desc")
        for k in m["pt"]:
            if k not in spec_kwargs():
                errs.append(f"{name}: pt kwarg {k!r} not in jolteon spec")
    return errs


def check_glb(path):
    errs = []
    pm = part_materials(path)  # raises on missing/unknown material
    gm = glb_mat_params(path)
    for name, m in gm.items():
        pbr = m["pbrMetallicRoughness"]
        if pbr["metallicFactor"] not in (0.0, 1.0):
            errs.append(f"{path}: {name} metallicFactor={pbr['metallicFactor']}")
        lib = LIB[name]
        want = [srgb2lin(c) for c in lib["color"]]
        got = pbr["baseColorFactor"][:3]
        if any(abs(a - b) > 2e-3 for a, b in zip(want, got)):
            errs.append(f"{path}: {name} base colour drifted from LIB {got} vs {want}")
        if abs(pbr["roughnessFactor"] - lib["rough"]) > 2e-3:
            errs.append(f"{path}: {name} roughness drifted")
    return pm, errs


if __name__ == "__main__":
    if "--check" in sys.argv:
        files = [a for a in sys.argv[1:] if a.endswith(".glb")]
        errs = check_lib()
        print(f"LIB: {len(LIB)} materials, {len(errs)} problems")
        for f in files:
            pm, e = check_glb(f)
            errs += e
            used = {}
            for node, ms in pm.items():
                for m in ms:
                    used.setdefault(m, []).append(node)
            print(f"{f}: {len(pm)} nodes")
            for m, nodes in sorted(used.items()):
                print(f"   {m:18s} x{len(nodes)}: {', '.join(nodes)[:110]}")
        for e in errs:
            print("ERROR", e)
        sys.exit(1 if errs else 0)
    for n in LIB:
        print(sculta(n))
