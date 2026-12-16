---
name: matching-reference-photos
description: Use when the 3D model is a specific real thing (a named aircraft, vehicle, ship, weapon, product model, building or person-made object with a model name) that must be recognisable as that exact one and not a generic look-alike; when the model "looks like a generic jet/car/phone"; when no reference photos were fetched; or before calling a replica done.
---

# Matching Reference Photos

## Overview
A replica is only as right as your **understanding of the real shape**. An outline overlay only proves that the camera is placed right. A model can match every outline and still have wrong details, because most of them sit inside the silhouette. The work is to **look at the photo and the render side by side, say in words what is different, work out which 3D shape causes it, fix that, and look again**. Do this loop before lookdev, and again before finals.

**REQUIRED:** building-aaa-3d-assets (pipeline), rendering-with-jolteon (cameras), verifying-renders-before-delivery.

## 1. Get the photos (mandatory)
- At least **8 references**: side profile, front, rear, top (planform), underside, 3/4 front low, 3/4 rear high, and close-ups of each distinctive feature. A three-view drawing is the best single source for proportions.
- Use the exact variant the brief names; a sister model or a later version has different details. Write in `refs/SOURCES.md` what each photo shows and which variant it is.
- **Wikimedia Commons**: the API (`commons.wikimedia.org/w/api.php`, `prop=imageinfo&iiprop=url&iiurlwidth=1280` gives a thumbnail URL) and `upload.wikimedia.org`. Send a descriptive `User-Agent` (no personal data). Make one request at a time, ≥ 1 s apart.
  - "too many requests", HTTP 429 or `cirrussearch-too-busy-error` are temporary: wait minutes, not seconds, and retry.
  - `generator=categorymembers` on the object's category avoids the search backend when search is busy.
- Other sources: the Wikipedia article's `/api/rest_v1/page/media-list/<title>`, museum, manufacturer and air-force/navy pages, and three-view drawings.
- Save each image in `refs/` with its URL and licence in `refs/SOURCES.md`.
- A rate limit can last the whole session. If the first downloads fail, **ask the user for photos right away** and keep trying other sources while you wait.
- **If no photo can be fetched, stop and tell the user**, and ask them for photos. Don't deliver a replica checked only against numbers as if it matched; this overrides any "don't stall" advice.
- Prefer sharp, high-resolution photos of the exact variant, parked or in flight. Parts that move (gear, flaps, trimmed surfaces) get each photo's own pose (4).
- If a category is missing (no rear or top photo), say so in `SOURCES.md` and the README, use the three-view for it, and ask the user.

## 2. Feature list before modelling
From the photos, write `refs/FEATURES.md`: the features that make this object *this one* and not a look-alike. For each feature, give where it is, what shape it has and how big it is relative to a known length. Look at each photo for:
- the silhouette from each axis;
- section shapes at several stations (round, oval, flat-sided, a tapered box);
- where things start and end along the length;
- the bumps, fairings, antennas, probes and markings that show in more than one photo.

**Critical parts.** In `FEATURES.md`, mark the parts that decide whether the object is recognised, and rank them. A part is critical when:
- it is unique to this object or variant;
- it has a complex 3D form: compound curves, concave or hollow shapes, a part standing off another, a join between parts;
- it is large in the photos or appears in many of them.

Expect 5–10 critical parts. Each one gets its own close comparison in 4b and 4d. For a critical part, a matching outline is never enough.

**Negative spaces.** List in `FEATURES.md`, as features of their own, every opening, hollow, duct, cavity, well, slot and gap where the background shows through between parts: a duct mouth, an exhaust, a wheel well, a magazine well, a trigger guard's opening, the gap between a handle and its body, a vent slot. For each: where its mouth lies and which way it faces, its outline, what shows through it (sky, inner walls, a part inside), how deep the photos let you see, and which photos show it. A negative space of a critical part is critical too, and so is one with a 3D form of its own (a duct that turns, a raked mouth). Each gets the comparison of 4f.

Each feature must be traceable to a photo. Include the **paint scheme and markings** of the exact airframe or unit: colours of every surface (underside too), numbers, insignia and where they sit. Don't invent markings.

## 3. Low-res sweep of the model
Render the GLB at ~480 px, 16 spp with even light, from a ring of views:
- 8 azimuths at a low and a high elevation;
- straight side, front, rear, top and bottom.

Frame each view tight: the object fills ≥ 70 % of the frame. A plane that fills a quarter of a thumbnail hides every shape error.

For straight views use a narrow lens from far away (near-orthographic; Jolteon has no orthographic camera). `fov=` is clamped silently at 5°: for narrower views (telephoto photos often need 2–4°) set `lens=` in mm, which is not clamped.

Pair every sweep view with the reference photo closest to that angle, side by side in one sheet. View it and list every difference. A view with no photo near it is a gap: look for one or ask the user.

