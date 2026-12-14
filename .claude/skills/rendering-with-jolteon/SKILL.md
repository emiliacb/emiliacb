---
name: rendering-with-jolteon
description: Use when writing or debugging Jolteon-Pipe (.jolt) scenes or renders, when strict fails with NOISE_OK or VIS_OK "0 visible pixels", when a material override repaints a whole part, a mat() keyword seems to do nothing, metal reads violet/magenta, whites blow out, the imported model lands in the wrong place, or frame() leaves the subject tiny.
---

# Rendering with Jolteon

## Overview
Field notes on top of the upstream docs. **Read upstream first:** `~/src/jolteon/SKILL.md` and `jolteon spec`. Not installed? `curl -fsSL https://raw.githubusercontent.com/wrong-nebula/sculta/main/docs/agent-setup.md`.

Core rule: **`strict=PASS` checks exposure, clipping, noise and visibility — not materials or appearance.** Look at every image (see verifying-renders-before-delivery).

## Gotchas (verified)

| Symptom | Cause | Fix |
|---|---|---|
| Model sunk to its axis / misplaced | `move((x,y,z))` tuple | `move(x, y, z)` — three args. `place(z=)` rests the lowest point |
| Whole part repainted (inner primer lost) | `part \| mat(...)` replaces **every** material on the part, including a second GLB material from Sculta | Either don't override that part (GLB materials pass through), or override with a `shader=` that branches on `normal`/`pos` (inside = faces pointing at the axis) |
| `a + b \| mat()` only paints `b` | `\|` binds tighter than `+` | `g = a + b` first, then `g \| mat(...)` |
| No wildcard selection | — | Generate groups from GLB node names: `g_steel = n1 + n2 + ...` |
| `from=` error / wrong look | Your material has the same name as a GLB material → ambiguous | New name: `mat("steel_lk", from="steel", ...)` |
| A kwarg has no effect | **Misspelled kwargs are silently ignored** | Check names against `jolteon spec`; diff render with/without |
| Shader error | 64-instruction limit; no comparisons; no swizzles (`pos.x`) or tuple literals | `x(pos)`, `rgb(r,g,b)`; threshold with `min(1,max(0,(a-b)*k))`; assign `base`, `rough`, `metallic`, `coat` |
| Procedural stone/wood looks like contour lines | Thresholded raw `noise()` | Domain-warp (`noise(pos*k + noise(pos*k2)*w)`) and modulate width with a second noise; check a close-up |
| Metal looks violet/magenta | Thin-film `irid` on metal | Remove `irid` unless the part is genuinely heat-tinted and you've seen it render. It's **not** a "missing material" |
| Colours too light/saturated | `base=` is **linear**; Sculta `color=` is sRGB | Convert sRGB→linear for `base` |
| Whites clip | `auto_ev=true` on bright subjects | Fixed `ev=` and check `blown` |
| NOISE_OK fails at 16–32 spp (CPU) | CPU pt needs more samples; `--backend gpu` needs `--features gpu` | Iterate at low spp with `--no-strict` or `engine="fast"`; finals at ~192 spp **with strict** |
| VIS_OK fails for many tiny parts | Sub-pixel fasteners report "outside frustum" | `screws_group \| hero(false)`; also on the set/table, or strict fails on clipping |
| Strict FAIL wrote no PNG | By design | Fix the failure; a `--no-strict` final must be disclosed |
| `frame(...)` leaves subject small | Fits a bounding sphere | Compute camera from per-part bboxes, or set `pos/target/fov` by hand |
| Import not found | Relative paths resolve from the **script's directory** | Paths relative to the `.jolt`, or absolute |
| `eval --help` renders a default scene; `800x400` read as a file | CLI quirks | Resolution lives in `render(res=(w,h))` |
| No fisheye lens | — | Distort in post |

Also: `inspect` doesn't list materials or bounds — read the GLB JSON. GLB extras may claim `mm`; Sculta GLBs are metres.

## Workflow
1. Generate the `.jolt` from a script (`make_*.py`) that reads node→material from the GLB and emits material groups from the material library. Never hand-maintain hundreds of `mat()` lines.
2. Low-res preview → view it → fix → repeat.
3. Final: full res, strict on, log `strict=PASS`, then view the full image and crops.

## Common Mistakes
- Applying one `mat` to a hollow section and losing the inside colour.
- A radius-based "inside" test also catches the external face of end closures/bulkheads — gate those by normal direction too, and check a crop.
- Shader constants (axis height, radius) hard-coded instead of emitted from the same numbers as the placement.
- "Left/right" ambiguity: state whether it's viewer's left or the object's port side.
