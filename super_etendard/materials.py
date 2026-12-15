"""Super Etendard material library - the ONLY place a material is defined.

color = sRGB display value (what Sculta writes to glTF after conversion).
Metals are defined from linear F0 and converted with lin2srgb.
pt = extra Jolteon-only parameters (coat, wear, dust ...).
Every name is prefixed `se_` so it can never collide with a Jolteon preset or
another asset's GLB material.
"""


def lin2srgb(c):
    def f(v):
        return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
    return tuple(round(f(v), 4) for v in c)


def srgb2lin(c):
    def f(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return tuple(round(f(v), 5) for v in c)


# Aeronavale / COAN scheme: dark blue-grey upper surfaces, white undersides.
# Exact FS numbers not confirmed (assumed: grey ~ FS 36173-ish blue grey).
LIB = {
    # ---- airframe paint (satin polyurethane over primer) -------------------
    "se_paint_grey": dict(desc="satin PU topcoat, dark blue-grey upper surfaces",
                          color=(0.355, 0.392, 0.430), metallic=0, rough=0.46,
                          pt=dict(ior=1.5, coat=0.12, coat_rough=0.35, edge_wear=0.18,
                                  substrate="metal", cavity=0.35, dust=0.08)),
    "se_paint_white": dict(desc="satin PU topcoat, white undersides / gear / intake ducts",
                           color=(0.835, 0.835, 0.815), metallic=0, rough=0.40,
                           pt=dict(ior=1.5, coat=0.12, coat_rough=0.3, edge_wear=0.12,
                                   substrate="metal", cavity=0.45, dust=0.10)),
    "se_radome": dict(desc="black-painted glass-fibre radome (photos: short black nose cone), no metal under",
                      color=(0.060, 0.062, 0.066), metallic=0, rough=0.38,
                      pt=dict(ior=1.5, coat=0.15, coat_rough=0.3, edge_wear=0.20,
                              substrate="polymer")),
    "se_paint_black": dict(desc="matt black paint (anti-glare, hook bands, antenna bases)",
                           color=(0.045, 0.045, 0.048), metallic=0, rough=0.62,
                           pt=dict(ior=1.5, edge_wear=0.15, substrate="metal")),
    "se_duct": dict(desc="intake duct interior, dark grey (photos: the D intakes read dark inside)",
                    color=(0.150, 0.155, 0.160), metallic=0, rough=0.62,
                    pt=dict(ior=1.5, dust=0.10, cavity=0.3)),
    "se_primer": dict(desc="zinc-chromate-free grey primer on cut/inner faces",
                      color=(0.52, 0.53, 0.50), metallic=0, rough=0.70, pt=dict(ior=1.5)),
    # ---- cockpit -----------------------------------------------------------
    "se_cockpit_grey": dict(desc="matt dark-grey cockpit interior paint",
                            color=(0.20, 0.21, 0.215), metallic=0, rough=0.66,
                            pt=dict(ior=1.5, edge_wear=0.25, substrate="metal")),
    "se_panel_black": dict(desc="matt black instrument panel / consoles",
                           color=(0.050, 0.050, 0.055), metallic=0, rough=0.55, pt=dict(ior=1.5)),
    "se_cushion": dict(desc="olive drab nylon seat cushions and harness",
                       color=(0.27, 0.28, 0.19), metallic=0, rough=0.88,
                       pt=dict(ior=1.5, fuzz=0.35)),
    "se_handle_yellow": dict(desc="yellow painted ejection handle",
                             color=(0.86, 0.66, 0.06), metallic=0, rough=0.42,
                             pt=dict(ior=1.5, coat=0.2)),
    "se_glass": dict(desc="stretched acrylic canopy, clear", color=(0.97, 0.97, 0.97),
                     metallic=0, rough=0.02, transmission=1.0, ior=1.49,
                     pt=dict(ior=1.49, trans=1.0)),
    # ---- undercarriage -----------------------------------------------------
    "se_tyre": dict(desc="aircraft tyre rubber, slightly worn", color=(0.050, 0.050, 0.052),
                    metallic=0, rough=0.82, pt=dict(ior=1.5, dust=0.15)),
    "se_chrome": dict(desc="hard-chrome oleo piston (F0 chromium 0.55 linear)",
                      color=lin2srgb((0.55, 0.555, 0.56)), metallic=1, rough=0.10, pt=dict()),
    # ---- engine ------------------------------------------------------------
    "se_nozzle": dict(desc="heat-blackened jet pipe (r4f: the protruding pipe reads near black in "
                           "user_photo_5 of 3-A-209 and in the SEM photos)",
                      color=(0.075, 0.072, 0.068), metallic=0, rough=0.55,   # oxide/soot layer: a dielectric, not bare metal
                      ref="refs/user/user_photo_5.png", pt=dict(ior=1.6)),
    "se_soot": dict(desc="sooted turbine exhaust cone / duct depth", color=(0.060, 0.056, 0.052),
                    metallic=0, rough=0.75, pt=dict(ior=1.5)),
    # ---- bits --------------------------------------------------------------
    "se_steel": dict(desc="bare stainless pitot / probe tip (F0 0.58)",
                     color=lin2srgb((0.58, 0.58, 0.58)), metallic=1, rough=0.22, pt=dict()),
    "se_lens_red": dict(desc="red polycarbonate navigation-light lens", color=(0.55, 0.03, 0.03),
                        metallic=0, rough=0.08, pt=dict(ior=1.58, coat=0.6)),
    "se_lens_green": dict(desc="green polycarbonate navigation-light lens", color=(0.04, 0.45, 0.12),
                          metallic=0, rough=0.08, pt=dict(ior=1.58, coat=0.6)),
    "se_lens_clear": dict(desc="clear lens over a white lamp", color=(0.80, 0.80, 0.78),
                          metallic=0, rough=0.08, pt=dict(ior=1.58, coat=0.6)),
    # ---- set ---------------------------------------------------------------
    "se_floor": dict(desc="studio cyclorama, matt grey paint", color=(0.36, 0.37, 0.38),
                     metallic=0, rough=0.85, pt=dict(ior=1.5)),
}

# Jolteon-only extras that Jolteon accepts but `spec` does not list
# (from rendering-with-jolteon) plus what `spec` lists.
JOLT_KW = set("""from base metallic rough aniso ior trans dispersion bevel_mm finish bump_mm grain_mm
smudge edge_wear wear_mm wear_bias substrate cavity joint_grime joint_mm dust dust_color scratches
scratch_mm collimated eyebox_deg speckle speckle_mm normal_map disp_map disp_mm triplanar_mm shader
shader_file coat coat_rough fuzz irid emission trans_color wear_color wear_rough smudge_mm spec
diff_rough emission_color bevel grain_scale cavity_dirt joint""".split())


def check_lib():
    errs = []
    for n, m in LIB.items():
        if m["metallic"] not in (0, 1):
            errs.append(f"{n}: metallic must be 0 or 1")
        lin = srgb2lin(m["color"])
        if m["metallic"] == 1:
            if not all(0.45 <= v <= 0.95 for v in lin):
                errs.append(f"{n}: metal F0 {lin} outside measured range")
            if "ref" in m and not m["ref"]:
                print(f"WARN {n}: tinted metal without a reference photo")
        elif m.get("transmission", 0) == 0:
            if not all(0.03 <= v <= 0.9 for v in m["color"]):
                errs.append(f"{n}: dielectric sRGB albedo {m['color']} outside 0.03..0.9")
        for k in m.get("pt", {}):
            if k not in JOLT_KW:
                errs.append(f"{n}: unknown Jolteon kwarg {k}")
    if errs:
        raise SystemExit("material library errors:\n  " + "\n  ".join(errs))


def sculta(name):
    m = LIB[name]
    c = m["color"]
    s = (f'mat("{name}", color=({c[0]:.4f}, {c[1]:.4f}, {c[2]:.4f}), '
         f'metallic={m["metallic"]}, roughness={m["rough"]:.3f}')
    if m.get("transmission"):
        s += f', transmission={m["transmission"]}, ior={m["ior"]}'
    return s + ")"


def jolt_args(name, **ctx):
    """kwargs string for a Jolteon mat() derived from LIB[name] (+ shot context)."""
    m = LIB[name]
    kw = dict(base=srgb2lin(m["color"]), metallic=m["metallic"], rough=m["rough"])
    kw.update(m.get("pt", {}))
    kw.update(ctx)
    for k in kw:
        if k not in JOLT_KW:
            raise SystemExit(f"jolt(): unknown kwarg {k}")
    parts = []
    for k, v in kw.items():
        if isinstance(v, str):
            parts.append(f'{k}="{v}"')
        elif isinstance(v, tuple):
            parts.append(f"{k}=({', '.join(f'{x:.5f}' for x in v)})")
        else:
            parts.append(f"{k}={v}")
    return ", ".join(parts)


def jolt(target, name, look=None, **ctx):
    look = look or f"lk_{name}"
    return f'{target} | mat("{look}", from="{name}", {jolt_args(name, **ctx)})'


def part_materials(glb_path):
    """node name -> set of material names, read from the GLB. Raises on gaps."""
    import json
    import struct
    data = open(glb_path, "rb").read()
    jlen = struct.unpack_from("<I", data, 12)[0]
    g = json.loads(data[20:20 + jlen])
    mats = [m.get("name") for m in g.get("materials", [])]
    out = {}
    for node in g["nodes"]:
        if "mesh" not in node:
            continue
        ms = set()
        for p in g["meshes"][node["mesh"]]["primitives"]:
            if "material" not in p:
                raise SystemExit(f"{node.get('name')}: primitive without material")
            ms.add(mats[p["material"]])
        bad = ms - set(LIB)
        if bad:
            raise SystemExit(f"{node.get('name')}: materials not in LIB: {bad}")
        out[node["name"]] = ms
    for m in g.get("materials", []):
        pbr = m.get("pbrMetallicRoughness", {})
        if pbr.get("metallicFactor", 1.0) not in (0, 0.0, 1, 1.0):
            raise SystemExit(f"GLB material {m['name']} metallic={pbr.get('metallicFactor')}")
    return out


if __name__ == "__main__":
    check_lib()
    print("LIB ok:", len(LIB), "materials")
