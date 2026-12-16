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
- matching-reference-photos — whenever the asset is a specific real object
- fitting-light-to-photos — when a render is compared with a photo or must match its light
- running-adversarial-review-rounds — fresh reviewers against the references, before calling the model matching
- conditioning-with-hullyeah — only if a game/engine asset is a deliverable
- rendering-with-jolteon — lookdev and final renders
- verifying-renders-before-delivery — before any image is sent or committed
- directing-videos + rendering-animations-with-jolteon — only if a video or animation is a deliverable
- rigging-mechanisms-with-bonedry — only if parts must move (lids, canopies, levers, control surfaces, rotors, gear, linkages)

## Setup (before anything else)
1. Check all three tools: `for t in sculta hullyeah jolteon; do ls ~/src/$t/target/release/$t; done`.
2. For any missing tool, follow the **Install and configure** section of that tool's skill.
   Before writing a tool's files, read its own documentation, `~/src/<tool>/SKILL.md` and `<tool> spec`, as that tool's skill says: they are documentation, not workspace, so read them even when your writes are confined to one work folder.
3. Scripts call the binaries by absolute path:
   ```bash
   BIN=${STACK_BIN:-$HOME/src}
   SCULTA=$BIN/sculta/target/release/sculta
   HULL=$BIN/hullyeah/target/release/hullyeah
   JOLT=$BIN/jolteon/target/release/jolteon
   ```
4. A cloud or ephemeral container loses `~/src`. Rebuild there; a clean clone and build of all three takes about 2.5 min.
5. Budget CPU time before planning iterations. With `pt` on about 4 cores:
   - lookdev at 720×480 and 32 spp takes about 25 s;
   - a final at 1600×1067 and 192 spp takes 10–12 min; polished metal plus glass often needs 512–960 spp (30–40 min).
   Predict the spp before the final: render at ~480 px wide with the final spp, strict on, and read `noise_p95` (it predicts the full-size value closely).
   These times assume the CPU is yours. Another render on the machine (`pgrep -a jolteon`) can double them: run finals one at a time.
   Do lookdev at low resolution and render finals once.

## Deliverables decide the variants
Build only the variants the brief needs — all from one generator, with stable part names:

| Brief asks for | Variant (generator flag) | Then |
|---|---|---|
| Any render / model | assembled (default) | always |
| Exploded view, teardown, "por cada pieza", cutaway | `--exploded`, `--part NAME`, `--cutaway` | modeling-realistic-construction |
| Game / engine / physics | `--game` (solid exterior, no sub-cm detail) | conditioning-with-hullyeah |
| 3D print | assembled, single watertight shell or print-split parts | `sculta eval --strict`, export `.3mf`/`.stl` |
| Scene ("sobre una mesa", "en el pasto") | separate set generator, same material library | rest pose from the mesh |
| A pose or contents for one shot (lid open, liquid inside, drawer out) | generator flags (`--open`, `--filled`), same part names | one GLB per pose |
| Video, animation, turntable, "desarmándose" | posed per frame from the assembled GLB; `--explode T` in the generator for lint | directing-videos, rendering-animations-with-jolteon |
| Moving parts, mechanisms ("opens", "retracts", "spins") | one part per moving body, rigged in BoneDry on the assembled GLB | rigging-mechanisms-with-bonedry |
| Checking the inside (no exploded view asked) | `--open` pose or `--cut` half-section | verification renders; deliver them only if useful |

## Pipeline shape

| Concern | Single source | Generated outputs |
|---|---|---|
| Geometry | `gen_<asset>.py` + `params.py` (all dimensions) | `.sculta` → `.glb` per variant |
| Materials | `materials.py` (LIB + `sculta()` / `jolt()` / gate) | every `mat()` in `.sculta` and `.jolt` |
| Game asset | `game.hull.in` | `<asset>_game.glb` |
| Renders | `render/make_<shot>.py` (reads GLB node→material) | `<shot>.jolt` → PNG |
| Build | `build.sh` (`--renders` for slow finals) | everything above |

## Order of work
1. **References**: photos, drawings, data sheets. Build a dimension table, and give each row a source or the word "assumed". Ask one line if the object is ambiguous (model, size, variant). If the asset is a specific real object (a named aircraft, car, product model), photos are mandatory and the model is checked against them: **REQUIRED SUB-SKILL** matching-reference-photos. Numbers alone (length, span, angles) catch size errors, not shape errors.
2. **Materials library** first; **generator** at assembled pose, every part named, built as manufactured.
3. **Previews**: Sculta preview + a Jolteon look; low-res sweep and photo matches (matching-reference-photos) until the silhouette matches.
4. Variants the brief needs (table above).
5. **Lookdev** on the shot's set. The rest pose comes from the mesh, not from a guessed z:
   - put the **hero's** lowest points on the set's **top surface**, not on the set's own base;
   - assert it numerically from the GLBs, with the hero's minimum z within 0.5 mm of the top's z.
   - An object that rests at an attitude (an aircraft sitting nose-up on its gear, a tilted tool) is posed as one global rotation about its contact points. Decals and shader masks are then placed in the **body frame** and transformed with it. Keep a level variant for photo matches and skip the contact check for it. GLBs are Y-up: "z" here is the GLB's Y, with each node's full transform applied. A built-in Jolteon set has no GLB: `studio_cyclorama`'s floor is z=0.

   For lighting metal and glass, see rendering-with-jolteon.
6. **Finals** with strict on. First render each final shot once at lookdev resolution with the **final spp** and strict on (the 480 px probe above; low spp always fails NOISE_OK): a strict FAIL at full size costs the whole render and writes no PNG. Then view each final in full and in crops against the brief.
7. **README**, then commit the sources, generators, small GLBs and final PNGs, unless the user said not to commit. Gitignore heavy intermediates.

## Definition of done
- Sculta strict: all parts `WT=ok`; lint fixed or justified.
- GLB audit: every primitive has a library material; `metallic` ∈ {0,1}.
- If a game asset: LOD tris, hull count, fit, mass/CoM in the README.
- Every delivered render viewed in full and in crops.
- Replica of a real object: photo matches (photo | render | overlay) in the README.
- README: parts, assumed dimensions, how to rebuild, limitations.

## Common Mistakes
- Building an exploded/kit variant nobody asked for — or skipping construction realism because no exploded view was asked.
- Materials typed inline per part, then patched in the render script.
- Feeding the detailed showpiece to Hullyeah.
- Skipping the image-view step because the oracle passed.
- A replica checked against data-sheet numbers only: right size, generic shape.
