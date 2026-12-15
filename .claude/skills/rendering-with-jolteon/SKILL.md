---
name: rendering-with-jolteon
description: Use when writing or debugging Jolteon-Pipe (.jolt) scenes or renders, when strict fails with NOISE_OK or VIS_OK "0 visible pixels", when a material override repaints a whole part, a mat() keyword seems to do nothing, metal reads violet/magenta, whites blow out, the imported model lands in the wrong place, or frame() leaves the subject tiny.
---

# Rendering with Jolteon

## Overview
Field notes on top of the upstream docs. **Read upstream first:** `~/src/jolteon/SKILL.md` and `jolteon spec`. Not installed? See below.

## Install and configure
Sculta's `agent-setup.md` does not cover Jolteon, and Jolteon has no npm package. Ask before installing Rust, touching an existing clone, or editing any config.
```bash
git clone https://github.com/wrong-nebula/jolteon.git ~/src/jolteon
(cd ~/src/jolteon && cargo build --release --bin jolteon --bin jolteon-mcp)
```
- Jolteon has no `--version`. Check the install with `~/src/jolteon/target/release/jolteon spec | head -n 1`, which prints `Jolteon-Pipe v0.1 ...`.
- GPU builds are optional: `--features gpu`, Metal on macOS or Vulkan with ray-query drivers. Then render with `--backend gpu`.
- MCP only if asked: `claude mcp add jolteon -- ~/src/jolteon/target/release/jolteon-mcp`.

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
| Shader error | 64-op limit (`MAX_OPS`); **every constant, read and operator counts**; no comparisons; no swizzles (`pos.x`) or tuple literals | `x(pos)`, `rgb(r,g,b)`; threshold with `min(1,max(0,(a-b)*k))`; assign `base`, `rough`, `metallic`, `coat`. Over the limit: drop terms one at a time until it compiles, then split the effect (decals for markings, separate parts for zones) |
| Decals vanish on a part with `shader=` | The shader runs **after** decals are composited into `base`; `base = rgb(...)` overwrites them | Modulate the incoming value (`base = base * k`, `base = base + ...`), never assign a constant colour on a decaled part |
| Zoned paint (grey top / white belly, two-tone) | — | `shader=` mask from the normal or position (`min(1,max(0,z(normal)*k))`) blended into the incoming `base`; check the boundary in a close-up |
| Procedural stone/wood looks like contour lines | Thresholded raw `noise()` | Domain-warp (`noise(pos*k + noise(pos*k2)*w)`) and modulate width with a second noise; check a close-up |
| Metal looks violet/magenta | Thin-film `irid` on metal | Remove `irid` unless the part is genuinely heat-tinted and you've seen it render. It's **not** a "missing material" |
| Colours too light/saturated | `base=` is **linear**; Sculta `color=` is sRGB | Convert sRGB→linear for `base` |
| Whites clip | `auto_ev=true` on bright subjects | Fixed `ev=` and check `blown` |
| NOISE_OK fails at 16–32 spp (CPU) | CPU pt needs more samples; `--backend gpu` needs `--features gpu` | Iterate at low spp with `--no-strict` or `engine="fast"`; finals **with strict** at 192 spp for matte subjects, 512–960 for polished metal + glass. Limit: `noise_p95` ≤ 5×`adaptive` (0.10 by default) |
| strict PASS shows `noise_p95=0.000` | Above **2,000,000 px** (no `focus`), Jolteon renders in streaming mode and **never measures noise**: NOISE_OK passes empty | Keep finals ≤ 2 Mpx (1600×1067 = 1.7 Mpx), or measure noise with a ≤ 2 Mpx probe at the same spp and report it |
| PNG unreadable / truncated | Streaming mode writes the PNG progressively and deletes it if strict fails | Open it only after `jolteon` exits |
| CLIP fails on a deliberate close-up (hero cut by the frame) | Strict expects the hero inside the frame | `render(..., crop=true)` |
| VIS_OK fails for many tiny parts | Sub-pixel fasteners report "outside frustum" | `screws_group \| hero(false)`; also on the set/table, or strict fails on clipping |
| Strict FAIL wrote no PNG | By design | Fix the failure; a `--no-strict` final must be disclosed |
| `render(..., strict=false)` still fails strict | `jolteon eval` uses its own CLI flag (default strict) and ignores the script's `strict=` | Pass `--no-strict` on the command line |
| VIS_OK fails on glass, liquid in glass, or fully enclosed parts | Visibility rays pass through transmissive surfaces; enclosed parts are never hit | `hero(false)` on transmissive and internal objects; keep the opaque hero as `hero(true)` |
| NOISE_OK fails at 192 spp on a dark backdrop | Near-black background pixels dominate the noise metric | `render(..., dark_field=true)` for dark-field product shots. It also relaxes the noise limit from 5× to 12× `adaptive`: use it only when the frame really is dark-field, and say so in the README |
| `lens=36` frames wider than 36 mm on a non-square image | `camera()` converts focal length using the aspect known at that line, before `render(res=)` | Set `fov=` (vertical degrees) directly for non-square frames. `fov` is clamped silently to 5–140°: for a narrower view use `lens=` computed for the aspect at that line |
| `res=` or `shift=` doesn't do what you expect | `res` is clamped to 32–4096 px per side; `shift=(sx,sy)` is in image widths/heights | Check the logged size; shift 0.5 moves the frame by half its width |
| A `mat()` kwarg is rejected by your validator but works | `spec` lists only part of `mat()` | Also valid: `trans_color, wear_color, wear_rough, smudge_mm, spec, diff_rough, emission_color, bevel, grain_scale, cavity_dirt, joint` |
| `mat("glass")` looks different from its kwargs | A name that matches a preset starts from that preset | Unique names (`glass_lk`) plus `from=` |
| A GLB node can't be referenced by name | Node names become DSL identifiers: only `[a-z0-9_]` | Name Sculta parts in lowercase snake_case |
| Reflections land in the wrong place | The HDRI's rotation convention isn't obvious; a flat facet reflects light from twice its own azimuth | Calibrate `rot` once with a mirror sphere in the set before placing strips |
| An object behaves like a different one | A script variable with an object's name shadows it | Don't reuse GLB node names as variable names |
| Bare metal gets bluish-grey flecks / turns darker | `edge_wear`, `scratches`: chips force metalness 0.95–0.98 in `wear_color` (default bluish grey). `smudge`: darkens base up to 24 % (below F0) | On bare metal, set `wear_color` to the metal's own F0 or skip wear; age with roughness. Keep `smudge` ≤ 0.1 on metals |
| `finish="cast_stipple"` adds texture you didn't ask for | It applies an implicit ~38 µm bump | Use it only for genuinely stippled castings |
| `aniso` has no direction | Anisotropy needs glTF tangents | In Sculta add `\| tangents(mode="radial")` to turned parts |
| Coloured liquid (coffee, wine) looks like painted plastic | Liquid colour is **absorption**, not `base` | Jolteon reads `KHR_materials_volume` (`attenuationColor`, `attenuationDistance`) from the GLB. Sculta doesn't write it: patch the GLB after export (or tint with `trans_color` in a shader) |
| `rot`/`move` lands a group in the wrong place | They act about the world origin | Rotate at the origin, then move; `place()` rests the bbox minimum. Pass `x=`, `y=` explicitly |
| `incident()` meter reads 0 lux | The meter point is inside a solid | Put it just above the surface (+1 mm along the normal) |
| Cyclorama edges in frame; contact check needs the floor height | `studio_cyclorama(size=S)`: floor at **z=0**, curve and wall towards **+Y**, open sides at x=±S/2 | Camera looking along +Y (or `rot` the set to face it); make `S` ≥ 3× the hero length; rest the hero at z=0 |
| `frame(...)` leaves subject small | Fits a bounding sphere | Compute camera from per-part bboxes, or set `pos/target/fov` by hand |
| Import not found | Relative paths resolve from the **script's directory** | Paths relative to the `.jolt`, or absolute |
| `eval --help` renders a default scene; `800x400` read as a file | CLI quirks | Resolution lives in `render(res=(w,h))` |
| No fisheye lens | — | Distort in post |
| A posed part ends up somewhere else | `rot(x,y,z)` is degrees, `Rz·Ry·Rx`, about the **world origin**, applied after the current transform; there is no node hierarchy; GLBs load Y-up→Z-up, a GLB point (x,y,z) lands at (x, −z, y) | Rotate about a pivot `p` with `move(-p) \| rot(...) \| move(p)`; compose parent and child transforms yourself |
| Wide shot costs as much as a close-up of the hero | spp is spent on the whole frame | `focus(parts="a,b", context_spp=4)` (pt only) gives full spp only where paths touch those parts; it changes the surrounding pixels, so don't use it for window composites |
| A decal (number, letters) is stretched or bent | Decals are projected: on a strongly curved area or across a transition between surfaces the projection stretches | Place it on the flattest area of the same location, check it in a crop at final resolution, or split it into pieces that each sit on one surface |

