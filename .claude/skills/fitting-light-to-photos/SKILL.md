---
name: fitting-light-to-photos
description: Use when a render must be compared with or match a photo's lighting, sun direction, shadow side brightness, exposure or background; when a render's highlights, dark bands or cast shadows fall elsewhere than in the photo; when the side away from the sun renders near black; when the sky behind a render is near black and outlines have another contrast than in the photo; or when a strict EXP_OK check fails on a frame that is mostly dark background.
---

# Fitting Light to Photos

## Overview
Shading is how you read form. A render lit differently from the photo gets other highlights, other dark bands and other shadows for the same shape, so its shading can't be compared with the photo's. Fit the light **from the photo itself**: the sun's direction from its shadows or shading, then exposure, sky and ground bounce in rounds against the photo, then the photo's own sky behind the render.

**REQUIRED BACKGROUND:** rendering-with-jolteon (`sun_light`, `env`, `incident`, `render(ev=)`, `bg_ev`).

## Before you start
- A camera solved for the photo and a render aligned to it, with that render's EXR exactly as Jolteon `--exr` wrote it or warped with `warp_exr.py` (matching-reference-photos, camera.md: steps 4 and 4a). Without a solved camera none of this works.
- The render painted like the photo (same paint and markings: they change the medians `key_fill.py` reads). After any paint change, run the step 3 rounds again.
- Scripts are in `scripts/` here: `fit_light.py`, `key_fill.py`, `bg_plate.py`. Each has `--help`; `key_fill.py` and `bg_plate.py` have `--self-test`. They read EXRs with `depth_compare.py` from matching-reference-photos/scripts, so keep the two skills side by side. They need numpy and pillow; `key_fill.py` and `bg_plate.py` also scipy (`python3 -m venv .venv && .venv/bin/pip install numpy pillow scipy`).

## Checklist
1. Check Jolteon's azimuth and elevation convention once (step 4 below).
2. Sun direction: from 3+ cast shadows (step 1), and from the shading with `fit_light.py` (step 1b). Done: azimuth, elevation and **spread** in `DIFFS.md`, shadow masks or `sheet.png` opened and checked against the photo.
3. Sun or overcast (step 2).
4. Exposure, sky and ground bounce in rounds with `incident()` and `key_fill.py` (step 3). Done: its three changes are small against the camera and paint errors.
5. The photo's sky behind the render with `bg_plate.py` for every blend, edge map and mask (step 3b).
6. Compare only renders lit this way (step 5); if the light can't be solved, say so and lean on depth.

## The steps (matching-reference-photos 4a2)
Shading is how you read form, so a render lit differently from the photo can't be compared in its shading: the same shape gets other highlights, other dark bands and other shadows. After its camera is solved, light each photo's render like the photo:
1. **Sun direction from shadows.** Find 3 or more cast shadows whose caster and shadow tip you can both mark: a strut's shadow on the ground, a part's shadow on the body, an edge's shadow on a panel.
   - With the solved camera and the model (plus a ground plane when the object stands on one), each pair gives a 3D ray from the shadow point back through the caster: that is the light direction.
   - Fit one direction (azimuth, elevation) to all pairs by least squares, and report the spread in degrees.
   - Check: render shadow-only masks for the fitted sun and overlay them on the photo. The shadow edges must land on the photo's shadow edges.
   - Confirm with a highlight: on a smooth curved part, the brightest point's normal is halfway between the light and the camera.
1b. **Sun from the shading** (no usable shadows, and as a check on step 1): `scripts/fit_light.py --scene <render>.jolt --photo <photo> --exr <render>_aligned.exr --out <dir>` (`--align` if your renders are warped onto the photo; `--help`). It renders the model matte under many suns, cast shadows included, fits one sun plus sky with one albedo per part, and prints `sun_light(az=, el=)`, the sun-to-sky ratio and the **spread**: how far apart the suns are that fit almost as well. Measured on renders with a known sun, paint and markings: 0–11° off with a spread of 1–9° when the sun lights the side the camera sees; 14° off with a 36° spread for a back-lit view. Write the sun and the spread in `DIFFS.md`. When it warns that the spread is wide, this photo does not pin the sun down: say so, don't read its shading differences as form, and lean on another photo or the depth images (matching-reference-photos depth.md). A sun-to-sky ratio of 0 means overcast: light with the sky alone. Its ratio t means `sun_light(lux=3415·t)` with `env("sky", ev=0, sun_el=-90)` (measured); for a sun of L lux, the sky is `ev = log2(L / (3415·t))`. Open its `sheet.png` (photo | fitted matte model | residual) before you use the sun.
   - Take the direction from it, not the light levels: on two test photos with the same true sun-to-sky ratio it printed 12 (the top of its grid) and 1.0, and one sun came out 16.5° off with a printed spread of 3°. Set the sky and the exposure with step 3.
   - Time: about 200 candidate renders; at 640×480 on a 4-core machine 202–215 s with `--jobs 1`, 183–192 s with `--jobs 2` (the default is half the cores), 282 s with `--jobs 4`. `--scale 0.5` took 90 s and `0.25` 48 s, but moved the answer by 3–10°: use them to try a setup, and run the direction you keep at full size.
