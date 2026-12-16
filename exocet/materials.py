"""Material library for the Exocet AM39 -- the single source of truth for every material.

Each entry is one physical material and drives both outputs:

* the glTF/GLB PBR factors written by Sculta (`sculta(name)`): display-sRGB base colour,
  metallic strictly 0 (dielectric) or 1 (conductor), roughness;
* the OpenPBR definition used by every Jolteon render (`jolt(part, name, ...)`): linear base
  colour (for metals: the F0 reflectance), roughness, plus the lobes glTF cannot carry --
  specular anisotropy, clear coat, thin-film iridescence, micro-finish -- and the wear model
  (what shows through when the coating chips: `substrate`).

Metal reflectances are the usual measured F0 values (linear): steel 0.56-0.58, aluminium
0.91-0.92, gold (1.00, 0.77, 0.34), cadmium ~0.75, zinc ~0.66.  Dielectrics use IOR 1.5.
"""


def srgb2lin(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def lin2srgb(c):
    return tuple(12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055 for x in c)


def _metal(lin):
    return tuple(round(v, 3) for v in lin2srgb(lin))


LIB = {
    # ---------------------------------------------------------------- exterior coatings
    "paint_white": dict(
        desc="satin polyurethane topcoat over epoxy primer on the aluminium skin",
        color=(0.81, 0.81, 0.78), metallic=0, rough=0.44,
        pt=dict(ior=1.5, coat=0.15, coat_rough=0.3, substrate="metal", edge_wear=0.3,
                wear_mm=0.9, scratches=0.2, scratch_mm=0.06, cavity=0.5, joint_grime=0.4,
                joint_mm=4)),
    "paint_white_surface": dict(
        desc="same topcoat on the wings, fins and raceway (more leading-edge wear)",
        color=(0.82, 0.82, 0.79), metallic=0, rough=0.42,
        pt=dict(ior=1.5, coat=0.15, coat_rough=0.3, substrate="metal", edge_wear=0.6,
                wear_mm=1.4, scratches=0.3, scratch_mm=0.07, cavity=0.5)),
    "band_navy": dict(
        desc="navy-blue gloss polyurethane band behind the radome",
        color=(0.09, 0.12, 0.22), metallic=0, rough=0.32,
        pt=dict(ior=1.5, coat=0.4, coat_rough=0.12, substrate="metal", edge_wear=0.4,
                wear_mm=0.9, scratches=0.3, scratch_mm=0.05)),
    "radome_grey": dict(
        desc="rain-erosion polyurethane coating on the glass-fibre radome",
        color=(0.62, 0.64, 0.65), metallic=0, rough=0.3,
        pt=dict(ior=1.5, coat=0.3, coat_rough=0.15, substrate="polymer", scratches=0.2,
                scratch_mm=0.05, smudge=0.3)),
    # ---------------------------------------------------------------- composites / primers
    "radome_tan": dict(
        desc="bare E-glass/epoxy laminate (radome inside, altimeter antenna windows)",
        color=(0.70, 0.62, 0.45), metallic=0, rough=0.5,
        pt=dict(ior=1.55, spec=0.8, finish="cast_stipple", grain_mm=0.6, substrate="polymer",
                cavity=0.4)),
    "primer_green": dict(
        desc="zinc-chromate primer on the inner faces of skins, frames and stringers",
        color=(0.60, 0.66, 0.45), metallic=0, rough=0.65,
        pt=dict(ior=1.5, substrate="metal", edge_wear=0.2, cavity=0.6)),
    # ---------------------------------------------------------------- equipment
    "avionics_grey": dict(
        desc="LRU housings: cast aluminium, semi-gloss grey epoxy wrinkle paint",
        color=(0.30, 0.31, 0.32), metallic=0, rough=0.45,
        pt=dict(ior=1.5, finish="cast_stipple", grain_mm=0.5, substrate="metal",
                edge_wear=0.35, wear_mm=0.6, cavity=0.6)),
    "bare_alu": dict(
        desc="machined 7075 aluminium (equipment tray, seeker gimbal)",
        color=_metal((0.91, 0.92, 0.92)), metallic=1, rough=0.28,
        pt=dict(aniso=0.5, scratches=0.2, scratch_mm=0.03, cavity=0.4)),
    "case_steel": dict(
        desc="turned high-strength steel (sealed motor case, blast tube, manifold)",
        color=_metal((0.56, 0.57, 0.58)), metallic=1, rough=0.38,
        pt=dict(aniso=0.3, scratches=0.25, scratch_mm=0.04, cavity=0.6, edge_wear=0.2)),
    "case_olive": dict(
        desc="olive-drab enamel over steel (sealed payload casing)",
        color=(0.27, 0.29, 0.17), metallic=0, rough=0.55,
        pt=dict(ior=1.5, substrate="metal", edge_wear=0.35, wear_mm=1.0, cavity=0.6,
                scratches=0.2, scratch_mm=0.05)),
    "loom_black": dict(
        desc="fluoropolymer-jacketed cable with braided over-sleeve",
        color=(0.05, 0.05, 0.055), metallic=0, rough=0.55,
        pt=dict(ior=1.45, fuzz=0.25, substrate="polymer")),
    "antenna_gold": dict(
        desc="gold-plated slotted-array antenna face",
        color=_metal((1.0, 0.77, 0.34)), metallic=1, rough=0.22,
        pt=dict(scratches=0.15, scratch_mm=0.02)),
    "connector_olive": dict(
        desc="olive-drab cadmium-plated connector shell (umbilical)",
        color=_metal((0.30, 0.29, 0.17)), metallic=1, rough=0.4,
        pt=dict(cavity=0.6, edge_wear=0.3)),
    # ---------------------------------------------------------------- hardware
    "zinc_steel": dict(
        desc="steel with yellow (iridescent) zinc-chromate plating -- suspension lugs",
        color=_metal((0.66, 0.58, 0.32)), metallic=1, rough=0.32,
        pt=dict(irid=0.35, substrate="metal", edge_wear=0.5, scratches=0.4, scratch_mm=0.05)),
    "doubler_grey": dict(
        desc="cadmium-plated steel (sway pads, raceway straps)",
        color=_metal((0.75, 0.76, 0.77)), metallic=1, rough=0.42,
        pt=dict(cavity=0.5, scratches=0.3, scratch_mm=0.04)),
    "fastener_steel": dict(
        desc="passivated stainless screws",
        color=_metal((0.58, 0.58, 0.57)), metallic=1, rough=0.35,
        pt=dict(cavity=0.6)),
    "burnt_steel": dict(
        desc="heat-tinted refractory steel nozzles (oxidised, straw-brown tint)",
        color=_metal((0.42, 0.38, 0.35)), metallic=1, rough=0.55,
        pt=dict(cavity=0.9)),
}


def f(v):
    return f"{v:.4g}"


def t3(c):
    return "(" + ", ".join(f"{v:.4g}" for v in c) + ")"


def sculta(name):
    m = LIB[name]
    return (f'mat("{name}", color={t3(m["color"])}, metallic={float(m["metallic"]):.1f}, '
            f'roughness={f(m["rough"])})')


def jolt_kwargs(name, **extra):
    """OpenPBR kwargs for Jolteon (linear base colour), merged with per-shot extras."""
    m = LIB[name]
    kw = dict(base=t3(srgb2lin(m["color"])), metallic=f(m["metallic"]), rough=f(m["rough"]))
    for k, v in {**m["pt"], **extra}.items():
        if isinstance(v, str) and k not in ("shader",):
            kw[k] = f'"{v}"'
        elif k == "shader":
            kw[k] = f'"{v}"'
        elif isinstance(v, tuple):
            kw[k] = t3(v)
        else:
            kw[k] = f(v)
    return ", ".join(f"{k}={v}" for k, v in kw.items())


def jolt(part, name, new=None, **extra):
    return f'{part} | mat("{new or "pbr_" + part}", from="{name}", {jolt_kwargs(name, **extra)})'


def lin(name):
    """Linear base colour as a Jolteon shader rgb() literal."""
    return "rgb(" + ", ".join(f"{v:.3f}" for v in srgb2lin(LIB[name]["color"])) + ")"


def part_materials(glb_path):
    """{part/node name: material name} read from a Sculta GLB (one material per part)."""
    import json
    import struct
    data = open(glb_path, "rb").read()
    n = struct.unpack_from("<I", data, 12)[0]
    js = json.loads(data[20:20 + n])
    names = [m.get("name") for m in js.get("materials", [])]
    out = {}
    for node in js["nodes"]:
        if "mesh" not in node:
            continue
        mats = {names[p["material"]] for p in js["meshes"][node["mesh"]]["primitives"] if "material" in p}
        if len(mats) != 1:
            raise SystemExit(f"{node.get('name')}: expected exactly one material, got {mats}")
        mname = mats.pop()
        if mname not in LIB:
            raise SystemExit(f"{node.get('name')}: material '{mname}' is not in the library")
        out[node["name"]] = mname
    return out
