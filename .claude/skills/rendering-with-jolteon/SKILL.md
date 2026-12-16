---
name: rendering-with-jolteon
description: Use when writing or debugging Jolteon-Pipe (.jolt) scenes or renders, when strict fails with NOISE_OK or VIS_OK "0 visible pixels", when a material override repaints a whole part, a mat() keyword seems to do nothing, metal reads violet/magenta, whites blow out, the imported model lands in the wrong place, frame() leaves the subject tiny, a base_map/normal_map tiles or lands wrong, the sun lights the wrong side, or parts behind glass lose their wear or look grainy.
---

# Rendering with Jolteon

## Overview
Field notes on top of the upstream docs. **Read upstream first:** `~/src/jolteon/SKILL.md` and `jolteon spec`. They are the tool's own documentation, not workspace: read them even when your writes are confined to one work folder. If the file is missing, `jolteon spec` alone prints the language. Not installed? See below.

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
| `ERR [dsl] unknown material 'x'` | `from=` copies a material already in the scene: one the imported GLB carries, or an earlier `mat()` name | Set pieces that are not in the GLB (floor, chocks, props built in the `.jolt`): no `from=`, pass every value |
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
| `lens=36` frames wider than 36 mm on a non-square image | `camera()` converts focal length using the aspect known at that line, before `render(res=)` | Focal length in px, measured (12 named spheres, Cryptomatte centroids, RMS 0.04–0.08 px): `render(res=)` before `camera()`: `f = W·lens/36`; `camera()` first: `f = H·lens/36`. `fov=` is vertical: `f = (H/2)/tan(fov/2)`. Principal point `(W/2 − sx·W, H/2 + sy·H)` px (y down) for `shift=(sx,sy)`. Up is +Z, no roll. `fov` is clamped silently to 5–140°: for a narrower view use `lens=` |
| Gizmo or marker spheres all land on one Cryptomatte id | Manifest names are script variable names: an unassigned primitive is named by its type (`sphere`), and `g = a + b` gives both pieces the name `g` | Assign each marker its own variable (`m1 = sphere(...)`), then take each centroid by its name. Checked against the focal-length formula above: 0.04–0.08 px |
| A part with pixels reads "not in the manifest" (8 of 1000 instance names in a test) | The manifest lists each name's raw hash; the pixels hold it with bit 23 flipped when its exponent bits are 0 or 255 | Read ids with `manifest_ids()` in matching-reference-photos `scripts/depth_compare.py` (`part_masks`, `void_xray`, `key_fill` use it). In a reader of your own: `if (h >> 23) & 0xFF in (0, 255): h ^= 1 << 23` |
| `res=` or `shift=` doesn't do what you expect | `res` is clamped to 32–4096 px per side; `shift=(sx,sy)` is in image widths/heights | Check the logged size; shift 0.5 moves the frame by half its width |
| A `mat()` kwarg is rejected by your validator but works | `spec` lists only part of `mat()` | Also valid: `trans_color, wear_color, wear_rough, smudge_mm, spec, diff_rough, emission_color, bevel, grain_scale, cavity_dirt, joint`, and the maps: `base_map, rough_map, mr_map, ao_map, ao_strength, normal_scale, uv_scale` (see Texture maps) |
| `mat("glass")` looks different from its kwargs | A name that matches a preset starts from that preset | Unique names (`glass_lk`) plus `from=` |
| A GLB node can't be referenced by name | Node names become DSL identifiers: only `[a-z0-9_]` | Name Sculta parts in lowercase snake_case |
| Sun lights the wrong side; renders with different sun angles are byte-identical | `sun_light("k", 150, 55)`: positional az/el are **ignored**, it falls back to az=35, el=42 | Always `sun_light("k", az=, el=, lux=)`. Direction to the sun = (sin az·cos el, −cos az·cos el, sin el): az 0 → −Y, 90 → +X, 180 → +Y. `lux` is measured facing the sun |
| Daylight fill far too weak; the sky ignores the sun's position | At `ev=0`, `env("clear_day_sky")` gives 343 lx on a horizontal meter, against 61 klx from `sun_light(lux=95000, el=40)` (~180×). `clear_day_sky` ignores `sun_az`/`sun_el` (byte-identical renders); only `env("sky")` reads them | `ev=5.6` gave 16.6 klx of sky, 21 % of the total. Meter it with `incident()` (sun and env are listed apart) |
| `edge_wear`, `dust`, `cavity`, decals missing on parts seen through glass | Wear, dust, cavity, joint grime, bevel and scratches are computed only where the camera ray first hits; decals up to the second hit. Behind a pane (two interfaces) none of them render. `base_map` still does | Put what must show through glass into the maps. Checked: `edge_wear` 0.25 behind glass gave a byte-identical PNG to 0 |
| Surfaces behind glass grainy or speckled at final spp | Measured, 64 spp: seed-to-seed noise 4.6 levels behind a `trans=1` pane vs 0.64 without it (7×); the same with `rough=0`, still there with `ior=1.0`; `denoise="atrous"` did not clean it | Look at a full-resolution crop of everything seen through glass. A 768-spp close-up of a canopy still showed dark specks on the seat: no fix found beyond spp |
| Reflections land in the wrong place | The HDRI's rotation convention isn't obvious; a flat facet reflects light from twice its own azimuth | Calibrate `rot` once with a mirror sphere in the set before placing strips |
| An object behaves like a different one | A script variable with an object's name shadows it | Don't reuse GLB node names as variable names |
| Bare metal gets bluish-grey flecks / turns darker | `edge_wear`, `scratches`: chips force metalness 0.95–0.98 in `wear_color` (default bluish grey). `smudge`: darkens base up to 24 % (below F0) | On bare metal, set `wear_color` to the metal's own F0 or skip wear; age with roughness. Keep `smudge` ≤ 0.1 on metals |
| `finish="cast_stipple"` adds texture you didn't ask for | It applies an implicit ~38 µm bump | Use it only for genuinely stippled castings |
| `aniso` has no direction | Anisotropy needs glTF tangents | In Sculta add `\| tangents(mode="radial")` to turned parts |
| Coloured liquid (coffee, wine) looks like painted plastic | Liquid colour is **absorption**, not `base` | Jolteon reads `KHR_materials_volume` (`attenuationColor`, `attenuationDistance`) from the GLB. Sculta doesn't write it: patch the GLB after export (or tint with `trans_color` in a shader) |
| `rot`/`move` lands a group in the wrong place | They act about the world origin | Rotate at the origin, then move; `place()` rests the bbox minimum. Pass `x=`, `y=` explicitly |
| `incident()` meter reads 0 lux | The meter point is inside a solid | Put it just above the surface (+1 mm along the normal) |
| `ERR [dsl] incident: facing='light' is neither 'camera' nor a light` | In `jolteon spec`, `facing="light"` stands for the **name** you gave a light; the word `light` itself is rejected | `sun_light("sun", ...)` then `incident("m", pos=..., facing="sun")`; or `facing="camera"`, `facing=(x,y,z)` (a point to face) or `normal=(nx,ny,nz)` |
| The sky is near black at the exposure metered for a sunlit subject; a dark underside merges with it | `env("sky", sun_el=-90)` (the sky without its own sun, under a `sun_light`) gave 94 lx on a horizontal meter against 61 klx from `sun_light(lux=95000, el=40)`: at the metered `ev=-4.83` its background came out about `#00050f` | `env(..., bg_ev=E)` brightens only what the camera sees of the environment directly (camera rays that miss); lighting, reflections and refraction stay as they were. Render with `bloom=0`: measured on a test object, `bg_ev` 3, 5 and 7 with `bloom=0` left every object pixel more than 2 px from its edge byte-identical, glass included; with the default bloom, `bg_ev=7` changed them by 4.5 levels on average (11 on a dark part). Glass keeps reflecting the dim sky: to brighten that, raise the env's `ev` (that raises the fill too). For a photo comparison, put the photo's sky behind it with `bg_plate.py` (fitting-light-to-photos, step 3b) |
| EXP_OK fails while the subject is exposed right, because most of the frame is a dark background | EXP_OK reads the whole frame: it fails when its median `Y_p50` is below 0.04 or more than 55 % of it is black | Measured: subject median 0.56, frame `Y_p50=0.02`, black 54 %: FAIL. With `bg_ev=2` (and `bloom=0`): `Y_p50=0.09`, black 2.2 %, PASS, object pixels unchanged. Or `dark_field=true` (judges the hero pixels; it also relaxes NOISE_OK to 12×, so say so). Judge the subject itself from its Cryptomatte coverage: `python3 -c "import sys,numpy as n;sys.path.insert(0,'scripts');from oidn_denoise import read_exr;from PIL import Image;c=read_exr('r.exr')['CryptoObject00.G']>0;y=n.asarray(Image.open('r.png').convert('L'))/255;print('subject median',n.median(y[c]))"` |
| Strict FAIL on a comparison render with a bright sky behind (`bg_ev`) | EXP_OK reads the whole frame's median: measured with `bloom=0`, `bg_ev` 3/5/7 passed (`Y_p50` 0.28/0.56/0.79), 8 and 9 failed (0.86, 0.92); the object's pixels don't change with `bg_ev` | Fine for a comparison render, not for a deliverable: render it `--no-strict` (strict FAIL writes no PNG), check that `strict_failures` in the log lists only EXP_OK, and judge the subject from its Cryptomatte coverage (row above) |
| Edges show 1-px steps with `bloom=0` | Low spp or `engine="fast"`, not `bloom=0`. Edge error against a 4× supersampled reference, mean/p95 levels: `pt` 64 spp 2.57/8.2 (bloom 0.03: 3.74/8.0, so bloom adds error), 16 spp 3.89/15.3, 4 spp 7.77/32.9, 256 spp 2.16/6.4; `fast` 13.47/51.6 with or without bloom; `fxaa` and sharpen changed nothing | Raise spp, or render at 2× and downsample in linear light (2× at 16 spp: 1.47/5.9). Keep `bloom=0` on comparison renders |
| Cyclorama edges in frame; contact check needs the floor height | `studio_cyclorama(size=S)`: floor at **z=0**, curve and wall towards **+Y**, open sides at x=±S/2 | Camera looking along +Y (or `rot` the set to face it); make `S` ≥ 3× the hero length; rest the hero at z=0 |
| `frame(...)` leaves subject small | Fits a bounding sphere | Compute camera from per-part bboxes, or set `pos/target/fov` by hand |
| Import not found | Relative paths resolve from the **script's directory** | Paths relative to the `.jolt`, or absolute |
| `eval --help` renders a default scene; `800x400` read as a file | CLI quirks | Resolution lives in `render(res=(w,h))` |
| No fisheye lens | — | Distort in post |
| A posed part ends up somewhere else | `rot(x,y,z)` is degrees, `Rz·Ry·Rx`, about the **world origin**, applied after the current transform; there is no node hierarchy; GLBs load Y-up→Z-up, a GLB point (x,y,z) lands at (x, −z, y) | Rotate about a pivot `p` with `move(-p) \| rot(...) \| move(p)`; compose parent and child transforms yourself |
| Wide shot costs as much as a close-up of the hero | spp is spent on the whole frame | `focus(parts="a,b", context_spp=4)` (pt only) gives full spp only where paths touch those parts; it changes the surrounding pixels, so don't use it for window composites |
| A decal (number, letters) is stretched or bent | Decals are projected: on a strongly curved area or across a transition between surfaces the projection stretches | Place it on the flattest area of the same location, check it in a crop at final resolution, or split it into pieces that each sit on one surface |