Also: `inspect` doesn't list materials or bounds — read the GLB JSON. GLB extras may claim `mm`; Sculta GLBs are metres.

## Lighting metal and glass
- **Polished metal shows reflections, not shading.** Each flat facet mirrors one direction. Decide what every facet sees (softbox, dark card, black void) and place lights for those directions. A big softbox everywhere reads as white plastic. The fix is dark surroundings and shaped lights, not roughness.
- **Find which light makes a highlight**: drop one light 3 stops at a time and compare. Don't change roughness or several lights at once.
- **Glass** needs something to refract: a graded backdrop or edge lights. Liquid inside glass is a separate object (see modeling-realistic-construction).
- Meter with `incident()` and use its `ev_hint` for `render(ev=)` instead of guessing exposure.
- `area_light(..., target=)` and `aim(..., offset=)` exist for placing lights precisely.
- A hard-edged wedge of light on a visible floor in a wide shot is an area light's panel plane crossing the set. Find it by turning off each light in turn (not by guessing); move or tilt that light.

## Denoising: OIDN instead of `denoise="atrous"` (CPU `pt`)
Measured on one scene (aircraft, 400×267, `pt`, against 2048 spp with `denoise="off"`), FLIP on the object with `flip_diff.py` (verifying-renders-before-delivery), lower is better:

| spp | `denoise="off"` | `denoise="atrous"` | OIDN (`scripts/oidn_denoise.py`) |
|---|---|---|---|
| 16 | 0.044 | 0.051 | **0.035** |
| 64 | 0.027 | 0.046 | **0.024** |
| 256 | 0.018 | 0.044 | **0.017** |

À-Trous was worse than no filter at every spp (blotches on flat panels). OIDN gains most at low spp and barely helps at 256.
- **Use it**: `render(..., denoise="off")` plus `--exr`, then `python3 scripts/oidn_denoise.py --exr x.exr --scene x.jolt --out x.png`. It applies Jolteon's own exposure, tone map and dither (checked: mean 0.01 level of 255 from Jolteon's PNG; `--no-denoise --check` repeats the check). It adds ~0.3 s at 400×267, ~4.5 s at 1600×1067 on CPU.
- **Validate per scene** before a set of finals: one ≤ 2 Mpx frame at the final spp, OIDN vs raw, both against the same frame at ≥ 8× the spp with `denoise="off"` (2048 for 256 above), with `flip_diff.py`. Keep OIDN only if its object FLIP is lower than the raw render's; open the boxes it lists (glass and fine detail can come out smooth).
- NOISE_OK reads the sample variance before any denoiser (same `noise_p95` with `off` and `atrous`): strict gates a `denoise="off"` render the same way, and says nothing about what OIDN removes.
- Leave out `--albedo` (Jolteon's first-hit albedo made it worse at every spp); the EXR has no full normals. The bare background keeps the raw pixels by default (denoising it raised its FLIP 4–5×).
- Not compared: OIDN on GPU and Jolteon's Metal denoiser. Don't mix denoisers in one delivery.

## Workflow
1. Generate the `.jolt` from a script (`make_*.py`) that reads node→material from the GLB and emits material groups from the material library. Never hand-maintain hundreds of `mat()` lines.
2. Low-res preview → view it → fix → repeat.
3. Final: full res, strict on, log `strict=PASS`, then view the full image and crops.

## Common Mistakes
- Applying one `mat` to a hollow section and losing the inside colour.
- A radius-based "inside" test also catches the external face of end closures/bulkheads — gate those by normal direction too, and check a crop.
- Shader constants (axis height, radius) hard-coded instead of emitted from the same numbers as the placement.
- "Left/right" ambiguity: state whether it's viewer's left or the object's port side.