## 4. Match specific photos
For each key photo (at least the side, the top or a three-view, and two 3/4 views), reproduce its camera:
1. Estimate the photo's lens and **fix it**: a telephoto shot (flat perspective, distant subject) needs a narrow lens, a close wide shot a wide one. Lens and distance trade off against each other, so solving for both at once drifts; free the lens only when the landmarks are well spread in depth, and keep it fixed in a near-flat view (profile, top).
2. **Solve the camera, don't iterate by hand.** Mark landmarks on the photo, spread in depth and more than the fit has unknowns: tips, wheel centres, a canopy frame, a corner. Project the same 3D points from the GLB and fit `pos/target` by least squares (Gauss–Newton or Levenberg–Marquardt in numpy). Hold 1–2 landmarks out as a check. Use the same aspect and crop as the photo.
   - Take each landmark's 3D position **from the GLB** (vertex or part bounds), not from a data sheet: the drawing's tip or corner is often not the model's.
   - Name each landmark so it is the same physical point in both: the point you mark in the photo must be the point you take from the GLB (an outer or an inner edge, a tip or a root). A mismatch gives a false residual.
   - Mark landmarks on the photo on enlarged crops.
   - Too few landmarks: add measured edges (below) to the fit, or use another photo.
   - Report the fit as RMS residual in px and in % of the object's length.
   - A pure profile or top view has only ~4 extreme points: add inner landmarks (canopy corners, wheel centres, a door corner, a panel corner).
   - Near-orthographic lenses allow a **mirrored or depth-inverted** solution that still matches the outline. Check that the solved camera is on the side the photo shows (which wing is nearer, which side the markings read on) and constrain the depth order of landmarks if needed.
   - **Name sides from the object:** port and starboard (left and right as seen from inside, facing forward), top and bottom. In a 3/4 view, work out from the nose direction which side the camera is on before you label anything, and recheck labels against markings that are only on one side.
   - Use landmarks off the centreline too (wing tips, tailplane tips, wheels, a port and a starboard point): with points on the centreline only, the yaw is free.
   - Check every solution for a mirror or depth flip automatically: project a port and a starboard landmark and a near and a far one, and require each to land on its own side and depth order in the photo.
   - Check every left/right label where symmetric parts overlap in the photo: the one that hides the other is the near one. Check the solved camera's height against the photo itself: which faces show (under or upper surfaces), and whether far parts sit above or below the near ones. A wrong label or a camera on the wrong side makes real model errors look like camera error.
   - After any change to the geometry, re-extract the landmark positions from the new GLB before you read residuals again.
   - Fit each photo with its own pose of moving parts (gear down or up, flaps, a flight attitude) or exclude those landmarks.
   - Jolteon's camera has no roll: render wider, then rotate and crop in post to match a tilted photo.
3. Check the camera with an outline overlay. If the landmarks used to place it line up, the camera is right, and **every remaining difference is a model error**. Fix the model, not the camera: don't move the camera per feature to hide a mismatch. An outline match says nothing about what is inside it. A threshold mask of the photo fails where light paint meets a light sky (IoU with the render's outline 0.22–0.76 on four photos, against 0.60–0.83 with the segmenter in `photo_mask.py`). Make the photo's mask with `scripts/photo_mask.py --photo p.png --exr r.exr --out p_mask.png`, which takes the render's outline as its prompt, and open its `p_mask_check.png` before you use the overlap. Give the mask to `quadrants.py` and `depth_compare.py` with `--photo-mask`. A blend of photo and render, on the other hand, shows inner features out of place: use it in the crops below. Tint the two layers so you can tell which is which: red where the photo is brighter, cyan where the render is brighter, grey where they agree. A dark object on a light sky therefore shows its photo-only parts cyan and its render-only parts red: check the sign once on a part you know.
   ```bash
   python3 -c "from PIL import Image; a=Image.open('refs/side.jpg').convert('L'); b=Image.open('match/side.png').convert('L').resize(a.size); Image.merge('RGB',(a,b,b)).save('match/side_overlay.png')"
   ```
4. **The EXR that goes with each aligned render.** Every script here that takes `--exr` (`photo_mask`, `part_masks`, `void_xray`, `fit_light`, `depth_compare`, `key_fill`, `bg_plate`, and `quadrants --photo-mask` through `photo_mask`) reads the part ids from the EXR's Cryptomatte channels and their names from its manifest. Give it the EXR exactly as Jolteon `--exr` wrote it, or, for a render you warped or cropped onto the photo, the EXR warped with `scripts/warp_exr.py --affine a,b,c,d,e,f --size W,H` (the same six numbers as your PNG warp). An EXR re-saved or resampled any other way (an image library, a bilinear warp, a compressed or half-float copy) loses or blends the ids, and the scripts stop with a message that says so. Render the void and body variants from one `.jolt` with only the import swapped.

## 4a. Alignment: gizmo and measured angles
Before any crop, make the model and the object in the photo **coincide as exactly as you can**, and measure how well they do, for every photo:
1. **Gizmo on both images.** Choose 2–3 anchor points on the object that are easy to find in the photo: a nose tip, a wing root, a wheel axle. At each anchor, compute the object's three body axes in 3D: forward, side, up, each 1 m or another known length.
   - Project the anchors and axes with the solved camera, using the same pinhole model as the renderer (vertical fov, aspect, `shift`).
   - Draw them on the **photo and on the render** in the same colours.
   - On the render, the gizmo must sit exactly on the model's anchor: that proves the projection matches the renderer. Check it in numbers against the renderer itself: put a small named sphere at each anchor, render with `--exr`, take each sphere's centroid from its Cryptomatte ID, and report its distance to your projection in px. A Cryptomatte ID names only the front-most part at each pixel and can give a far part seen next to a near one the near part's name: before blaming a part for a difference, check its ID against the depth. Don't check by reprojecting through the rendered depth with your own pinhole: that tests your code against itself.
   - On the photo, it must sit on the real anchor, and its axes must run along the real object's lines (centreline, a straight edge, a wheel axis).
2. **Measured angles.** Pick 2 or more straight edges that exist on the object and are visible in the photo: a wing leading edge, a fin leading edge, the fuselage centreline, a door sill.
   - Measure the edge to sub-pixel: sample ~20 intensity profiles across it, take each gradient peak, and fit a line robustly (median or RANSAC). End points clicked by hand are too coarse.
   - Edges may also go into the camera fit (they fix the roll). Then judge the camera on landmarks and edges that were **not** in the fit.
   - Project the same edge from the model.
   - Report, per edge, the photo angle, the model angle and the difference in degrees, printed on the image.
