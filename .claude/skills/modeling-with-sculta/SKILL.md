---
name: modeling-with-sculta
description: Use when writing or debugging Sculta-Pipe (.sculta) models, when sculta eval/lint reports a confusing error line, PART_INTERSECTION, GRAZING_GAP or THIN_WALL, when a revolved ring comes out solid, a rotated part lands in the wrong place, instanced parts or materials seem missing, or a GLB exported from Sculta has grey or material-less parts.
---

# Modeling with Sculta

## Overview
Field notes on top of the upstream docs. **Read upstream first, every time:** `~/src/sculta/SKILL.md` and `sculta spec` (plus `sculta spec --topic scene|deform|curves|uv|remesh`). They are the tool's own documentation, not workspace: read them even when your writes are confined to one work folder. If the file is missing, `sculta spec` alone prints the language. Not installed? See below.

## Install and configure
Check first: `~/src/sculta/target/release/sculta --version` prints `sculta 0.4.x`.

Ask first, and show the exact change before making it:
- before installing Rust or Node;
- before touching an existing `~/src/sculta`;
- before editing shell profiles or MCP/agent config files.

The native build is recommended, and it's needed for local `load()` and for `sculta inspect`. It requires `cargo` and `git`:
```bash
git clone https://github.com/wrong-nebula/sculta.git ~/src/sculta
(cd ~/src/sculta && cargo build --release)
```
- Binaries: `~/src/sculta/target/release/sculta` and `sculta-mcp`. Call them by absolute path. Symlink them onto PATH only if the person agrees.
- Without cargo: `npx -y sculta-3d`. That's WASM on Node 18+, with no local `load()` or `inspect`.
- MCP only if asked: `claude mcp add sculta -- ~/src/sculta/target/release/sculta-mcp`.
- Units: metres by default (glTF, games). Use `units("mm")` for print and CAD.
- The upstream procedure is `curl -fsSL https://raw.githubusercontent.com/wrong-nebula/sculta/main/docs/agent-setup.md`. It **prints** a 6-step guide, ending `End of setup file.`, and installs nothing. It covers Sculta only.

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
| Mirrored part has twice the volume and spans both sides | `\| mirror(x\|y\|z)` unions a mirrored copy with the original (a test part: vol 0.080 → 0.160, bbox across both sides) | For the mirror image alone: `\| scale(1,-1,1)` (or `-1` on x or z). Same test part: vol 0.080 on the other side, `WT=ok`, the GLB's normals agree with its winding |
| `box(at=...)` off by half | `box` is centred on `at` | Offset by half-size |
| Instances absent from eval WT/NM list | `inst()` copies aren't listed | Count nodes in the GLB |
| Node count ≠ part count; instance names not found in the GLB | `inst()` nodes are named `<prototype>_<i>`, not by the variable they were assigned to | Match instances by prototype prefix |
| Height/contact measured on the wrong axis; instance positions look wrong | GLB is glTF **Y-up**, metres; the `.sculta` model is Z-up. Deduplicated instances carry rotation and scale on the node | Measure up on Y in the GLB, and apply each node's full matrix (T·R·S), not just `translation` |
| Instances export with no material | `inst()` takes the **prototype's** material | Put `mat()` on the prototype; `inst(...) \| mat()` is an error |
| Part turns default grey | `mat("name")` with no args creates a new grey | Always pass full args — generate them from one function (see building-pbr-material-libraries) |
| Inner faces of a hollow part come out in the outer paint | A trailing `\| mat()` repaints every face, including those the cutter made | `part \| mat(paint) \| cut(_cutter_with_primer_mat)` — **mat before cut** keeps two materials |
| GLB lacks normal/roughness maps; no `TEXCOORD_0`/`TANGENT` | glTF export carries PBR **factors** only. `\| unwrap()` writes a [0,1] LSCM atlas plus tangents. `\| tangents()` writes `TEXCOORD_0` too, but not an atlas: on a cylinder every u was 0.2 | Maps live in the renderer (Jolteon `base_map=` ...). For UVs: `\| unwrap()` on the part, or the box-projection pass in building-pbr-material-libraries (`scripts/glb_uv.py`) on the GLB |
| GRAZING_GAP | Faces closer than the window **5e-4 × the pair's bbox diagonal** (≈0.08 mm for a 16 cm pair, ≈5 mm for a 10 m pair); rounding in emitted coordinates; fasteners off the skin's facet grid | Emit coordinates with 6 decimals; snap roll angles to multiples of 360/segs; **overlap** 0.001 mm into the mating part. For large assets with real clearances (hinge gaps, control-surface slots), set `--contact-tolerance L` (model units) below the smallest intended gap and keep every intended gap above it |
| `sheet()` part is offset by half its thickness | `t=` is centred on the surface | Offset the surface by `t/2` |
| Bevel or inset on an `extrude2d` part is smaller than asked | It is clamped silently to fit | Check the size in the preview; keep bevels below half the thinnest wall |
| Offset polygon has spikes ("swallowtails") at sharp corners | Mitred offsets self-intersect at acute angles | Round the corners first, or limit the miter |
| PART_INTERSECTION | Fittings sunk to hide seams; intended press fits (rivets, valve, knob) | Fine on solids; on thin skins they poke through (see modeling-realistic-construction). The finding doesn't name the pair: read the `Intersecting` entries in the contacts list. Justify each intended one in a README table (pair, depth, reason) |
| PART_INTERSECTION / GRAZING_GAP on a thread only at some rotations | The faceted thread's chord sag `r·(1 − cos(π/segs))` is close to the thread clearance | Raise `segs` until the sag is below half the clearance |
| THIN_WALL / EXTREME_ASPECT on a large set slab (floor, table top) | A thin slab metres wide | Lint the set separately; list it as accepted in the README |
| GLB has a single node | `sculta eval` without `--scene` exports only the last part | Always `--scene` for assemblies |
| `bevel` "folds faces through each other" | Order of bevels on one part | Bevel the rims first, then vertical edges |
| THIN_WALL | Intentional skins (filter plates, sheet metal, backdrops) | No allowlist exists: accept if thickness is deliberate, and list each accepted part and its thickness in the README |
| `--strict` fails with `SCULTA_BOOLEAN_APPROXIMATE` (`Boolean used a shifted tool`) and names no part: `invariant violation on 'scene'`, no line; `lint` reports `part: scene` | Two faces or edges nearly coincide (1e-6 m apart in the check below), so the Boolean shifted its tool. A `\| add()` or `\| cut()` on a part's own line names that line and part; inside `union([...])` it doesn't | Find the part by building the file up to each part in turn (below), then move the two near faces apart by more than the tolerance, or overlap them (see GRAZING_GAP) |
| FLOATING_SHELL (with WT=ok, genus 1) | A cut broke through and left a loose shell | Never accept: fix the cutter profile |
| FLOATING_SHELL on a part that is meant to be several pieces (left + right, a pair of pylons) | One part holds disjoint solids | Emit one named part per piece (`pylon_l`, `pylon_r`) |
| After changing outer sections (loft, fuselage, shell), a cockpit tub, gun port or other inner cut pokes through the skin or ends up buried inside it; `lint` says nothing | Inner cuts are positioned from old dimensions, not from the new surface | Derive inner cuts from the same section function as the skin. After any section change, look at a `--cut` section and a close render of each cut |

**Finding the part behind an unnamed strict failure.** Build the file up to the end of each part in turn; without `--scene` Sculta exports the last part, and the first part whose build fails is the one:
```bash
f=model.sculta
grep -nE '^[A-Za-z_][A-Za-z0-9_]* *=' "$f" | cut -d: -f1 > _starts; echo $(( $(wc -l < "$f") + 1 )) >> _starts
grep -nE '^[a-z][a-z0-9_]* *=' "$f" | while IFS=: read n rest; do
  p=${rest%%=*}; end=$(( $(awk -v n="$n" '$1>n{print;exit}' _starts) - 1 ))
  head -n "$end" "$f" > _upto.sculta
  sculta eval _upto.sculta --strict --out _upto.glb >/dev/null 2>&1 && echo "$p ok" || { echo "$p FAILS"; break; }
done
```
Checked on two files with the shifted Boolean inside the second part's `union([...])`, one with statements over several lines: both gave `alpha ok`, `bravo FAILS`. Parts after the failing one fail too, because its statement still runs.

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
