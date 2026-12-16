---
name: matching-reference-photos
description: Use when the 3D model is a specific real thing (a named aircraft, vehicle, ship, weapon, product model, building or person-made object with a model name) that must be recognisable as that exact one and not a generic look-alike; when the model "looks like a generic jet/car/phone"; when no reference photos were fetched; or before calling a replica done.
---

# Matching Reference Photos

## Overview
A replica is only as right as your **understanding of the real shape**. An outline overlay only proves that the camera is placed right. A model can match every outline and still have wrong details, because most of them sit inside the silhouette. The work is to **look at the photo and the render side by side, say in words what is different, work out which 3D shape causes it, fix that, and look again**. Do this loop before lookdev, and again before finals.

**REQUIRED SUB-SKILLS:** fitting-light-to-photos (step 6), running-adversarial-review-rounds (step 10, method 7). **REQUIRED BACKGROUND:** building-aaa-3d-assets (pipeline), rendering-with-jolteon (cameras), verifying-renders-before-delivery.

## How to use this file
Work the checklist in order. **Every step is mandatory**; each ends with its done-condition, and the next starts only when it holds. Each step's commands, measurements and pitfalls are in the file its heading names (same folder): open it when you reach the step. Scripts: `scripts/` (`--help`). Files you keep: `refs/SOURCES.md`, `refs/FEATURES.md`, `refs/DIFFS.md`.

## Checklist

**1. Get the photos** — photos-and-features.md. At least 8 of the exact variant: side, front, rear, top, underside, 3/4 front low, 3/4 rear high, close-ups of each distinctive feature; a three-view drawing if any. Rate limits are temporary: wait minutes and retry, and ask the user for photos at once.
Done: every photo in `refs/`, its URL, licence, content and variant in `SOURCES.md`; every missing category written down and asked for. **No photo at all: stop and ask the user.** Never deliver a replica checked only against numbers.

**2. Feature list** — photos-and-features.md. Done: `FEATURES.md` gives every feature that makes this object *this one*, each traced to a photo, with where it is, its shape and its size against a known length; the **critical parts** marked and ranked (expect 5–10); every **negative space** (opening, hollow, duct, well, slot, gap) as a feature of its own; the paint scheme and markings.

**3. Low-res sweep** — photos-and-features.md. ~480 px, 16 spp, even light; 8 azimuths at a low and a high elevation, plus side, front, rear, top, bottom; the object fills ≥ 70 % of each frame. Done: every view side by side with its nearest photo in one sheet, every difference listed, every view without a photo written down as a gap.

**4. Solve each key photo's camera** — camera.md (4). At least the side, the top or a three-view, and two 3/4 views. Fix the lens; solve `pos/target` by least squares on GLB landmarks, spread in depth, 1–2 held out; check for a mirrored or depth-flipped solution and every side label. Done, per photo: fit and held-out RMS in px and in % of length in the camera table of `DIFFS.md`; its mask from `photo_mask.py` checked; every aligned render's EXR as Jolteon wrote it or warped with `warp_exr.py`.

**5. Measure the alignment** — camera.md (4a). Done, per photo: the gizmo on photo and render (checked against the renderer in px), 2+ edge angles measured to sub-pixel, every landmark residual and edge difference printed on the gizmo image, swapped labels fixed. That camera error is the bar: a difference is a model error only when clearly larger. One photo at a time.

**6. Light each render like its photo.** **REQUIRED SUB-SKILL:** fitting-light-to-photos. Done: sun (or overcast) with its spread, exposure, sky and ground written per photo in `DIFFS.md`, or why the light couldn't be solved. Shading is compared only on renders lit this way.

**7. Understand each difference** — differences.md (4b). For each photo and each feature, from at least two angles: path-traced crops photo | render from the solved camera, opened and looked at, one `DIFFS.md` row each (what the photo shows, what the render shows, 3D cause, fix, re-checked). Fix in the same round every difference clearly larger than the camera error, critical parts first. Done: each row closed with crops that look alike, or left open with the tried change whose before and after crops show it makes another photo worse.

**8. Depth** — depth.md (4d). Done: every critical part has relief, normal and iso-depth images from each photo camera and 2–3 close views, the photo's estimated depth (`depth_compare.py --box`) beside it, and both forms described in `DIFFS.md`.