3. **Camera error.** Print on the gizmo image, per photo: each landmark's residual and each edge's angle difference, the held-out ones marked, and the gizmo on its anchors in both images. That error is how far the camera is off; it is not a pass or fail.
   - Make it as small as you can before comparing: more landmarks, the right lens, that photo's own pose of moving parts, lens distortion near the frame edges.
   - Check every label: draw each landmark's projected model point next to the point you marked on the photo. One or two residuals far larger than the rest mean those labels are swapped or on the wrong feature (two swapped wheel labels gave a false yaw for two rounds). Fix the labels before you trust the camera.
   - In 4b, a difference is a model error only when it is clearly larger than the camera error near it (the residuals of the landmarks around that part). A smaller one may be the camera's: don't fix the model for it.

   Work one photo at a time: take it through its camera and its crops before starting the next.
4. Put the gizmo images and the error table next to each comparison in `DIFFS.md` and in what you show the user.

## 4a2. Copy the photo's lighting
Shading is how you read form, so a render lit differently from the photo can't be compared in its shading: the same shape gets other highlights, other dark bands and other shadows. After its camera is solved, light each photo's render like the photo:
1. **Sun direction from shadows.** Find 3 or more cast shadows whose caster and shadow tip you can both mark: a strut's shadow on the ground, a part's shadow on the body, an edge's shadow on a panel.
   - With the solved camera and the model (plus a ground plane when the object stands on one), each pair gives a 3D ray from the shadow point back through the caster: that is the light direction.
   - Fit one direction (azimuth, elevation) to all pairs by least squares, and report the spread in degrees.
   - Check: render shadow-only masks for the fitted sun and overlay them on the photo. The shadow edges must land on the photo's shadow edges.
   - Confirm with a highlight: on a smooth curved part, the brightest point's normal is halfway between the light and the camera.
1b. **Sun from the shading** (no usable shadows, and as a check on step 1): `scripts/fit_light.py --scene <render>.jolt --photo <photo> --exr <render>_aligned.exr --out <dir>` (`--align` if your renders are warped onto the photo; `--help`). It renders the model matte under many suns, cast shadows included, fits one sun plus sky with one albedo per part, and prints `sun_light(az=, el=)`, the sun-to-sky ratio and the **spread**: how far apart the suns are that fit almost as well. Measured on renders with a known sun, paint and markings: 0–11° off with a spread of 1–9° when the sun lights the side the camera sees; 14° off with a 36° spread for a back-lit view. Write the sun and the spread in `DIFFS.md`. When it warns that the spread is wide, this photo does not pin the sun down: say so, don't read its shading differences as form, and lean on another photo or the depth images (4d). A sun-to-sky ratio of 0 means overcast: light with the sky alone. Open its `sheet.png` (photo | fitted matte model | residual) before you use the sun.
   - Take the direction from it, not the light levels: on two test photos with the same true sun-to-sky ratio it printed 12 (the top of its grid) and 1.0, and one sun came out 16.5° off with a printed spread of 3°. Set the sky and the exposure with step 3.
   - Time: about 200 candidate renders; at 640×480 on a 4-core machine 202–215 s with `--jobs 1`, 183–192 s with `--jobs 2` (the default is half the cores), 282 s with `--jobs 4`. `--scale 0.5` took 90 s and `0.25` 48 s, but moved the answer by 3–10°: use them to try a setup, and run the direction you keep at full size.
