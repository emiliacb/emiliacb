---
name: conditioning-with-hullyeah
description: Use when turning a Sculta or other multi-part GLB into a game/engine asset with Hullyeah (LODs, convex collision, mass, bakes), when decompose reports high concavity or hundreds of hulls, when computed mass or centre of mass is implausible, when assert grounded/stable fails, or when panels, small parts, anchors or materials disappear after conditioning.
---

# Conditioning with Hullyeah

## Overview
Field notes on top of the upstream docs. **Read upstream first:** `~/src/hullyeah/SKILL.md` and `hullyeah spec`. They are the tool's own documentation, not workspace: read them even when your writes are confined to one work folder. If the file is missing, `hullyeah spec` alone prints the language. Not installed? See below.

## Install and configure
Sculta's `agent-setup.md` does not cover Hullyeah. Ask before installing Rust or Node, touching an existing clone, or editing any config.
```bash
git clone https://github.com/wrong-nebula/hullyeah.git ~/src/hullyeah
(cd ~/src/hullyeah && cargo build --release)
```
- Check: `~/src/hullyeah/target/release/hullyeah --version` prints `hullyeah 0.4.x`.
- Binaries: `hullyeah` and `hullyeah-mcp`, called by absolute path.
- Without cargo: `npx -y hullyeah-3d`. The bin is named `hullyeah-3d`.
- MCP only if asked: `claude mcp add hullyeah -- ~/src/hullyeah/target/release/hullyeah-mcp`.
- Skip this tool entirely unless a game or engine asset is a deliverable.

Core rule: **condition a game variant, not the showpiece.** Hollow shells, internals and hundreds of screws give wrong mass and useless hulls.

## Input: build a game variant
- From the same generator: `gen_asset.py --game` → solid exterior, no interiors, no screws/sub-centimetre detail.
- Hullyeah can't delete parts by name — strip screws, internals and panels **in the generator**, not after.
- **No generator available?** Still build a solid: a Sculta proxy (revolve the outer profile measured from the mesh's radii along the axis, plus each wing/fin as its own part), or an older generator after checking its part bboxes against the kit. Stripping nodes from the GLB removes screws but leaves the skins hollow — that is not a game variant.
- Hollow input symptoms: concavity stuck ~0.6 whatever `concavity=` says, hulls ≈ parts, mass/CoM far off (skins weigh only the sheet; one solid internal casing drags the CoM).

## Pipeline that works
```
asset = load("asset_game_in.glb")       # variable name becomes hull names: UCX_asset_NN
  | weld(eps=1e-6, preserve_parts=true)   # Sculta GLBs are unwelded per part: weld first
  | lod(0.5, 0.2)
  | decompose(max_hulls=24, concavity=0.05, max_verts=128, per_part=true)   # per_part explicit! see table
  | physics(mass=15.0)                    # known mass from the spec sheet, not density
  | assert watertight
```
Run from the output directory (relative paths): `(cd out && hullyeah eval game.hull --glb ../asset_game.glb --png qc.png)`. View the QC PNG.

## Gotchas

| Symptom | Cause | Fix |
|---|---|---|
| Panels / internals deleted | `keep_largest`, `prune_small` without `preserve_parts=true` | Pass `preserve_parts=true` or skip them on clean CAD |
| Cavities filled | `voxel_remesh` on a hollow mesh | Never on the visual mesh |
| Thin walls fold through each other at LOD2 | Decimating hollow skins | LODs from the solid variant |
| `assert grounded` / `stable` fails | Asset authored in a store/transport pose (lying on its side, hanging, in a rack) | Drop those asserts for store pose; solve the resting pose separately from the mesh |
| Mass wrong with `density=` | Mixed materials, hollow parts | `physics(mass=<spec>)`; report CoM and check it's plausible |
| Sculta label anchors gone | Hullyeah doesn't carry them | Re-derive from part names/bboxes after |
| Output has one baked material | `bake_maps` merges materials | Bake only for the engine LODs; keep the library-material GLB for renders |
| Bake capped at 1024² | CPU build | GPU needs `--features gpu`; say so instead of shipping a low-res bake silently |
| Hundreds of hulls, `max_hulls` ignored | `per_part` defaults to **true when parts > 1** (docs say false); per-part gives ≥1 hull per part | Always pass `per_part` explicitly. `true` only on a game variant with fewer parts than the hull budget (body + each wing/fin) |
| `per_part=false` stalls (e.g. 15 hulls, concavity ~0.29) with wedges between wings | The splitter cuts only along X/Y/Z and PCA axes; it can't peel surfaces at 45° | Keep wings/fins as separate parts in the game variant and use `per_part=true` |
| `concavity` 0.000 but hulls look small | Vertex-capped hulls shrink **inside** the mesh; the metric rewards it | Measure fit yourself (mesh-outside-hull distance); raise `max_verts` (128) |
| Hulls miss the mesh by cm | `max_verts=32` too few on long bodies | 64–128 (PhysX limit 255); measure fit |
| Raw load says `WT=open`, thousands of boundary edges | Vertices split at UV/normal seams | `weld` first |
| `assert self_intersections == 0` fails | Fasteners seated in skins (by design) | `assert within_intersections == 0` |
| `density=` per material gives 1000 kg/m³ for aluminium | Keyword match is `alum`, not `alu` | Use `mass=` |
| Engine imports 4 overlapping copies | LODs export as root nodes `*_LODn`, not LOD groups; hierarchy and instancing lost | Split LODs per file or regroup on import; strip instanced screws before |
| URDF/MJCF inertia not positive-definite | Per-part inertia on thin/voxel parts | Export whole-body physics, check the tensor |
| `.usda` makes every part its own rigid body (no joints) | Per-part `PhysicsRigidBodyAPI` | Use `.urdf`/MJCF `.xml` (one free body, fixed children) or one body with the summed mass/CoM/inertia from `--json` |
| Glass/transparent parts opaque after Hullyeah | GLB round-trip drops `KHR_materials_transmission` | Restore transmission from the material library in a post-step |
| `.tscn` has no mass/CoM; GLB has no physics | Mass/inertia go only to `.usda`, MJCF `.xml`, `.urdf` | Export one of those, or a JSON sidecar |
| Godot shows hulls as visible meshes | Godot ignores `UCX_`; it wants a `-convcolonly` suffix | Rename on export or use an import script |
| `voxel_remesh(res=…)` coarser than asked | `res` silently capped at 160 | Don't rely on it for envelopes; build the solid in the generator |
| Self-intersections at LOD2+ | Decimation | Render-only issue; note it |

## Report in the README
LOD tri counts, hull count, final concavity, mass, CoM, and which asserts were dropped and why.

## Common Mistakes
- Feeding the detailed/hollow showpiece or an exploded variant to `decompose`.
- Treating `assert watertight` as proof of a good asset: also check hull count, concavity and CoM.
