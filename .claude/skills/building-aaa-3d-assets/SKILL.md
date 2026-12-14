---
name: building-aaa-3d-assets
description: Use when asked for an "AAA", production-quality or hero 3D asset of a real object (vehicle, device, weapon, machine) with the Sculta, Hullyeah and Jolteon toolchain, when planning model + exploded/kit + game asset + renders together, or when a multi-part model is being built as one file per piece.
---

# Building AAA 3D Assets

## Overview
AAA = **one source of truth per concern**, every output generated from it, every output verified by looking. The tools are each covered by their own skill — this one is the pipeline that ties them together.

**REQUIRED SUB-SKILLS** (load each when you reach its stage):
- modeling-with-sculta — geometry, GLB export
- modeling-hollow-cutaway-kits — exploded / kit / cutaway variants
- building-pbr-material-libraries — every material, both tools
- conditioning-with-hullyeah — LODs, collision, mass for engines
- rendering-with-jolteon — lookdev and final renders
- verifying-renders-before-delivery — before any image is sent or committed

Install the toolchain: `curl -fsSL https://raw.githubusercontent.com/wrong-nebula/sculta/main/docs/agent-setup.md`.

## Pipeline shape

| Concern | Single source | Generated outputs |
|---|---|---|
| Geometry | `gen_<asset>.py` with flags `--exploded`, `--game` | `asset.sculta` → `asset.glb`, `asset_exploded.glb`, `asset_game_in.glb` |
| Materials | `materials.py` (LIB + `sculta()` / `jolt()` / gate) | `mat()` in every `.sculta` and `.jolt` |
| Game asset | `game.hull.in` | `asset_game.glb` (LODs, hulls, mass) |
| Renders | `render/make_<shot>.py` (reads GLB node→material) | `<shot>.jolt` → PNG |
| Build | `build.sh` (`--renders` for slow finals) | everything above |

Not one hand-written file per part: dimensions, names and variants drift apart.

## Order of work
1. **References**: photos/drawings of the real object; list key dimensions and which are assumed. Write it in the README.
2. **Generator** at assembled pose, all parts named, materials from the library from the start.
3. **Kit/exploded variant** from the same generator.
4. **Game variant** (solid exterior, explicit mass) → Hullyeah.
5. **Lookdev**: preview renders, view, iterate. Rest pose on a surface comes from the actual mesh (lowest points / physics), not a guessed z.
6. **Finals** with strict on; view each final image; compare to the brief.
7. **Commit** sources, generators, small GLBs and the final PNGs; gitignore heavy intermediates (grass, multi-million-tri scenes, logs). Push.

## Definition of done
- Sculta strict: all parts `WT=ok`; lint findings fixed or justified.
- GLB audit: every primitive has a library material; `metallic` ∈ {0,1}.
- Game GLB: watertight, LOD tri counts and hull count in the README, mass/CoM stated.
- Every delivered render viewed in full and in crops, against the brief and the previous version.
- README: parts table, assumed dimensions, how to rebuild, known limitations.

## Common Mistakes
- Treating the assembled model as done before the exploded view is checked: a kit exposes every shortcut (solid sections, sunk fittings).
- Materials typed inline per part, then patched in the render script.
- Running the hollow kit through Hullyeah for collision/mass.
- Skipping the image-view step because the oracle passed.
