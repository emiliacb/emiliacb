---
name: building-pbr-material-libraries
description: Use when assigning materials to a 3D asset that is modelled in one tool and rendered in another (Sculta GLB to Jolteon, or any glTF to a path tracer), when asked that every part have its own PBR material, when parts render grey, black, chrome-like or plastic-like, when copying metallic/roughness values from examples, when the same colour looks different between the GLB and the render, or when a part needs texture maps (UV atlas, painted markings, panel lines, grime, normal map).
---

# Building PBR Material Libraries

## Overview
One library file is the **only** place a material is defined. Every output (Sculta `mat()`, Jolteon `mat()`, shader colour literals) is generated from it, and a gate fails the build if any part's material isn't in it.

Core rule: **values come from physics, not from examples.** Upstream doc examples use `metallic=0.9`, `0.7`, `0.35` — don't copy them.

## Physics checks (apply to every entry)

| Property | Rule |
|---|---|
| `metallic` | Exactly **0** (paint, primer, plastic, composite, rubber, anodise-dyed or painted metal) or **1** (bare/plated metal). Partial = mixed pixel, never a material |
| Metal base colour | Measured F0, **linear**: steel 0.56–0.58 · stainless 0.58 · aluminium 0.91–0.92 · gold (1.00, 0.77, 0.34) · copper (0.95, 0.64, 0.54) · brass (0.91, 0.78, 0.42) · nickel (0.66, 0.61, 0.53) · cadmium ~0.75 · zinc ~0.66 · chromium 0.55 · titanium 0.54 |
| Dielectric | IOR ~1.5 (1.45–1.55); albedo sRGB ≥ ~0.03 (coal) and ≤ ~0.9 (fresh snow). Black paint/rubber ≈ 0.04–0.05 sRGB, not 0 |
| Colour space | Write **sRGB** in the library; convert to **linear** for Jolteon `base=` and shader `rgb()`. For metals, define in linear F0 and convert to sRGB for glTF |
| Roughness | Name the finish: polished metal 0.08–0.15, gloss paint 0.2–0.3, machined 0.25–0.35, satin paint 0.4–0.5, cast 0.5–0.6. One entry per finish, not per part. At 0.3, polished aluminium reads as grey paint |
| Transmissive (glass, liquids) | Albedo rule doesn't apply. Glass: near-white base, `trans=1`, IOR 1.5–1.52. Water and coffee: IOR 1.33, colour from **absorption** (`KHR_materials_volume` in the GLB), not from `base` |
| Wear on bare metal | Jolteon's `edge_wear`/`scratches` chips and `smudge` change metalness and base colour (see rendering-with-jolteon). Set `wear_color` to the metal's F0 or skip them |
| Tinted metal (heat tint) / conversion film (olive or yellow chromate, dyed anodise) | Either a metal with tinted F0, or a dielectric film colour over metal (`substrate="metal"`). Choose one, say why in `desc`, add a `ref` photo. These are the only reasons to leave the F0 table |
| Thin-film `irid` | Only for finishes that really are iridescent (yellow-zinc passivation). Not on heat-tinted steel — it renders violet |

## Library shape
```python
LIB = {
  "paint_white": dict(desc="satin PU topcoat over primer", color=(0.81,0.81,0.78),
                      metallic=0, rough=0.44, pt=dict(ior=1.5, coat=0.15, edge_wear=0.3, substrate="metal")),
  "case_steel":  dict(desc="turned steel", color=lin2srgb((0.56,0.57,0.58)),
                      metallic=1, rough=0.38, pt=dict(aniso=0.3, scratches=0.25)),
}
def sculta(name): ...          # -> mat("name", color=sRGB, metallic=0|1, roughness=)  full args, always
def jolt(part, name, **ctx):   # -> part | mat("lk_part", from="name", base=LINEAR, ..., **LIB[name]["pt"], **ctx)
def part_materials(glb):       # node -> material; raise if a material isn't in LIB or a part has none
```
- `desc` states the real-world material — it's how you check the numbers.
- `pt` holds what glTF can't carry: coat, aniso, fuzz, finish, wear (`edge_wear`, `substrate`, `cavity`, `dust`...).
- **Shot context layers on top** (`jolt(part, name, dust=0.4)` for a field shot), never by editing the library entry.

## Gate (run in the build, not by hand)
1. Parse the GLB: every primitive has a material; every material name ∈ LIB; count parts per material. Allow a per-part material set (hollow parts carry paint + primer) instead of "one material per part".
2. Assert each LIB entry: `metallic in (0,1)`; metals' linear base within the F0 table; dielectric albedo in range.
3. The render script reads materials only through `part_materials` → `jolt`. No literal `base=` in `.jolt` files.
4. `jolt()` rejects any kwarg that is in neither `jolteon spec` nor the extra list in rendering-with-jolteon (`spec` is incomplete). Jolteon silently ignores misspellings.
5. Tinted metals carry a `ref` (photo) field; warn until it's filled.
6. For a part with two materials, either emit each material region from the generator as its own Sculta part named `<part>__<material>` (simplest; no GLB post-processing), or keep the GLB materials and don't override them in Jolteon. A paint scheme that varies over one surface (two-tone, belly colour) is a shader mask, not a split — see rendering-with-jolteon.

## Texture atlases (paint that varies over a surface)
For panel lines, stencils, grime and wear that a `shader=` can't hold. Jolteon map kwargs and UV rules: rendering-with-jolteon (Texture maps).
1. **UVs.** A Sculta GLB has no UV atlas unless the part uses `| unwrap()` (LSCM, writes `TANGENT` too). `scripts/glb_uv.py` instead adds box-projected UVs and tangents to named nodes, one atlas per group at a fixed px/m, so paint can be laid out in metres. Geometry is unchanged: a box and a cylinder rendered byte-identical before and after, `edge_wear` included. Parts that overlap in one projection share texels; the bake prints the hidden % per region; split such parts into separate groups.
2. **Bake.** `scripts/bake_textures.py` gives each texel its world position and normal and calls your `paint(group, P, N, mask, info)`. It writes `<group>_base.png` (sRGB), `<group>_mr.png` (G = roughness, B = metallic) and `<group>_nrm.png` from a height in metres. Checked in Jolteon: a +1 mm band lit from above reads bright on top and dark below, a −1 mm band the reverse. `--help` for the paint contract; run `--self-test` on both scripts after editing them.
3. **Values still come from LIB.** `paint()` reads LIB colours (sRGB → linear); the `.jolt` gets `jolt(part, name, base=(1,1,1), rough=1.0, base_map=, rough_map=, normal_map=)`, since Jolteon multiplies the factors into the maps.
4. **Markings go into the atlas, before the grime**, when the paint is weathered. A decal is composited over `base_map` (an opaque decal hides the map), so baked grime never reaches it, and decals don't render behind glass.

## Common Mistakes
- Instanced fasteners exporting material-less (material lives on the `inst()` prototype — see modeling-with-sculta).
- Reusing `mat("name")` bare in Sculta → default grey.
- Naming a Jolteon override the same as the GLB material, or two GLBs sharing a material name, makes `from=` ambiguous. Prefix materials per asset.
- Darkening a metal's F0 to make it look "aged" or "dirty": age with roughness, cavity, dust and wear instead.
- Hand-editing the generated lookdev; regenerate instead.