**9. Negative spaces** — voids.md (4f). Done: every negative space is a named `void_<name>` solid; its opening compared from every aligned photo (`part_masks.py --parts void_<name>`, rim traces); its x-ray (`void_xray.py`) and sections (`sections.py`), each dimension with its source; for an object that moves through air or water, every `sections.py --flow` flag fixed or justified.

**10. Rounds of all seven methods** — methods.md (4e). Every round runs **all seven, on every aligned photo, none skipped**:
1. **Blind description** of each critical part in the photo, before you look at the render.
2. **Part crops** (`part_masks.py` first), path-traced, and the void checks of step 9.
3. **Quadrants** (`quadrants.py` with `--cam-err`, `--exr`, `--photo-mask`), coarse to fine: the whole-object and strip sheets first, each long line followed whole there and traced in stretches seeded from their ticks; then a note for every cell; every line of the photo's direction panel followed to its end, faint ones inside the outline first; every red or cyan line a `DIFFS.md` row, traced with `--trace` until it no longer prints DIFFERS.
4. **Blend and edges** of every cell.
5. **Drawing** (`draw_overlay.py`). **Extents first:** on the whole photo, one closed outline per large surface, each of its boundaries followed on its own until they meet, **each boundary's end measured with `follow_line.py`** from a seed where the line is clear (where it and your eye disagree, its end wins unless its sheet shows a jump onto another line); per surface, its boundaries, ends and heights in `DIFFS.md`, and its `line_NN.png` sheets go to the reviewer. Then the form lines of each critical part. The render drawn without copying, then `--pair`. **Redraw on the current render every round.**
6. **Depth** of the model and of the photo (step 8).
7. **Adversarial review**: a **fresh reviewer per photo**, given `reviewer.md` and that photo's images only. **REQUIRED SUB-SKILL:** running-adversarial-review-rounds.

Each round, in this order:
1. The rows left open last round: fix each, or show the change you tried, with before and after crops that show it makes another photo worse.
2. **Every row** of the last review answered in `DIFFS.md`: fixed with before and after crops, or why not with an image; a number is never an answer. Many rows: group them into topics, never drop one.
3. All seven methods on every aligned photo, from the current model; every differing line on a critical part traced, and traced again after each fix.
4. Fix every difference larger than the camera error, re-render, re-run the methods on what changed. Check `DIFFS.md` first for the same change tried and reverted before; build trials in their own folder.
5. Re-render every image, rebuild every sheet and redraw every render drawing from the current model, then fresh reviewers (method 7). Save each review verbatim; write the round's changes and the reviewer's top-5 in `DIFFS.md`.

Done for a round: the photo × method table in `DIFFS.md` has no empty cell (an empty cell means the round isn't one: run the method before fixing anything), and every reviewer row is answered.
A round that won't fit in what's left of your context: methods.md, "A round that won't fit". Stop the rounds only when, two rounds in a row, the reviewers find no unfixed form difference in the critical parts. A round you can't review yourself ends in a `REVIEW NEEDED` report; the end of the rounds is a `USER CHECK` report (running-adversarial-review-rounds, "Two different stops").

**11. Show the user before finals** — methods.md (4c). Send the sweep sheet, the photo matches, the feature crops, the cell notes, the drawings and `DIFFS.md`, with the differences you still see, and **wait for feedback** before final renders. As a subagent, a report starting `USER CHECK` is the wait.

## Rules that hold in every step
- A row of `DIFFS.md` closes only when every method that can see that part agrees; any method that shows a difference reopens it.
- A number never closes what you can see, and a matching outline never closes a shading or form row.
- Read sizes and positions as pixel coordinates in the aligned full-size image, never from a zoom.
- Photos, variants or drawings that disagree: disagreeing-references.md.

## Done when
Every step's done-condition holds; the last two reviewer rounds found no unfixed form difference in the critical parts; every `DIFFS.md` row is closed or listed as remaining; the user's feedback is addressed; the README shows the matches photo | render, the feature crops and the remaining differences, honestly. Check every item of methods.md "5. Done when" before you say done.

## Common mistakes
Full list: mistakes.md. The costliest:
- Comparing only silhouettes or outline overlays: they check the camera, not the shape.
- Moving the camera until each part lines up on its own: the overlay then proves nothing.
- Following no large surface to its end (method 5, extents first); skipping a method or a photo in a round; reviewing your own work.
