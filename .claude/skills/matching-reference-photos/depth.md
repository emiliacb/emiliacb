# Depth renders and the photo's estimated depth

Detail for step 8 of the matching-reference-photos checklist, and method 6 of every round.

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
- Inputs: an aligned photo (4a), the render from its solved camera with the photo's lighting (fitting-light-to-photos) and the same paint and markings, and that render's `--exr`. All three must be pixel-aligned and the same size. With `--photo-mask` (4 step 3, camera.md), sky or ground under the model's outline is left out of the fit and shown as an outline difference, not as depth.
- Run it once per critical part, with `--box` around the part. It picks how to frame the estimate (whole frame, window with context, or window alone) by testing each on the render against its true depth, and uses the same framing for the photo.
- Prepare the photo only as the alignment needs (crop, roll, size to match the render). Don't upscale, sharpen, denoise, recolour or mirror it for the estimator: measured, none of that helps and several make it worse (table in `scripts/depth_estimate.py`).
- It fits both estimates to the render's true Z. It then measures the **error floor** (the estimate of the render against the true Z of the render) and maps only the photo-vs-render differences above that floor.
- Output: `sheet.png` (relief and contours for photo, render and true Z), `diff.png` (red: the real surface is closer to the camera than the model; blue: farther) and `report.json`.
- Setup and the model in use: see the top of `scripts/depth_estimate.py`. That file is the only place the model is named.
- What it can't see: details smaller than the floor (usually 2–5 % of the part's depth range), glass, polished metal, thin parts against the sky. Paint and lettering can show up as relief: that is why the render needs the same markings. Flat side views are the weakest.
- A difference found only here is a lead, not a fix: confirm it in the photo's shading or in another photo before changing the model.
- Inside a dark hollow it sees a flat patch (4f, voids.md): don't read a duct's or a well's depth from it.
