# Solving the camera and measuring the alignment

Detail for steps 4–5 of the matching-reference-photos checklist. Every comparison after this one is only as good as the camera solved here.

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
4. **The EXR that goes with each aligned render.** Every script here that takes `--exr` (`photo_mask`, `part_masks`, `void_xray`, `depth_compare`, and `quadrants --photo-mask` through `photo_mask`; and fitting-light-to-photos' `fit_light`, `key_fill` and `bg_plate`) reads the part ids from the EXR's Cryptomatte channels and their names from its manifest. Give it the EXR exactly as Jolteon `--exr` wrote it, or, for a render you warped or cropped onto the photo, the EXR warped with `scripts/warp_exr.py --affine a,b,c,d,e,f --size W,H` (the same six numbers as your PNG warp). An EXR re-saved or resampled any other way (an image library, a bilinear warp, a compressed or half-float copy) loses or blends the ids, and the scripts stop with a message that says so. Render the void and body variants from one `.jolt` with only the import swapped.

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
   - In 4b (differences.md), a difference is a model error only when it is clearly larger than the camera error near it (the residuals of the landmarks around that part). A smaller one may be the camera's: don't fix the model for it.

   Work one photo at a time: take it through its camera and its crops before starting the next.
4. Put the gizmo images and the error table next to each comparison in `DIFFS.md` and in what you show the user.

Next: light each render like its photo. **REQUIRED SUB-SKILL:** fitting-light-to-photos.