2. **Sun or overcast.** Sharp shadow edges: a sun (`sun_light(az=, el=, angle=0.53)`) plus a sky. Soft or no shadows: an overcast or studio environment; then match where the shading darkens instead.
3. **Exposure, sky and ground bounce, in rounds.** A render with the fitted sun and a sky at `ev=0` leaves the side away from the sun near black: on a test object its shadow/sunlit ratio was 0.08 where the "photo" had 0.30.
   - Start the exposure from the meter: `incident("m", pos=<a point on the object>, facing="<the sun_light's name>")` prints `ev_hint`; put it in `render(ev=)`. (`facing=` takes `"camera"`, a direction or the *name* of a light.)
   - Add the ground under it: `plane(<size>) | mat(..., base=(a,a,a), rough=1) | move(0, 0, <ground height>) | camera_visible(false)`, starting from a dark albedo. An object in the air, with no ground in the photo, still gets the ground's bounce: put the plane at least 5 object lengths below it and at least 20 times as wide as it is far below. On a 4 m box's underside, planes 400 m wide 20 m below and 4000 m wide 200 m below gave the same 4.69 (sky alone 0.86); closer or narrower ones gave 2.97–4.32.
   - Then run `scripts/key_fill.py --photo <aligned photo> --render <render>.png --exr <render>.exr --scene <render>.jolt --out <dir>` (paint the render like the photo first). It finds the sunlit and shadow pixels of each part from a sun-only pass and prints three changes: `render(ev=)` (sunlit side to the photo's), `env(..., ev=)` (the sky step that matches the side-facing shadow) and a multiplier for the ground's albedo (half the step the shadow on faces turned down asks for, in log: the full step overshoots), then the next render's values. Apply them, re-render, run it again, until it prints `converged` (every ev change within 0.02 and the ground within 2 %: twice the spread of 5 render seeds at a converged state).
   - Measured from a start of sky `ev=0`, the metered exposure and ground albedo 0.05, against a "photo" made with sky `ev=5`, exposure −4.83 and ground 0.3: `converged` at the 12th render with sky 5.09, ground 0.29, exposure −4.83.
   - Its warnings: no faces turned down in view, so the sky step also carries the ground's bounce (a test converged at sky 6.02 for a true 4): set the ground from a photo that shows them. A part whose own asks (printed per part) are far from the rest has another paint, metal or glass than the render: fix its paint or `--exclude` it. Measurements: `key_fill.py --help`.
   - No usable sun (overcast, haze): leave `sun_light` out; it then sets the exposure and the ground only (`arch_overcast` test: converged at the 5th render).
   - When it says no part has both a sunlit and a shadow side in view, this photo can't set the fill: take it from another photo of the same light.
3b. **The background behind the comparison.** At the metered exposure the renderer's sky can be near black (it was `#00050f` at `ev=-4.83`), so dark undersides merge with it and every outline has another contrast than in the photo. Raising `env(..., bg_ev=)` lifts only the background seen directly (with `bloom=0`, object pixels more than 2 px from the edge stayed byte-identical at `bg_ev` 3, 5 and 7), but keeps the render's own sky colour and its edge pixels stay mixed with the old sky. For blends, edge maps and masks, render with `bloom=0` and put the photo's sky behind the render with `scripts/bg_plate.py --render r.png --exr r.exr --photo p_aligned.png [--photo-mask p_mask.png] --out r_plate.png`: on a test render its mean error at the anti-aliased edge pixels was 14.9 levels (raw 43.1, `bg_ev=5` 26.7) and 0 in the sky.
4. Check Jolteon's azimuth and elevation convention first: render a vertical pole on a plane and see where its shadow falls.
5. Compare (matching-reference-photos 4b, differences.md) only renders lit this way. If the lighting can't be solved (no usable shadows), say so in `DIFFS.md`, and lean on the depth images (matching-reference-photos depth.md), which don't depend on light.

## Dark frames and EXP_OK
A frame lit and exposed for the photo is often mostly dark background, and Jolteon's strict EXP_OK reads the whole frame: it fails when its median `Y_p50` is below 0.04 or more than 55 % of it is black, while the subject is exposed right (measured: subject median 0.56, frame `Y_p50=0.02`, black 54 %: FAIL). Don't change the exposure the meter and `key_fill.py` gave: raise only the background with `env(..., bg_ev=2)` and `bloom=0` (`Y_p50=0.09`, black 2.2 %, PASS, object pixels unchanged), or use `dark_field=true` and say so (it also relaxes NOISE_OK). Judge the subject itself from its Cryptomatte coverage. Details: rendering-with-jolteon, the EXP_OK row of its table.

## Done when
- Every compared photo has its lighting solved from its shadows or its shading with the spread written in `DIFFS.md`, or the reason it couldn't be.
- Exposure, sky and ground came from the meter and `key_fill.py` rounds, not from `fit_light.py`'s sun-to-sky ratio.
- Every blend, edge map and mask was made on a `bloom=0` render with the photo's sky behind it.

## Common mistakes
- Comparing shading under the renderer's default light: every shading difference is then the light's, not the form's.
- Taking the light levels from `fit_light.py`: take only the direction (its ratio came out 12 and 1.0 where the truth was 0.87).
- Trusting a sun whose spread is wide, or reading a back-lit photo's shading as form.
- Running `--scale 0.25` or `0.5` for the answer you keep: it moved the sun 3–10°.
- Lowering the exposure to pass EXP_OK on a dark frame: raise `bg_ev` instead.