2. **Sun or overcast.** Sharp shadow edges: a sun (`sun_light(az=, el=, angle=0.53)`) plus a sky. Soft or no shadows: an overcast or studio environment; then match where the shading darkens instead.
3. **Exposure, sky and ground bounce, in rounds.** A render with the fitted sun and a sky at `ev=0` leaves the side away from the sun near black: on a test object its shadow/sunlit ratio was 0.08 where the "photo" had 0.30.
   - Start the exposure from the meter: `incident("m", pos=<a point on the object>, facing="<the sun_light's name>")` prints `ev_hint`; put it in `render(ev=)`. (`facing=` takes `"camera"`, a direction or the *name* of a light.)
   - If the object stood on the ground, add the ground under it: `plane(<size>) | mat(..., base=(a,a,a), rough=1) | move(0, 0, <ground height>) | camera_visible(false)`, starting from a dark albedo.
   - Then run `scripts/key_fill.py --photo <aligned photo> --render <render>.png --exr <render>.exr --scene <render>.jolt --out <dir>` (paint the render like the photo first). It finds the sunlit and shadow pixels of each part from a sun-only pass and prints three changes: `render(ev=)` (sunlit side to the photo's), `env(..., ev=)` (half of the sky step that would match the side-facing shadow, as the full step overshoots), and a multiplier for the ground's albedo (from the shadow on faces turned down). Apply all three, re-render, run it again; stop when the changes are small against the camera and paint errors.
   - Measured from a start of sky `ev=0`, the metered exposure and ground albedo 0.05, against a "photo" made with sky `ev=5`, exposure −4.83 and ground 0.3: after 10 renders sky 4.71, ground 0.27, exposure −4.73. Without a ground in either, 6 renders reached sky 4.71–4.88 and exposure −4.54 to −4.74 (the first with the true sun, the second with a sun 16° off).
   - When it says no part has both a sunlit and a shadow side in view, this photo can't set the fill: take it from another photo of the same light.
3b. **The background behind the comparison.** At the metered exposure the renderer's sky can be near black (it was `#00050f` at `ev=-4.83`), so dark undersides merge with it and every outline has another contrast than in the photo. Raising `env(..., bg_ev=)` lifts only the background seen directly (with `bloom=0`, object pixels more than 2 px from the edge stayed byte-identical at `bg_ev` 3, 5 and 7), but keeps the render's own sky colour and its edge pixels stay mixed with the old sky. For blends, edge maps and masks, render with `bloom=0` and put the photo's sky behind the render with `scripts/bg_plate.py --render r.png --exr r.exr --photo p_aligned.png [--photo-mask p_mask.png] --out r_plate.png`: on a test render its mean error at the anti-aliased edge pixels was 14.9 levels (raw 43.1, `bg_ev=5` 26.7) and 0 in the sky.
4. Check Jolteon's azimuth and elevation convention first: render a vertical pole on a plane and see where its shadow falls.
5. Compare in 4b only renders lit this way. If the lighting can't be solved (no usable shadows), say so in `DIFFS.md`, and lean on the depth images (4d), which don't depend on light.

## 4b. Understand each difference (the actual work)
For each matched photo, and for each feature in `FEATURES.md` (from **at least two photos at different angles**), put photo | render side by side. Crop the feature at full resolution from both, from the same solved camera. **Open the crops and look.** Then fill one row of `refs/DIFFS.md` per difference:

| Feature, photo | What the photo shows | What the render shows | 3D cause | Fix | Re-checked |
|---|---|---|---|---|---|

Above it, a table of the solved cameras: photo, variant, landmarks used, fit and held-out RMS. A row that relies on a weak camera says so.

- **What the photo shows**, in words. Describe the shape, not the outline:
  - where it starts and ends;
  - the section: round, oval, flat-sided, square, a channel;
  - how far it stands off what is behind it, and how deep any hollow goes;
  - which edges are sharp and which are blended;
  - where the light falls.
- **Read the shading as shape:**
  - a highlight line shows the curvature;
  - a dark band shows a cavity or an overhang;
  - a shadow cast on the body shows how far a part stands off;
  - a panel line shows an edge.
- **3D cause:** the geometry that would produce what the photo shows. For example, for a kettle: "the spout is a separate tapered tube joined to the body by a fillet, its tip is cut at 30° and flared, the inside goes dark within 2 cm". A cause is never "the outline is off".
- **Fix** the generator, re-render the **same** crops, and look again. A row is closed only when the crops look alike, and you say so in the "Re-checked" column.
- **A number never closes what you can see.** If the crops show a different form (another section, curvature, thickness or depth), a matching point, a small residual or a triangulated position does not close the row: where a part is and what shape it has are separate checks. Close it only when the crops and the depth images look alike.
- **Fix in the same round what you can see.** Every difference clearly larger than the camera error is yours to fix now, starting with the critical parts: don't stop at listing it, and don't wait for a perfect photo or for the user. Work through the rows until the crops look alike or you can't tell what the 3D shape is; only then leave a row open, and say why. The reason is a change you tried: you edited the part, re-rendered, and the before and after crops show that it makes another photo worse. "Another view constrains it" or "not moved this round" without that trial is not a reason. A row you left open in one round is the first thing you change in the next. Report what you changed, with before and after crops, not only what you saw.
- Render the crops with the **path tracer** at enough samples to read glass and dark cavities. A fast or raster engine lights cavities and darkens glass, and the comparison lies.
- Project each crop box through the solved camera **with occlusion** (depth test against the model): don't crop a feature that is hidden behind another in that photo.
- Above 4096 px Jolteon clamps the resolution silently: for a 2× telephoto crop, render the window with `shift=` and a narrower lens instead of a bigger frame.
- When a photo is ambiguous, use another angle of the same feature. If no photo settles it, write it down and ask the user.
- **Shading differs where the outline matches: is it the form or the light?** Measured on a test pair with the same front outline (IoU 0.993) and different sections, a round "photo" and an oval model (depth 0.55 of the width), lit alike: the shading line sat 22 px apart (its 90→10 % fall 76 px wide in the photo, 116 in the render). What settled it, in order of what to try:
  1. **A second camera** on the same part, 30° or more away: there the outlines differed (IoU 0.73). Do this first.
  2. **The model relit under the light fitted to this photo** (4a2, with the exposure and sky of step 3), in matte grey: if the shading line still sits elsewhere, the light does not explain it. Here `fit_light.py` explained the wrong model almost as well as the right one (R2 0.98 against 1.00, its sun 19° off), but the model relit with that sun put the shading line 46 px from the photo's: the fit's R2 does not settle it, the relit render does.
  3. **A profile across the shading line**: where it falls from lit to dark, and over how many px. A trace along the line (`--trace`) gives its angle only, and the two lines here ran the same way.
  4. Monocular depth did not see it: with the small estimator `depth_estimate.py` lists (the default was not tried) the depth difference was significant on 0.2 % of the object (true difference in depth at the centre about 0.36 m). Don't let a quiet depth map close such a row.
  If none of them settles it, the row stays open with the images of each.

## 4d. Depth renders: read the form, not the silhouette
A beauty render and an outline both hide form: a flat panel and a curved one can render alike, and a shallow recess can look deep. For every critical part, render its form explicitly:
- **Depth**: Jolteon's `--exr out.exr` writes a linear OpenEXR with a `Z` channel (float32) and Cryptomatte IDs. It is uncompressed scanline, so a short numpy reader is enough (no OpenEXR library).
- From the depth, make three images per part, from the solved camera of each photo **and** from 2–3 close views chosen to show its form: looking into it, along it, and across it.
  - **Shaded relief**: normals from the depth gradients, lit from a raking light. This shows curvature, recesses and steps without materials.
  - **Normal map**: normals as colour. It shows where a surface turns, and whether an edge is sharp or blended.
  - **Iso-depth contours**: lines every few cm of depth over the render. They show sections: how deep a hollow goes, how far a part stands off, how a surface bulges.
- Put each part's depth images next to the photo crop of the same part, and describe in `DIFFS.md` the form the photo shows (from its shading, shadows and highlights) against the form the depth images show.
- Also make depth images for the views in the sweep where the part is seen, so you check the part from every side, not only from the photo angles.
- A critical part is closed only when its form matches in the depth images **and** its photo crops look alike.

**Depth of the photo (estimated).** The steps above give the model's depth, not the photo's. `scripts/depth_compare.py` estimates both with the same monocular-depth model, so the form can be compared side by side:
- A remote backend, paid per call, is more accurate (on renders with known depth its depth error was about a third of the local one, 1.4 % against 4.1 % of the range): see "Remote backend" at the top of `scripts/depth_estimate.py`. Use it to confirm a difference the local estimate shows; keep the local one for every round.
- Inputs: an aligned photo (4a), the render from its solved camera with the photo's lighting (4a2) and the same paint and markings, and that render's `--exr`. All three must be pixel-aligned and the same size. With `--photo-mask` (4, step 3), sky or ground under the model's outline is left out of the fit and shown as an outline difference, not as depth.
- Run it once per critical part, with `--box` around the part. It picks how to frame the estimate (whole frame, window with context, or window alone) by testing each on the render against its true depth, and uses the same framing for the photo.
- Prepare the photo only as the alignment needs (crop, roll, size to match the render). Don't upscale, sharpen, denoise, recolour or mirror it for the estimator: measured, none of that helps and several make it worse (table in `scripts/depth_estimate.py`).
- It fits both estimates to the render's true Z. It then measures the **error floor** (the estimate of the render against the true Z of the render) and maps only the photo-vs-render differences above that floor.
- Output: `sheet.png` (relief and contours for photo, render and true Z), `diff.png` (red: the real surface is closer to the camera than the model; blue: farther) and `report.json`.
- Setup and the model in use: see the top of `scripts/depth_estimate.py`. That file is the only place the model is named.
- What it can't see: details smaller than the floor (usually 2–5 % of the part's depth range), glass, polished metal, thin parts against the sky. Paint and lettering can show up as relief: that is why the render needs the same markings. Flat side views are the weakest.
- A difference found only here is a lead, not a fix: confirm it in the photo's shading or in another photo before changing the model.
- Inside a dark hollow it sees a flat patch (4f): don't read a duct's or a well's depth from it.