Also: `inspect` doesn't list materials or bounds — read the GLB JSON. GLB extras may claim `mm`; Sculta GLBs are metres.

## Texture maps
`mat()` reads image maps that `jolteon spec` does not list (`crates/jolteon-dsl/src/lib.rs`, the `mat` handler):
- `base_map=` (sRGB PNG); `rough_map=` or `mr_map=`, one slot in glTF layout (G = roughness, B = metallic; `mr_map` wins); `normal_map=` (tangent space); `ao_map=` with `ao_strength=`; `normal_scale=`; `uv_scale=` (multiplies the UVs).
- The factors multiply the maps: pass `base=(1,1,1), rough=1.0` when the map holds the values. `metallic=0` stays 0 whatever B holds.
- UVs and tangents come from the GLB's `TEXCOORD_0` and `TANGENT`. A mesh without them gets box UVs from its own coordinates (1 UV = 1 m) and tangents from those: a tiling map repeats every metre, an atlas lands wrong. Sculta writes a UV atlas only with `| unwrap()`; for an atlas painted in metres, see building-pbr-material-libraries.
- `triplanar_mm=T` needs no UVs: it projects from world position, one repeat every T mm, and the map stays put when the part moves.

## Lighting metal and glass
- **Polished metal shows reflections, not shading.** Each flat facet mirrors one direction. Decide what every facet sees (softbox, dark card, black void) and place lights for those directions. A big softbox everywhere reads as white plastic. The fix is dark surroundings and shaped lights, not roughness.
- **Find which light makes a highlight**: drop one light 3 stops at a time and compare. Don't change roughness or several lights at once.
- **Glass** needs something to refract: a graded backdrop or edge lights. Liquid inside glass is a separate object (see modeling-realistic-construction).
- Meter with `incident()` and use its `ev_hint` for `render(ev=)` instead of guessing exposure. Under a real-size sun (tens of klx) `ev=0` is several stops over: a light grey test part (sRGB 0.75) read `#dfe0e2` with 1.6 % of the frame clipped at `ev=0`, and `#7d7f81` at the metered `ev=-4.83`.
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
- Dotted 1-px dark lines across a smooth sky in the output come from the EXR, not from the denoiser: Jolteon's half-float encoder writes a few values at half their size, and in a gradient they line up along its iso-lines. The script repairs them on reading (prints how many): on a 480×360 test render, background pixels more than 3 levels off Jolteon's own PNG went from 28, on two dotted arcs, to 0. Any other tool that reads Jolteon's EXR beauty sees the lines.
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
