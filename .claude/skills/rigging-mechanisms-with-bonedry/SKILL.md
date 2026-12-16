---
name: rigging-mechanisms-with-bonedry
description: Use when the moving parts of a modelled object (lid, canopy, door, hatch, lever, button, switch, control surface, rotor, fan, turbine, wheel, landing gear, folding leg, linkage, ram, slider) must really move, be rigged in BoneDry, or be shown moving in a Jolteon render or video; when a BoneDry joint, loop_connect, piston or gear_couple misbehaves, a part stays behind or drifts off its hinge, the swept-collision lint floods, or a Jolteon frame does not match BoneDry's pose.
---

# Rigging Mechanisms with BoneDry

## Overview
BoneDry solves the motion on the as-modelled GLB; Jolteon renders that same GLB, posed per frame from BoneDry's clip by `scripts/glb_poses.py`. Numbers here were measured with BoneDry 0.2.0.

**REQUIRED:** modeling-with-sculta; directing-videos and rendering-animations-with-jolteon (animatic and user feedback first, frame loop, encode).

## 1. Motion inventory
The `.bd` file starts with this comment block, one line per GLB part, static parts too:
```
# part | moves with | joint | pivot, axis (Z-up) | range, stops | driven by | phase | source
# door | body | hinge | (x,y,z), (0,0,1) | 0..95, stop | door hinge | 2 | manual p.4
# door_handle | door | fixed | (x,y,z) | - | - | 2 | geometry
```
Source is the reference line, "geometry" or "assumed". Riders (glass, handles, caps) move with the part they sit on. Every "assumed" line becomes a question in the animatic report to the user.

## 2. Model
- One named part per rigid body. Pivots need not be at the origin: `.bd` anchors are world coords, the same Z-up coords as the `.sculta`.
- BoneDry's `.glb` keeps one material per part: render the model GLB, never BoneDry's.
- Same-shape parts share one scaled mesh in Sculta's GLB. BoneDry bakes the scale (world bounds identical) and their pose lines render exact (0 px): no de-instanced copy needed.
- A real overlap between parts is a model fix, not a `contact_exclude`.
- A brace that locks dead straight is singular (0.74 mm residual, fold side picked by the solver). Pre-bent 2°, it folds toward the bend (0.1–0.16 mm).

## 3. Rig rules

| Situation | Do (measured) |
|---|---|
| Part with no joint | Stays where modelled (a rider is left behind); touching static parts fail the lint every frame. Joint every part, static ones `type="fixed"` to the root. Joint pairs are not linted against each other. |
| Joint without `anchor=` | Anchors at the node origin, the world origin for Sculta parts: a fixed rider drifted 44 mm, 0.7 mm with its anchor. |
| Chained or fixed links | Lag shrinks with the step: 0.87 mm at 8 fps, 0.03 mm at 240 (0.4 m model); 8.3 vs 0.7 mm at 24 vs 240 fps (10 m model). `animate(fps=)` = a multiple of the video fps, e.g. 240. |
| Closed loop | Tree of hinges + `loop_connect("pin", a=, b=, at=(world point))`. Drive the output hinge: driving a ram's slider left 5–10 mm residual, the hinge 1e-7 m. |
| Hydraulic ram | Barrel hinge + rod `slider` along the ram + `loop_connect` at the rod eye. `piston()` adds its own `<name>_cyl`/`_rod` links and threw the driven bed off its hinge. |
| Mirrored or coupled hinges | `gear_couple(master=, slave=, ratio=)` on any two hinges: −1 mirrors, 1 syncs, exactly. |
| `range=` | Clamps silently; strict still passes. |
| Hinge with no `actuate` | Passive: it swings with its parent. Hold it with `actuate(from=v, to=v)`. |
| `animate()`, `actuate()` | `loop` defaults to true: from→to→from. An actuate spans the whole clip. `continuous=true` ignores `ease`. |
| Timing, holds, order | Phase clips joined by `transition("p1", "p2", duration=0)`; each starts from the rest pose, so actuate every joint that is off rest or it snaps back. One phase per video frame gives any profile: exact on a ram loop (192 phases), but a folding brace flipped branch (11 mm pin drift). For such a loop, sweep the driver once and re-time with `--map` or `--times`. |

## 4. Run and lint
```bash
bonedry eval --strict --json --in model.glb rig.bd --out sheet.png --out anim.glb
```
- `--strict`: a lint error exits 2 and writes no file; without it, errors are only in the JSON.
- Read the JSON: the 8-frame sheet missed a frame inside a collision interval. `LOOP_CLOSURE_RESIDUAL` fails above 0.5 mm. A `transition()` clip always reports `max_loop_residual_m: 0.0`: measure pins with `--pin`.
- Look at the sheet for a wrong-branch fold or a detached part.

## 5. Into Jolteon
```bash
S=<this skill>/scripts
python3 $S/glb_poses.py anim.glb --fps 24 --model model.glb --out poses.json \
    --jolt-template shot.jolt --jolt-dir frames/     # --map / --times re-time; --help
python3 $S/glb_poses.py anim.glb --pin rider:parent:x,y,z   # drift of a shared point
```
- Lines are `part | rot() | move()` from the as-modelled pose, bare node names. Against BoneDry's poses baked into the GLB: 0 px different over 7 frames, vertex error 8e-8 m.
- Frames between clip keys are interpolated (up to 1.1 mm at 12→24 fps); the script warns.
- Whole-object motion: append `| rot(..) | move(..)` to every part line, static parts too.
- Rotor: the pose is exact, but 1200 rpm at 24 fps is 300°/frame and reads as −60°. Check the step modulo 360°/blades; blur sub-frames need `animate(fps=)` = fps × sub-frames.

## Common Mistakes
- `contact_exclude` on a real overlap, then reporting "lint clean".
- Computing motion outside BoneDry, so the lint never sees the parts moving together.
- Writing a new GLB-to-Jolteon bridge instead of `glb_poses.py`.
