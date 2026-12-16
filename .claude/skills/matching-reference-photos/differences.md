# Understanding each difference

Detail for step 7 of the matching-reference-photos checklist: the actual work.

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
- **A number never closes what you can see.** If the crops show a different form (another section, curvature, thickness or depth), a matching point, a small residual or a triangulated position does not close the row: where a part is and what shape it has are separate checks. Close it only when the crops and the depth images (4d, depth.md) look alike.
- **Fix in the same round what you can see.** Every difference clearly larger than the camera error is yours to fix now, starting with the critical parts: don't stop at listing it, and don't wait for a perfect photo or for the user. Work through the rows until the crops look alike or you can't tell what the 3D shape is; only then leave a row open, and say why. The reason is a change you tried: you edited the part, re-rendered, and the before and after crops show that it makes another photo worse. "Another view constrains it" or "not moved this round" without that trial is not a reason. A row you left open in one round is the first thing you change in the next. Report what you changed, with before and after crops, not only what you saw.
- Render the crops with the **path tracer** at enough samples to read glass and dark cavities. A fast or raster engine lights cavities and darkens glass, and the comparison lies.
- Project each crop box through the solved camera **with occlusion** (depth test against the model): don't crop a feature that is hidden behind another in that photo.
- Above 4096 px Jolteon clamps the resolution silently: for a 2× telephoto crop, render the window with `shift=` and a narrower lens instead of a bigger frame.
- When a photo is ambiguous, use another angle of the same feature. If no photo settles it, write it down and ask the user.
- **Shading differs where the outline matches: is it the form or the light?** Measured on a test pair with the same front outline (IoU 0.993) and different sections, a round "photo" and an oval model (depth 0.55 of the width), lit alike: the shading line sat 22 px apart (its 90→10 % fall 76 px wide in the photo, 116 in the render). What settled it, in order of what to try:
  1. **A second camera** on the same part, 30° or more away: there the outlines differed (IoU 0.73). Do this first.
  2. **The model relit under the light fitted to this photo** (fitting-light-to-photos, with the exposure and sky of its step 3), in matte grey: if the shading line still sits elsewhere, the light does not explain it. Here `fit_light.py` (fitting-light-to-photos) explained the wrong model almost as well as the right one (R2 0.98 against 1.00, its sun 19° off), but the model relit with that sun put the shading line 46 px from the photo's: the fit's R2 does not settle it, the relit render does.
  3. **A profile across the shading line**: where it falls from lit to dark, and over how many px. A trace along the line (`--trace`) gives its angle only, and the two lines here ran the same way.
  4. Monocular depth did not see it: with the small estimator `scripts/depth_estimate.py` lists (the default was not tried) the depth difference was significant on 0.2 % of the object (true difference in depth at the centre about 0.36 m). Don't let a quiet depth map close such a row.
  If none of them settles it, the row stays open with the images of each.
