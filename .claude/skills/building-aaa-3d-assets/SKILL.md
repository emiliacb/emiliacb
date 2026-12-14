---
name: building-aaa-3d-assets
description: Use when asked for an "AAA", "triple A", production-quality, hero or game-ready 3D asset of any real object (product, appliance, furniture, tool, vehicle, machine, prop) with the Sculta, Hullyeah and Jolteon toolchain; when one model must feed several outputs (product renders, game asset, exploded view, 3D print); or when a multi-part model is being built as one file per piece.
---

# Building AAA 3D Assets

## Overview
AAA = **one source of truth per concern**, every output generated from it, every output verified by looking. Each tool has its own skill; this one ties them into a pipeline.

**REQUIRED SUB-SKILLS** (load each when you reach its stage):
- modeling-with-sculta — geometry, GLB export
- modeling-realistic-construction — walls, seams, gaps, fasteners; exploded/cutaway variants
- building-pbr-material-libraries — every material, both tools
- conditioning-with-hullyeah — only if a game/engine asset is a deliverable
- rendering-with-jolteon — lookdev and final renders
- verifying-renders-before-delivery — before any image is sent or committed

Install the toolchain: `curl -fsSL https://raw.githubusercontent.com/wrong-nebula/sculta/main/docs/agent-setup.md`.

## Deliverables decide the variants
Build only the variants the brief needs — all from one generator, with stable part names:

| Brief asks for | Variant (generator flag) | Then |
|---|---|---|
| Any render / model | assembled (default) | always |
| Exploded view, teardown, "por cada pieza", cutaway | `--exploded`, `--part NAME`, `--cutaway` | modeling-realistic-construction |
| Game / engine / physics | `--game` (solid exterior, no sub-cm detail) | conditioning-with-hullyeah |
| 3D print | assembled, single watertight shell or print-split parts | `sculta --strict`, export `.3mf`/`.stl` |
| Scene ("sobre una mesa", "en el pasto") | separate set generator, same material library | rest pose from the mesh |

## Pipeline shape

| Concern | Single source | Generated outputs |
|---|---|---|
| Geometry | `gen_<asset>.py` + `params.py` (all dimensions) | `.sculta` → `.glb` per variant |
| Materials | `materials.py` (LIB + `sculta()` / `jolt()` / gate) | every `mat()` in `.sculta` and `.jolt` |
| Game asset | `game.hull.in` | `<asset>_game.glb` |
| Renders | `render/make_<shot>.py` (reads GLB node→material) | `<shot>.jolt` → PNG |
| Build | `build.sh` (`--renders` for slow finals) | everything above |

## Order of work
1. **References**: photos/drawings/data sheets; dimension table with source or "assumed". Ask one line if the object is ambiguous (model, size, variant).
2. **Materials library** first; **generator** at assembled pose, every part named, built as manufactured.
3. **Previews**: Sculta preview + a Jolteon look; silhouette against the references.
4. Variants the brief needs (table above).
5. **Lookdev** on the shot's set; rest pose from the mesh (lowest points), not a guessed z.
6. **Finals** with strict on; view each image in full and in crops against the brief.
7. **README** + commit sources, generators, small GLBs, final PNGs; gitignore heavy intermediates.

## Definition of done
- Sculta strict: all parts `WT=ok`; lint fixed or justified.
- GLB audit: every primitive has a library material; `metallic` ∈ {0,1}.
- If a game asset: LOD tris, hull count, fit, mass/CoM in the README.
- Every delivered render viewed in full and in crops.
- README: parts, assumed dimensions, how to rebuild, limitations.

## Common Mistakes
- Building an exploded/kit variant nobody asked for — or skipping construction realism because no exploded view was asked.
- Materials typed inline per part, then patched in the render script.
- Feeding the detailed showpiece to Hullyeah.
- Skipping the image-view step because the oracle passed.