## 4f. Negative spaces: compare the void, in 2D and in 3D
An opening is the outline of a 3D shape: how deep it goes, how its mouth is raked, how its walls run. Its outline in one photo fixes none of that. Compare the void itself.

**Model each void as a named solid.** In the generator, keep every cutter of a negative space and give it the inside faces' material, put on the body before the cut (modeling-with-sculta: mat before cut). Keep the volume the cut removes as its own closed solid, `void_<name>` = cutter intersected with the uncut body, and export it in two comparison variants: body plus voids (each void fills its hole), and voids only. The voids overlap the body, so these variants are for comparison renders, never the delivered model. For a gap between two parts, the void is the space they leave: a solid spanning the gap with both parts cut out of it (`void_gap = <bridge> | cut(part_a) | cut(part_b)`).
```
_duct = <cutter> | mat("duct_inside", color=(...))
body = _skin | mat("paint", color=(...)) | cut(_duct)
void_duct = _duct | intersect(_skin)        # --voids / --voids-only variants only
```

**2D, from every aligned photo.**
1. Render the body-plus-voids variant from each photo's solved camera with `--exr` (a few spp: only the IDs are read), and run `scripts/part_masks.py --parts void_<name>` on each photo. Warp the EXR onto the photo only with `scripts/warp_exr.py`: a bilinear warp blends the IDs. Without voids in the GLB, `scripts/split_by_material.py` gives the inside faces their own ID (`body__duct_inside`); it gave the same outline as the void on three views of a duct mouth with nothing inside it, but a part inside an opening (a wheel in its well, a fan) breaks it up, while the void keeps the whole outline.
2. Open each `crop_<void>.png` and read the area ratio and the four edges in every view. Measured on rendered test "photos" of a duct mouth with a known outline: the segmenter follows the dark patch, not the rim, so with a correct model it gave IoU 0.61–0.88 and area ratio 0.92–0.98 over three views, edges off by up to 7 px. A mouth 12 % narrower and 15° less raked gave area ratios 1.19, 1.03 and 1.74 in the same views (true 1.26, 1.16, 1.75), while one view's IoU only went from 0.88 to 0.86. These ranges are one test object's, the size of the method's own error on an opening: they are no pass mark, and the segmenter's edge error (up to 7 px there) can exceed the camera error. An opening is matched when the red and cyan outlines agree in every view's crop and its rim traces agree; the numbers say which views to look at first. One view that matches proves nothing: the same void must give the right opening from every camera at once.
3. Trace the rim lines (`quadrants.py --trace`, 4e step 3) where the lip shows as an edge: the mouth's front edge in a side photo traced −64.8° against −77.3° on the model with the rake 15° off, and identical on a correct model.

