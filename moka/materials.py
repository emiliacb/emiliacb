"""Material library: the ONLY place a material is defined.

Every output is generated from LIB:
  * Sculta  `mat()`  -> sculta(name)
  * Jolteon `mat()`  -> jolt(group, name, **ctx)
  * glTF extensions Sculta cannot write (KHR_materials_volume) -> gltf_extensions(name)
  * the gate that fails the build -> check_library() / audit_glb(path)

Colour convention (building-pbr-material-libraries):
  * dielectrics: `srgb` (display sRGB) in the library, converted to linear for Jolteon `base=`
  * metals: `f0` = measured LINEAR F0, converted to sRGB for Sculta/glTF `color=`
"""
import json
import struct
import sys

# --------------------------------------------------------------------------- colour


def srgb2lin(c):
    def one(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return tuple(one(v) for v in c)


def lin2srgb(c):
    def one(v):
        return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
    return tuple(one(v) for v in c)


# Measured linear F0 ranges (physics table of building-pbr-material-libraries).
F0_TABLE = {
    "aluminium": ((0.90, 0.90, 0.90), (0.93, 0.93, 0.93)),
    "stainless": ((0.55, 0.55, 0.53), (0.60, 0.60, 0.60)),
    "nickel": ((0.64, 0.59, 0.51), (0.68, 0.63, 0.55)),
}

# --------------------------------------------------------------------------- library
# kind: metal | dielectric | glass (transmissive solid) | liquid (transmissive solid)
# pt:   what glTF cannot carry -> Jolteon-only kwargs (finish, wear, dust, coat...)
# vol:  KHR_materials_volume (attenuationColor LINEAR, attenuationDistance metres)

LIB = {
    # --- moka pot -----------------------------------------------------------
    "alu_cast_satin": dict(
        desc="Pressure-cast Al-Si alloy, exterior polished (new pot: reflections "
             "stay readable but soft). Bare metal, no coating.",
        kind="metal", metal="aluminium", f0=(0.912, 0.914, 0.918), rough=0.12,
        # bare metal: no coating to chip, so no edge_wear; scratches/wear keep the
        # alloy's own F0 (Jolteon's default wear_color is a darker blue-grey)
        pt=dict(smudge=0.10, smudge_mm=14.0, scratches=0.35, scratch_mm=0.012,
                wear_color=(0.912, 0.914, 0.918), substrate="metal", bevel_mm=0.35)),
    "alu_cast_raw": dict(
        desc="Same casting, interior left as-cast (not polished): rougher, "
             "stippled; darkened only by roughness/cavity, F0 unchanged.",
        kind="metal", metal="aluminium", f0=(0.912, 0.914, 0.918), rough=0.55,
        pt=dict(finish="cast_stipple", cavity=0.25, wear_color=(0.912, 0.914, 0.918),
                substrate="metal", bevel_mm=0.2)),
    "alu_machined": dict(
        desc="Turned aluminium: thread flanks and sealing faces cut on the lathe.",
        kind="metal", metal="aluminium", f0=(0.912, 0.914, 0.918), rough=0.26,
        # no aniso: Sculta GLBs carry no tangents, so the groove direction would be arbitrary
        pt=dict(bevel_mm=0.1)),
    "alu_sheet": dict(
        desc="Deep-drawn aluminium sheet 0.8 mm (funnel, filter plate), satin.",
        kind="metal", metal="aluminium", f0=(0.912, 0.914, 0.918), rough=0.36,
        pt=dict(smudge=0.05, wear_color=(0.912, 0.914, 0.918), substrate="metal")),
    "phenolic_black": dict(
        desc="Black phenolic thermoset (bakelite) moulding, semi-gloss as-moulded.",
        kind="dielectric", srgb=(0.040, 0.039, 0.038), rough=0.24,
        pt=dict(smudge=0.06, bevel_mm=0.5, edge_wear=0.05, substrate="polymer")),
    "rubber_nbr": dict(
        desc="Food-grade NBR rubber gasket, matte moulded.",
        kind="dielectric", srgb=(0.045, 0.043, 0.042), rough=0.78, pt=dict()),
    "steel_stainless": dict(
        desc="AISI 304 stainless (hinge pin, screws), passivated, lightly polished.",
        kind="metal", metal="stainless", f0=(0.580, 0.575, 0.560), rough=0.24,
        pt=dict(bevel_mm=0.1)),
    "nickel_plated": dict(
        desc="Electroless-nickel plated brass (safety valve body).",
        kind="metal", metal="nickel", f0=(0.660, 0.610, 0.530), rough=0.20,
        pt=dict(bevel_mm=0.15)),
    # --- glass cup ------------------------------------------------------------
    "glass_soda_lime": dict(
        desc="Pressed, tempered soda-lime glass; faint green-cyan from iron oxide "
             "shows only through long paths (thick base, edges).",
        kind="glass", srgb=(1.0, 1.0, 1.0), rough=0.0, ior=1.52, transmission=1.0,
        vol=dict(color=(0.72, 0.88, 0.82), dist=0.10), pt=dict()),
    "coffee": dict(
        desc="Moka-brewed coffee (~3x filter strength): near-opaque in bulk, "
             "red-brown where thin. Beer-Lambert: 42/16/5 % left after 3 mm.",
        kind="liquid", srgb=(1.0, 1.0, 1.0), rough=0.02, ior=1.34, transmission=1.0,
        vol=dict(color=(0.42, 0.16, 0.05), dist=0.003), pt=dict()),
    "crema_foam": dict(
        desc="Coffee foam (fine bubbles): diffuse hazel-brown, slightly glossy.",
        kind="dielectric", srgb=(0.52, 0.33, 0.18), rough=0.45,
        # micro-mottling of the foam ("tiger" flecks), +-25 % around the library tone
        pt=dict(shader="n=noise(pos*1100+noise(pos*300)*2.2); base=base*(0.75+0.5*n)")),
    # --- set ------------------------------------------------------------------
    "stone_honed": dict(
        desc="Honed dark grey limestone worktop (set), low gloss.",
        kind="dielectric", srgb=(0.20, 0.195, 0.19), rough=0.55,
        # domain-warped mottling (3-15 cm) + faint grain (~4 mm); modulates the library base
        pt=dict(shader="w=noise(pos*9+noise(pos*29)*1.7); f=noise(pos*260); "
                       "base=base*(0.85+0.30*w+0.035*f); rough=rough+0.10*(w-0.5)")),
    "backdrop_paper": dict(
        desc="Charcoal warm-grey seamless studio paper (set, low-key).",
        kind="dielectric", srgb=(0.17, 0.168, 0.165), rough=0.9,
        pt=dict(shader="base=base*(0.95+0.10*noise(pos*4))")),
}

TRANSMISSIVE = ("glass", "liquid")


def entry(name):
    if name not in LIB:
        raise KeyError(f"material '{name}' is not in the library")
    return LIB[name]


def linear_base(name):
    e = entry(name)
    return e["f0"] if e["kind"] == "metal" else srgb2lin(e["srgb"])


def srgb_color(name):
    e = entry(name)
    return lin2srgb(e["f0"]) if e["kind"] == "metal" else e["srgb"]


def metallic(name):
    return 1 if entry(name)["kind"] == "metal" else 0


def _f(v):
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _t(c):
    return "(" + ", ".join(_f(v) for v in c) + ")"


# --------------------------------------------------------------------------- Sculta


def sculta(name):
    """Full-argument Sculta mat() (never a bare mat("name") -> default grey)."""
    e = entry(name)
    args = [f'"{name}"', f"color={_t(srgb_color(name))}", f"metallic={metallic(name)}",
            f"roughness={_f(e['rough'])}"]
    if e["kind"] in TRANSMISSIVE:
        args += [f"transmission={_f(e['transmission'])}", f"ior={_f(e['ior'])}"]
    return "mat(" + ", ".join(args) + ")"


def gltf_extensions(name):
    """Extensions Sculta's exporter cannot write; injected into the GLB post-export."""
    e = entry(name)
    ext = {}
    if "vol" in e:
        ext["KHR_materials_volume"] = {
            "thicknessFactor": 0.0,  # real (closed) volume, not a thin-wall hint
            "attenuationDistance": e["vol"]["dist"],
            "attenuationColor": list(e["vol"]["color"]),
        }
    return ext


# --------------------------------------------------------------------------- Jolteon

# mat() kwargs printed by `jolteon spec` (v0.1.0) ...
JOLT_SPEC_KWARGS = {
    "from", "base", "metallic", "rough", "aniso", "ior", "trans", "dispersion", "bevel_mm",
    "finish", "bump_mm", "grain_mm", "smudge", "edge_wear", "wear_mm", "wear_bias",
    "substrate", "cavity", "joint_grime", "joint_mm", "dust", "dust_color", "scratches",
    "scratch_mm", "collimated", "eyebox_deg", "speckle", "speckle_mm", "normal_map",
    "disp_map", "disp_mm", "triplanar_mm", "shader", "shader_file", "coat", "coat_rough",
    "fuzz", "irid", "emission",
}
# ... plus kwargs the parser accepts but `spec` omits (read in jolteon-dsl/src/lib.rs, mat()).
JOLT_SOURCE_KWARGS = {"trans_color", "spec", "diff_rough", "emission_color", "wear_color",
                      "wear_rough", "smudge_mm"}
JOLT_KWARGS = JOLT_SPEC_KWARGS | JOLT_SOURCE_KWARGS
JOLT_PRESETS = {"brushed_steel", "steel", "gold", "copper", "glass", "clear_glass",
                "frosted_glass", "car_paint", "ceramic", "porcelain", "velvet", "cloth",
                "iridescent", "clay", "matte"}


def _jv(v):
    if isinstance(v, str):
        return f'"{v}"'
    if isinstance(v, (tuple, list)):
        return _t(v)
    return _f(v)


def jolt(group, name, src=None, lk=None, **ctx):
    """`group | mat("lk_<name>", from="<name>", base=LINEAR, ...)`.

    `from=` copies the GLB material `src` (default: same name) -- it keeps the volume
    depth that mat() cannot set -- then the library re-asserts the numbers and adds
    Jolteon-only detail.
    Shot context (dust, extra wear...) layers on top via **ctx, never by editing LIB.
    """
    e = entry(name)
    lk = lk or f"lk_{name}"
    if lk in LIB or lk in JOLT_PRESETS:
        raise ValueError(f"look-dev name '{lk}' collides with a GLB material or preset")
    kw = {"from": src or name, "base": linear_base(name), "metallic": metallic(name),
          "rough": e["rough"]}
    if e["kind"] in TRANSMISSIVE:
        kw.update(trans=e["transmission"], ior=e["ior"])
        if "vol" in e:
            kw["trans_color"] = e["vol"]["color"]
    kw.update(e.get("pt", {}))
    kw.update(ctx)
    bad = set(kw) - JOLT_KWARGS
    if bad:
        raise ValueError(f"jolt(): unknown Jolteon mat() kwargs {sorted(bad)}")
    body = ", ".join([f'"{lk}"'] + [f"{k}={_jv(v)}" for k, v in kw.items()])
    return f"{group} | mat({body})"


# --------------------------------------------------------------------------- gate


def check_library():
    errors, warnings = [], []
    for name, e in LIB.items():
        if "desc" not in e or len(e["desc"]) < 10:
            errors.append(f"{name}: missing desc")
        m = metallic(name)
        if m not in (0, 1):
            errors.append(f"{name}: metallic {m} not in (0,1)")
        if e["kind"] == "metal":
            lo, hi = F0_TABLE[e["metal"]]
            for v, a, b in zip(e["f0"], lo, hi):
                if not (a <= v <= b):
                    errors.append(f"{name}: F0 {e['f0']} outside {e['metal']} {lo}..{hi}")
                    break
        elif e["kind"] == "dielectric":
            for v in e["srgb"]:
                if not (0.03 <= v <= 0.90):
                    errors.append(f"{name}: dielectric albedo {e['srgb']} outside 0.03..0.90 sRGB")
                    break
            if "ior" in e and not (1.45 <= e["ior"] <= 1.55):
                errors.append(f"{name}: dielectric IOR {e['ior']} outside 1.45..1.55")
        else:  # transmissive: albedo rule does not apply, IOR must be physical
            if not (1.30 <= e["ior"] <= 1.60):
                errors.append(f"{name}: IOR {e['ior']} not a glass/liquid IOR")
            if "vol" not in e:
                warnings.append(f"{name}: transmissive without volume absorption")
        if not (0.0 <= e["rough"] <= 1.0):
            errors.append(f"{name}: roughness {e['rough']}")
        if e.get("pt", {}).get("irid"):
            warnings.append(f"{name}: thin-film irid set; only for genuinely iridescent finishes")
        bad = set(e.get("pt", {})) - JOLT_KWARGS
        if bad:
            errors.append(f"{name}: pt kwargs not accepted by Jolteon mat(): {sorted(bad)}")
    return errors, warnings


def read_glb(path):
    data = open(path, "rb").read()
    length, kind = struct.unpack_from("<I4s", data, 12)
    assert kind == b"JSON", path
    return json.loads(data[20:20 + length]), data


def write_glb(path, gltf, data):
    """Rewrite the JSON chunk, keep the BIN chunk byte-identical."""
    old_len = struct.unpack_from("<I", data, 12)[0]
    rest = data[20 + old_len:]
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + len(rest)
    out = struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js + rest
    open(path, "wb").write(out)


def inject_extensions(path):
    """Add library-defined glTF extensions Sculta cannot export (KHR_materials_volume)."""
    gltf, data = read_glb(path)
    used = set(gltf.get("extensionsUsed", []))
    n = 0
    for m in gltf.get("materials", []):
        ext = gltf_extensions(m["name"]) if m.get("name") in LIB else {}
        if ext:
            m.setdefault("extensions", {}).update(ext)
            used |= set(ext)
            n += 1
    if n:
        gltf["extensionsUsed"] = sorted(used)
        write_glb(path, gltf, data)
    return n


def part_materials(path):
    """node name -> [material names]; raises if a primitive has no / a foreign material."""
    gltf, _ = read_glb(path)
    mats = gltf.get("materials", [])
    out = {}
    for node in gltf.get("nodes", []):
        if "mesh" not in node:
            continue
        name = node.get("name") or f"node{len(out)}"
        names = []
        for prim in gltf["meshes"][node["mesh"]]["primitives"]:
            if "material" not in prim:
                raise ValueError(f"{path}: node '{name}' has a primitive without material")
            mname = mats[prim["material"]].get("name")
            if mname not in LIB:
                raise ValueError(f"{path}: node '{name}' uses '{mname}', not in the library")
            names.append(mname)
        out[name] = sorted(set(names))
    return out


def audit_glb(path, expect_parts=None, allowed_sets=None):
    """Gate 1+2 on an exported GLB. Returns a report string, raises on failure."""
    gltf, _ = read_glb(path)
    errors = []
    pm = part_materials(path)
    for m in gltf.get("materials", []):
        name = m.get("name")
        pbr = m.get("pbrMetallicRoughness", {})
        mf = pbr.get("metallicFactor", 1.0)
        if mf not in (0, 1, 0.0, 1.0):
            errors.append(f"material {name}: metallicFactor {mf} not 0/1")
        if name in LIB and float(mf) != metallic(name):
            errors.append(f"material {name}: GLB metallic {mf} != library {metallic(name)}")
        if name in LIB and "vol" in LIB[name]:
            if "KHR_materials_volume" not in m.get("extensions", {}):
                errors.append(f"material {name}: missing KHR_materials_volume")
    if expect_parts is not None:
        missing = sorted(set(expect_parts) - set(pm))
        extra = sorted(set(pm) - set(expect_parts))
        if missing:
            errors.append(f"missing parts: {missing}")
        if extra:
            errors.append(f"unexpected parts: {extra}")
    if allowed_sets:
        for part, ms in pm.items():
            allowed = allowed_sets.get(part)
            if allowed is not None and set(ms) != set(allowed):
                errors.append(f"part {part}: materials {ms}, expected {sorted(allowed)}")
    per_mat = {}
    for part, ms in pm.items():
        for m in ms:
            per_mat.setdefault(m, []).append(part)
    if errors:
        raise SystemExit(f"GLB audit FAILED for {path}:\n  " + "\n  ".join(errors))
    lines = [f"GLB audit OK: {path}: {len(pm)} mesh nodes, {len(per_mat)} materials"]
    for m, parts in sorted(per_mat.items()):
        lines.append(f"  {m:16s} x{len(parts):3d}  {', '.join(sorted(parts)[:8])}"
                     + (" ..." if len(parts) > 8 else ""))
    return "\n".join(lines)


if __name__ == "__main__":
    errs, warns = check_library()
    for w in warns:
        print("WARN", w)
    if errs:
        print("\n".join("ERROR " + e for e in errs))
        sys.exit(1)
    print(f"material library OK: {len(LIB)} entries")
