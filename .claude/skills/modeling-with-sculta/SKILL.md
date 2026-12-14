---
name: modeling-with-sculta
description: Use when writing or debugging Sculta-Pipe (.sculta) models, when sculta eval/lint reports a confusing error line, PART_INTERSECTION, GRAZING_GAP or THIN_WALL, when a revolved ring comes out solid, a rotated part lands in the wrong place, instanced parts or materials seem missing, or a GLB exported from Sculta has grey or material-less parts.
---

# Modeling with Sculta

## Overview
Field notes on top of the upstream docs. **Read upstream first, every time:** `~/src/sculta/SKILL.md` and `sculta spec` (plus `sculta spec --topic scene|deform|curves|uv|remesh`). Not installed? `curl -fsSL https://raw.githubusercontent.com/wrong-nebula/sculta/main/docs/agent-setup.md`.

Core rule: **eval output is not proof.** It omits instances and materials. Verify the exported GLB.

## Gotchas (verified, Sculta 0.4.x)

| Symptom | Cause | Fix |
|---|---|---|
| Parse error on a line that looks fine | `//` is not a comment; the error points elsewhere | Comments are `#` only |
| Error "statement must be an assignment" | Bare expressions are rejected | `x = ...` for everything |
| Revolved tube/ring is a solid cylinder | `revolve` auto-closes to the axis, even for an annular profile | `revolve(outer) \| cut(revolve(bore))`, bore longer than the part; or a constant-section ring with `extrude2d(..., holes=)` |
| `arithmetic: expected number` | `a - b` is numeric only; it is **not** a mesh boolean | `a \| cut(b)` ; also `\| add(b)`, `\| intersect(b)`, `union([a, b])` |
| Hollow body is `WT=ok` but downstream reports 2 components | The cavity is fully enclosed (a void inside a solid) | Open the cavity (bore through the neck/end) unless a sealed void is intended |
| `unknown flag '--camera'` / `'--help'` on `eval` | `--camera` belongs to `sculta render`; help is `sculta --help` | `sculta render model.sculta --scene --camera cam.json --out view.png` |
| Comprehension rejected | Comprehensions iterate `range(...)` only | Emit literal lists from Python |
| `segs` rejected | Max 128 | Use 128 |
| Rotated part lands far away | `\| rot()` pivots about the **world origin**; `rot=` kwarg pivots about the primitive centre | Build at origin, rotate, then `move`; or use `rot=` |
| Axis confusion | `rot(0,90,0)` maps the revolve axis +Z to +X; `rot(-phi,0,0)` maps +Z to (0, sin phi, cos phi) | Test with a 1-part probe |
| `box(at=...)` off by half | `box` is centred on `at` | Offset by half-size |
| Instances absent from eval WT/NM list | `inst()` copies aren't listed | Count nodes in the GLB |
| Instances export with no material | `inst()` takes the **prototype's** material | Put `mat()` on the prototype; `inst(...) \| mat()` is an error |
| Part turns default grey | `mat("name")` with no args creates a new grey | Always pass full args — generate them from one function (see building-pbr-material-libraries) |
| Inner faces of a hollow part come out in the outer paint | A trailing `\| mat()` repaints every face, including those the cutter made | `part \| mat(paint) \| cut(_cutter_with_primer_mat)` — **mat before cut** keeps two materials |
| GLB lacks normal/roughness maps | glTF export carries PBR **factors** only | Do texture-level detail in the renderer |
| GRAZING_GAP (`min_dist` < ~0.08 mm) | Near-touching faces: rounding in emitted coordinates, fasteners off the skin's facet grid | Emit coordinates with 6 decimals; snap roll angles to multiples of 360/segs; sink 0.001 mm or open to a deliberate ≥0.2 mm clearance |
| PART_INTERSECTION | Fittings sunk to hide seams | Fine on solids; on thin skins they poke through (see modeling-realistic-construction) |
| THIN_WALL | Intentional skins | Accept if thickness is deliberate; record why |
| FLOATING_SHELL (with WT=ok, genus 1) | A cut broke through and left a loose shell | Never accept: fix the cutter profile |

## Structure that scales
- **One parametric generator** (Python emitting `.sculta`) with flags (`--exploded`, `--game`), not one hand-written file per part. Variants then share dimensions and names.
- Keep part names stable across variants: downstream lookdev and Hullyeah reference them.
- Batch repeats: `cut(cyl(...), at=[...])` and `inst(proto, at=[...])`.

## Verify (every build)
```bash
sculta eval model.sculta --strict --scene --out model.glb --render preview.png   # every part WT=ok
sculta lint --json model.sculta                                                   # read each finding; fix or justify
```
Then parse the GLB (pygltflib or plain JSON): node count = parts + instances, every primitive has a material, materials are the expected set, `metallic` is 0 or 1.

## Common Mistakes
- Copying idioms from an old generator without re-checking them against `sculta spec`.
- Trusting `strict` WT=ok as "the model is right": watertight solids can still be the wrong shape (solid where it should be hollow).
- Reading material colours off the eval log; they aren't there.
