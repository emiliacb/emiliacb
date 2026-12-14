---
name: matching-reference-photos
description: Use when the 3D model is a specific real thing (a named aircraft, vehicle, ship, weapon, product model, building or person-made object with a model name) that must be recognisable as that exact one and not a generic look-alike; when the model "looks like a generic jet/car/phone"; when no reference photos were fetched; or before calling a replica done.
---

# Matching Reference Photos

## Overview
A replica is only as right as the photos it was checked against. Numbers from a data sheet catch size errors but miss shape: a nose that is too pointed, intakes in the wrong place, a fuselage with the wrong taper. Those only show when the model is **rendered from the same angle as a real photo and compared side by side**. Do this loop before lookdev, and again before finals.

**REQUIRED:** building-aaa-3d-assets (pipeline), rendering-with-jolteon (cameras), verifying-renders-before-delivery.

## 1. Get the photos (mandatory)
- At least **8 references**: side profile, front, rear, top (planform), underside, 3/4 front low, 3/4 rear high, and close-ups of each distinctive feature. A three-view drawing is the best single source for proportions.
- Use the exact variant the brief names; a sister model or a later version has different details. Write in `refs/SOURCES.md` what each photo shows and which variant it is.
- **Wikimedia Commons**: the API (`commons.wikimedia.org/w/api.php`, `prop=imageinfo&iiprop=url&iiurlwidth=1280` gives a thumbnail URL) and `upload.wikimedia.org`. Send a descriptive `User-Agent` (no personal data). Make one request at a time, ≥ 1 s apart.
  - "too many requests", HTTP 429 or `cirrussearch-too-busy-error` are temporary: wait minutes, not seconds, and retry.
  - `generator=categorymembers` on the object's category avoids the search backend when search is busy.
- Other sources: the Wikipedia article's `/api/rest_v1/page/media-list/<title>`, museum, manufacturer and air-force/navy pages, and three-view drawings.
- Save each image in `refs/` with its URL and licence in `refs/SOURCES.md`.
- **If no photo can be fetched after retrying for a while, stop and tell the user** and ask them for photos. Don't deliver a replica checked only against numbers as if it matched.

## 2. Feature list before modelling
From the photos, write `refs/FEATURES.md`: the features that make this object *this one* and not a look-alike. For each feature, give where it is, what shape it has and how big it is relative to a known length. Look at each photo for:
- the silhouette from each axis;
- section shapes at several stations (round, oval, flat-sided, a tapered box);
- where things start and end along the length;
- the bumps, fairings, antennas, probes and markings that show in more than one photo.

Each feature must be traceable to a photo.

## 3. Low-res sweep of the model
Render the GLB at ~480 px, 16 spp with even light, from a ring of views:
- 8 azimuths at a low and a high elevation;
- straight side, front, rear, top and bottom.

For straight views use a narrow lens from far away (`fov=5`, near-orthographic; Jolteon has no orthographic camera). Tile them into one sheet, view it next to the matching photos and list every difference you see.

## 4. Match specific photos
For each key photo (at least the side, the top or a three-view, and two 3/4 views), reproduce its camera:
1. Estimate the photo's lens: a telephoto shot (flat perspective, distant subject) needs a small `fov`; a close wide shot needs a large one.
2. Aim with `pos/target` and iterate until **3 or more landmarks** line up with the photo: tips, wheel centres, a canopy frame, a corner. Use the same aspect and crop as the photo.
3. Compare **side by side and as an overlay**. Open the result and crop the differences:
   ```bash
   python3 -c "from PIL import Image; a=Image.open('refs/side.jpg').convert('RGB'); b=Image.open('match/side.png').convert('RGB').resize(a.size); Image.blend(a,b,0.5).save('match/side_overlay.png')"
   ```
4. Once the landmarks used to place the camera line up, **every remaining difference is a geometry error**. Fix the model, not the camera: don't move the camera per feature to hide a mismatch.
5. Write each mismatch as a measurement, for example "nose tip 3 % of length ahead of the photo" or "intake lip 40 px lower", then fix it and re-render the same match.

## 5. Done when
- Every feature in `FEATURES.md` is present and passes in at least one matched photo.
- The overlays show no silhouette difference larger than ~2 % of the object's length.
- The README shows each match as photo | render | overlay, with the remaining differences listed honestly.

## Common Mistakes
- Checking only data-sheet numbers (length, span, angles): right size, wrong shape.
- Modelling from memory of "what this kind of object looks like": you get the generic one.
- Giving up on photos after one rate-limit error.
- Matching a sister model or a different version than the one asked for.
- Moving the camera until each part lines up on its own: the overlay then proves nothing.
- Comparing at a different lens: perspective changes proportions as much as a geometry error does.
