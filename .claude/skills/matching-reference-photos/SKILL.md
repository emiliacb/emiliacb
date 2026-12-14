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
- A rate limit can last the whole session. If the first downloads fail, **ask the user for photos right away** and keep trying other sources while you wait.
- **If no photo can be fetched, stop and tell the user**, and ask them for photos. Don't deliver a replica checked only against numbers as if it matched; this overrides any "don't stall" advice.
- If a category is missing (no rear or top photo), say so in `SOURCES.md` and the README, use the three-view for it, and ask the user.

## 2. Feature list before modelling
From the photos, write `refs/FEATURES.md`: the features that make this object *this one* and not a look-alike. For each feature, give where it is, what shape it has and how big it is relative to a known length. Look at each photo for:
- the silhouette from each axis;
- section shapes at several stations (round, oval, flat-sided, a tapered box);
- where things start and end along the length;
- the bumps, fairings, antennas, probes and markings that show in more than one photo.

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
1. Estimate the photo's lens and **fix it**: a telephoto shot (flat perspective, distant subject) needs a narrow lens, a close wide shot a wide one. Lens and distance trade off against each other, so solving for both at once drifts.
2. **Solve the camera, don't iterate by hand.** Mark **6 or more landmarks** on the photo, spread in depth: tips, wheel centres, a canopy frame, a corner. Project the same 3D points from the GLB and fit `pos/target` by least squares (Gauss–Newton or Levenberg–Marquardt in numpy). Hold 1–2 landmarks out as a check. Use the same aspect and crop as the photo.
   - Report the fit as RMS residual in px and in % of the object's length.
   - Jolteon's camera has no roll: render wider, then rotate and crop in post to match a tilted photo.
3. Compare **side by side and as an overlay**. Open the result and crop the differences:
   ```bash
   python3 -c "from PIL import Image; a=Image.open('refs/side.jpg').convert('RGB'); b=Image.open('match/side.png').convert('RGB').resize(a.size); Image.blend(a,b,0.5).save('match/side_overlay.png')"
   ```
4. Once the landmarks used to place the camera line up, **every remaining difference is a geometry error**. Fix the model, not the camera: don't move the camera per feature to hide a mismatch.
5. Write each mismatch as a measurement, for example "nose tip 3 % of length ahead of the photo" or "intake lip 40 px lower", then fix it and re-render the same match.

## 4b. Match each feature, not only the outline
Silhouette overlays miss everything **inside** the outline: intakes, canopy frames, nose shape seen from the front, fairings, wheel wells. For each feature in `FEATURES.md`:
- crop the feature from **at least two photos at different angles**;
- render the model with each photo's solved camera, crop the same region at full resolution, and put photo | render side by side;
- compare the shape, the depth and how light falls inside: an opening reads as a dark cavity with a lip, not as a flat panel.

## 4c. Show the user before finals
Send the sweep sheet, the photo matches and the feature crops to the user, list the differences you still see, and **wait for feedback** before final renders. The user sees errors that the numbers hide.

## When references disagree
Photos of the exact variant beat drawings: three-views are often redrawn, low-resolution and inconsistent between their own views. Where they disagree, measure both, choose one and write the choice and the size of the difference in the README.

## 5. Done when
- Every feature in `FEATURES.md` passes a side-by-side crop from at least two angles.
- Every view of the sweep has a photo next to it, or the gap is written down.
- The user has seen the matches and their feedback is addressed.
- The overlays show no silhouette difference larger than ~2 % of the object's length: measure it as landmark RMS (fit and held-out) and by looking at the outline overlay, per photo.
- The README shows each match as photo | render | overlay, with the remaining differences listed honestly.

## Common Mistakes
- Checking only data-sheet numbers (length, span, angles): right size, wrong shape.
- Modelling from memory of "what this kind of object looks like": you get the generic one.
- Giving up on photos after one rate-limit error.
- Matching a sister model or a different version than the one asked for.
- Invented paint or markings, or a light underside when the photos show it dark.
- Moving the camera until each part lines up on its own: the overlay then proves nothing.
- Trusting a matching outline: the intakes, canopy or nose inside it can still be wrong.
- A sweep of tiny thumbnails with no photos next to them.
- Comparing at a different lens: perspective changes proportions as much as a geometry error does.