**3D.**
1. **X-ray**: render the voids-only variant from the same `.jolt` (import swapped) and run `scripts/void_xray.py --render r.png --exr r.exr --void-png v.png --void-exr v.exr --out xray.png`. It shows each void solid where it shows through its opening and where it runs on hidden inside the body, next to the void alone. Render both at the same size (a voids-only render at half size is scaled to the body's when the aspect matches, and the opening then measured 2040 px against 2052). Keep each void inside the uncut body (`intersect(_skin)` above): a cutter left running 0.15 m out of the front face added its outside part to the opening (2052 → 3112 px). Make one per photo camera and per straight view of the sweep (front, side, top), for yourself and for the reviewer.
2. **Dimensions and sections**: `scripts/sections.py model_voids.glb --out sec/` writes, per void, its depth along the axis, width, height, the thinnest wall between it and the outside (lip thickness at the mouth), the mouth's rake and length in the side section, cross-sections at stations and the side and plan sections. On test bodies it gave the rake to 0.1° (25.0 and 9.9 for 25 and 10) and the walls to 3 mm (0.073 and 0.081 for 0.070 and 0.080). Put each dimension in `DIFFS.md` with its source: the photo and method that gives the real value (a trace angle, an outline edge, a three-view), or "assumed" where no photo shows it (a duct's inside past where the light reaches).
3. Monocular depth does not see into a dark hollow. Measured looking into the test duct: true depth over the opening spread 1.39 m, the estimate 0.12 m; a 2.8 m duct and a 0.55 m pocket differed by 0.74 m in true depth and 0.10 m in the estimate, the same as its error on the skin around it (0.095 m).

**Flow plausibility (objects that move through air or water: aircraft, missiles, ships, vehicles with ducts).** Photos can't show a duct's inside, so check the model's own: `sections.py model_voids.glb --out sec/ --flow` (`--axis`: the flow axis, x by default) finds steps in the area distribution of the outer body and of each duct (one void per passage, from its mouth to its end; read behind the mouth), narrowings (pinch) and stations where a duct stops and starts again (gap), and plots `area.png`. Measured on two test bodies with ducts, 5 correct and 8 wrong variants: steps of 1.4–14 % of the largest area, pinches of 20 % and 50 % of a duct's area and a duct in two pieces were all flagged; the 4 smooth correct variants gave no flag; square-edged fins on the fifth were flagged (1.3–1.5 %). Areas are exact (from each part's section polygon); keep `--res` at its default 512 or more: on a test body 6 m wide, the old raster areas at res 256 gave false jumps of 9.4 % across a thin wing and 1.1 % in a smooth duct, and with exact areas res 256 still gave one false 1.1 % jump where a trailing edge got thinner than a pixel (about 15 s per GLB at 512). A flag is a real step in the model, which may be right: check it in the photos and the object's drawings. Fix or justify every flag in `DIFFS.md`. The check reads the model only; it never shows that the model matches the photos.

## 4e. Compare with all seven methods, in rounds
Each method sees different errors, and each one alone lets you fool yourself. Every round runs **all seven**, on every aligned photo, none skipped. In `DIFFS.md`, each round has a table: photo × method, each cell the output file. A round with an empty cell is not a round: run the missing method before fixing anything.
1. **Blind description.** Before you look at the render, write what the photo shows for each critical part (4b, "What the photo shows").
2. **Part crops**, photo | render, path-traced (4b), and the void checks of 4f for every negative space. First run `scripts/part_masks.py --photo p.png --exr r.exr --out parts/`: it segments each render part (Cryptomatte) in the photo and ranks the parts by how far the two masks' centres sit apart. Crop the top rows first, and open `parts_sheet.png`. It finds loose parts with an edge of their own (a part that really sat elsewhere: offset 2.7 % against a camera error of 0.53 %). It says nothing on surfaces that run on into the body (the segmenter doesn't stop at the root) or on parts split by paint (the mask stops at the paint line). A part behind glass gets no mask, as the glass owns its pixels in the EXR: render the EXR for `part_masks` with the glass `| camera_visible(false)`. On a test render a part behind a transparent cover then got a mask with IoU 0.74, area ratio 1.28, side edges 12 and 8 px off: compare its position, not its outline.
3. **Quadrants.** `scripts/quadrants.py` cuts the photo and the render into a grid and writes one sheet per cell: photo, render, blend, edge maps, and the two **line-direction** panels (every edge, highlight and shadow line coloured by which way it runs on screen). Read every cell, in order, and write a note for each in its `index.json`, including "nothing differs" and what you checked. Split any cell whose difference you can't read at that size (`--cell`).
   **Required step, every cell:** follow each line in the photo's direction panel from where it starts to where it fades, and find the same line in the render's panel. Start with the faint lines inside the outline (creases, highlight bands, shadow edges): the outlines are already checked by the masks, and the faint lines are the ones that get skipped. Pass the photo's camera error (`--cam-err`, 4a step 3): the sheet's **unmatched-lines** panel then pairs the lines itself and paints red every photo line with no render line running the same way within that error, cyan the reverse. Don't pair lines by eye: a nearby line that happens to agree is not the same line. Give it `--exr` too, so only lines on the object are paired, and `--photo-mask`: with the render's outline alone, the 6–16 % of the photo's object that lay more than 5 px outside it lost its lines. Every red or cyan stretch that follows a line goes into the cell's notes as a form difference, unless it is paint or markings you can see as colour in the photo, or glass. "Only shading", "a highlight", "specular" or "a crease in the shading" is not a reason: with the lighting matched (4a2), a shading line that one image has and the other lacks comes from the form, so the surface there differs. Write down every line whose colour differs on any stretch, with the cell and the stretch: there the line runs another way, so the surface under it has another form, even where the two lines start at the same point and the outline matches. Each such line is a row of `DIFFS.md`. Then **trace it**: `quadrants.py --trace "x,y,heading"` (full-size photo pixels, the point where the line starts, the way it runs) follows the line in both images and prints each one's angle, bow and length, with a `trace_*.png` that draws both traces on both images. Write the two angles and bows in the row. The row closes only when the traced lines agree (the script stops printing DIFFERS), and you trace it again after every fix to the part. How to trace so the numbers hold:
   - Trace on renders made with the same spp, light and materials as the compared render: a fin edge traced 22.0° at 128 spp and 8.5° at 32 spp. Give glass the look it has in the photo (dark, or reflecting), or the trace follows a frame under clear glass instead of the glass edge.
   - Start away from where two lines meet, and keep `--trace-len` short of the next junction: a strut brace traced at 30 px ran into the leg and differed; at 15 px it agreed.
   - The start must lie within about 3 px of the line in each image. Where the camera error puts the render's line farther off, give its start too (`"x,y,heading,rx,ry"`).
   - Open each `trace_*.png`: if a trace followed another edge, move the start.
   - Faint and soft lines: each trace is tried at 1, 2, 4 and 8 px of smoothing, and the least that follows the line clearly above the image's own noise is kept (printed as `smoothed photo/render px`). Measured on test images with 1.5 levels of noise: lines of 2–12 levels, sharp or spread over up to 35 px, were found at the right angle (within 3°) in 164 of 192 traces, against 29 before; the misses were mostly lines of 2–8 levels spread over 18–35 px: there, trace at another start too and compare. A rendered cylinder's terminator with the fill raised until it was 17 levels across, which the old trace lost (66° for 90°), traced 89.9°. Two 4-level lines 3–6 px apart kept to the right one in 8 of 10 traces. When the two images were smoothed differently, a bow of 1–2 px is smoothing, not form.
   - The camera error of 4a step 3 bounds where a line is; a trace measures which way it runs. A traced line that DIFFERS is a form difference to fix even when its position is within the camera error.
4. **Blend and edges**: the red/cyan blend and the edge panel of each cell. Lines that run apart are forms that differ.
5. **Drawing.** `scripts/draw_overlay.py` (Clipen). **Extents first.** On the whole photo, not a crop, draw one closed outline around each large surface or region (a side wall, a fairing, a deck, a raised or sunken area, a panel), from where it begins to where it ends. Follow each of its boundaries (upper and lower, or front and back) on its own: where one fades out or runs into the object's outline or another line, the surface goes on, so follow the other one. The surface ends where its boundaries meet again, or at the end of the object. Draw the same surfaces on the render without copying, and lay the two over each other (`--pair`). In `DIFFS.md`, write per surface, for the photo and the render: each boundary from where to where (px), where they meet (its end), and its height at start, middle and end. A surface that begins, grows or ends elsewhere in the render is a row of its own, however well the features inside it match. Then draw the form lines of each critical part on the photo first: outlines, edges, section lines, where shading turns and where shadows start, and every line that runs across the surface (a crease, a highlight band, a shadow edge) for as far as it can be followed. Then draw the same lines on the render without copying the first drawing, and lay the two drawings over each other (`--pair`). Where red and cyan part, the shapes differ. **Redraw the render's drawing on the current render every round**, after every model change and before every review: an old drawing on a new render shows differences that are gone and hides new ones (on a test, moving one part 0.1 m put a stale drawn edge 18 px off the current render's edge). Each drawing records the pixels it was drawn on, and `--pair` refuses one drawn on other pixels; redraw the photo's drawing too when the photo's alignment changed.
6. **Depth** of the model and of the photo (4d).
7. **Adversarial review.** Re-render every image from the current model first, rebuild every sheet assembled from renders and redraw every render drawing (method 5) on the new renders: never send images or drawings of an earlier state. Give `reviewer.md` and the images only (crops, cell sheets, drawings, depth) to a **fresh** reviewer each round. The sheets use different colour keys (silhouette, blend, depth): every sheet you make yourself must print its key in the image, as the scripts' sheets do. Never tell it what you found or fixed. Give each reviewer one photo's images, with a fresh reviewer per photo: one reviewer given 120 images lost its notes on the first 30 before it wrote its tables. If a reviewer says it lost images, split them again. Answer every row of its tables in `DIFFS.md`: fixed, with before and after crops, or why not, shown with an image. A number is never an answer.

Read sizes and positions as pixel coordinates in the aligned full-size image, never by eye from a zoom: a zoom has its own scale.

A row of `DIFFS.md` closes only when every method that can see that part agrees. Any method that shows a difference reopens it.

**Rounds.** Each round, in this order:
1. The rows left open last round, first: fix each one, or show the change you tried, with before and after crops that show it makes another photo worse (4b, "Fix in the same round").
2. Every row of the last review's tables, answered in `DIFFS.md` as 7 says. Where a row disagrees with your measurement or with an earlier review, measure it in the aligned full-size image (pixel coordinates, never a zoom) and answer with that measurement and its image. Neither note decides it.
   **Many rows (hundreds over several reviewers and photos): group them into topics, never drop one.** Give every row an id (reviewer, photo, table, row number). Sort the rows by part, then by the kind of difference (position, size, outline, section or curvature, a line's direction, a missing or extra feature, paint), and make one topic of each part and kind: rows from different photos and reviewers that describe the same thing go together. Keep a table of every row id and its topic, and check that its count equals the number of rows given. Work and answer per topic, with its crops, then copy the topic's answer to each of its rows, saying which of them it settles and which it doesn't. A topic is closed only when every row in it is answered; a row that the topic's fix doesn't settle becomes a topic of its own.
3. All seven methods on every aligned photo, from the current model. Trace every line of differing direction on a critical part (`--trace`), write its two angles and bows in its row, and trace it again after each fix.
4. Fix every difference larger than the camera error, re-render, and run the methods again on what you changed. Build quick trials in their own folder, never over the comparison builds a running pipeline reads. Before trying a change, check `DIFFS.md` for the same change tried and reverted in an earlier round.
5. A fresh reviewer (7).

Keep going round after round. Stop only when, two rounds in a row, the reviewer finds no form difference in the critical parts that you haven't fixed or shown to be the camera's. Write each round's changes and the reviewer's top-5 in `DIFFS.md`.

**Two different stops.** Each one has its own first line:

| You stop because | Your report starts with | It holds | What comes back |
|---|---|---|---|
| A round of 4e is over and you can't start a reviewer yourself | `REVIEW NEEDED` | the image files for `reviewer.md`, one list per photo | the reviewer's tables: answer them (step 2 above) and start the next round |
| The rounds are over: two reviews in a row found no unfixed form difference in the critical parts | `USER CHECK` | everything 4c lists | the user's feedback (4c), then finals |

A `REVIEW NEEDED` report is the end of a round: it holds only the review images, and the next round follows it.

## 4c. Show the user before finals
When the rounds of 4e are over, send the sweep sheet, the photo matches, the feature crops, the cell notes, the drawings and `DIFFS.md` to the user, with the differences you still see, and **wait for feedback** before final renders. The user sees errors that the numbers hide. If you are a subagent, return a report that starts with `USER CHECK` and holds those paths: returning it **is** the wait, so stop there.

## When references disagree
- **Different airframes of the same variant** (other serial numbers, stores, probes, paint): write in `SOURCES.md` which one each photo shows, and model the one you are asked for. Give each photo's comparison build that airframe's own stores, probes and paint behind a flag, so they are not counted as form differences, and say in each `DIFFS.md` row which photo it comes from.
- **Sister variants** (another country's version, a later upgrade, a museum airframe): use them for shapes they share, never for the parts that differ (tanks, antennas, paint). Mark every photo with its variant in `SOURCES.md` and say in `DIFFS.md` which rows rely on a sister variant.
- If only sister-variant photos are available, compare only the shared shapes, leave the exact-variant rows open, and tell the user which photos of the exact variant would close them.
**Two well-solved photos disagree about one shape** (both cameras have small residuals, but one photo's crops say the part is one shape and the other's another). Work through these in order, and write each step's result in that row of `DIFFS.md`:
1. Check both cameras' labels again (4a step 3) and that neither solution is mirrored or depth-flipped: one wrong label makes a good-looking camera lie about one part.
2. Check what each photo shows: which airframe or unit (serial, stores, probes, paint), which variant, which pose of the moving parts, and whether the part sits near the frame edge where lens distortion bends it.
3. Look for another shape parameter, not the one you were tuning, that explains both photos: a section's height instead of the part's length, a camber, twist or rake instead of a position, a fillet instead of an offset. Try it, re-render both photos' crops, and compare.
4. Keep a change only if both photos' crops get closer. A change that fixes one photo and makes the other worse is reverted, with its before and after crops of both in the row.
5. If nothing explains both, leave the row open with both photos' crops, both cameras' residuals near the part, what each photo shows (step 2) and the parameters you tried, and ask the user which photo to trust.

Photos of the exact variant beat drawings: three-views are often redrawn, low-resolution and inconsistent between their own views. Where they disagree, measure both, choose one and write the choice and the size of the difference in the README.

## 5. Done when
- Every critical part has its close comparison and its depth images (4d), with the form described in `DIFFS.md`.
- Every round's photo × method table in `DIFFS.md` is full (all seven methods, every aligned photo), every quadrant cell lists its lines of differing direction, every such line on a critical part is traced (`--trace`) and agrees, and the last two reviewer rounds found no unfixed form difference in the critical parts.
- Every negative space in `FEATURES.md` has its void solid, its opening compared from every aligned photo, its x-ray and sections, each dimension with its source, and, for an object that moves through air or water, every `--flow` flag fixed or justified (4f).
- Every compared photo has its lighting solved from its shadows or its shading (4a2) with the spread written down, or the reason it couldn't be.
- Every feature in `FEATURES.md` has been compared photo | render from at least two angles, and every row of `DIFFS.md` is closed or listed as remaining.
- Every view of the sweep has a photo next to it, or the gap is written down.
- The user has seen the matches and `DIFFS.md`, and their feedback is addressed.
- Every compared photo shows its gizmo and its camera error (4a), and every model fix is larger than that error.
- The README shows the matches photo | render, the feature crops, and the remaining differences, listed honestly.

## Common Mistakes
- Checking only data-sheet numbers (length, span, angles): right size, wrong shape.
- Modelling from memory of "what this kind of object looks like": you get the generic one.
- Giving up on photos after one rate-limit error.
- Matching a sister model or a different version than the one asked for.
- Invented paint or markings, or a light underside when the photos show it dark.
- Moving the camera until each part lines up on its own: the overlay then proves nothing.
- Comparing only silhouettes or outline overlays: they check the camera, not the shape.
- Explaining away a difference the crops show with a measurement of where one point is.
- Reviewing your own work and finding it good: use the fresh reviewer, and answer it with images.
- Comparing crops from a camera that is a few percent off: every difference you then see is the camera's, not the model's.
- Listing a difference as a number ("40 px lower") without saying what the real shape is and what geometry makes it.
- Fixing a difference and not re-rendering the same crop to look again.
- A sweep of tiny thumbnails with no photos next to them.
- Comparing at a different lens: perspective changes proportions as much as a geometry error does.
- Cutting a hollow and throwing the cutter away: the void then can't be rendered, measured or compared on its own.
- Judging an opening by its outline in one photo, or by its IoU: a wrong mouth matched one view (IoU 0.86) and missed another (area 1.74).
- Comparing each feature in its own crop and never following a large surface to its end. On a test body whose side fairing ran to the far end, model a short pod: 5 of 5 reviewers given crops, cells and traces listed the pod, the mouth and the lip, and none said where the surface ended; asked to state its end, they read "blends in" where it went on; asked to follow each boundary until the boundaries meet, 5 of 5 found it running to the end.
