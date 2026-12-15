---
name: verifying-renders-before-delivery
description: Use when about to send, commit or call done any rendered image (product shot, scene, turntable, contact sheet, exploded view); when a renderer's strict/oracle check passed; when a stop hook or reviewer asks to commit while renders are running or uncommitted; or when tempted to git checkout/restore image files to clean the tree.
---

# Verifying Renders Before Delivery

## Overview
A render is delivered when **you have looked at it** and it answers the brief — not when the renderer exits 0 or prints `strict=PASS`. Oracles check exposure, clipping, noise and visibility. They don't know that the metal turned violet, the part that should be hollow is solid, or the camera is on the wrong side.

**Violating the letter of this is violating the spirit.** "The log says PASS" is not looking.

## Before delivering any image
1. **Open the file you're delivering** (the actual path, after any post-process) with the image viewer tool, after the renderer has exited (a streaming render leaves a truncated PNG). Not the preview, not the log.
2. **Compare against the brief, item by item** — angle ("from above", "show the tail"), what must be visible (hollow bores, grass coverage), lens (fisheye), distance.
3. **Compare against the previous version.** Name what changed. If you can't see the change you made, it didn't land. Same camera and size: `python3 scripts/flip_diff.py old.png new.png --out diff/` maps where they differ (NVIDIA FLIP) and lists the boxes that differ most; crop and open those, and any part you changed that the map shows black.
4. **Check contact numerically**: from the GLBs, the hero's lowest z must equal the set's top z within 0.5 mm. Sunk or floating objects are easy to miss by eye.
5. **Crop the risky areas** at full resolution: metals, thin parts, joints, edges of the ground, anything you just changed. Make the crops with `python3 -c "from PIL import Image; Image.open('in.png').crop((x0,y0,x1,y1)).resize(((x1-x0)*2,(y1-y0)*2), Image.NEAREST).save('crop.png')"` and open each one.
6. **Diagnose every defect to a root cause** before fixing. Example: violet metal = thin-film `irid`, not "missing material". Read the material that's actually applied.
7. For a video, also run the checks in rendering-animations-with-jolteon (contact sheet, frames from the MP4, PSNR, stability).
8. Only then send/commit. Say what you checked and what remains imperfect.

## Never destroy outputs to satisfy a hook
- `git checkout -- *.png`, `git restore`, `git stash`, or `rm` on render outputs **overwrites work** — including a render that just finished or is still writing.
- Before touching any output: `ps`/job list for running renders, check file mtimes, and look at the file.
- To satisfy "commit uncommitted changes": commit the reviewed images, or leave them and explain. Restoring old images is not cleaning up.

## Rationalizations

| Thought | Reality |
|---|---|
| "strict=PASS, it's fine" | Strict doesn't check materials, geometry or the brief. Read the log: `noise_p95=0.000` means noise wasn't measured (Jolteon above 2 Mpx) |
| "The hook wants a clean tree" | Commit or explain; never revert outputs |
| "It's the same as last time" | Then why re-render? Find the difference |
| "Looks fine at thumbnail size" | Defects live in crops |
| "Magenta = missing texture" | In Jolteon there's no magenta fallback; trace the actual material |
| "The model is fine, the scene is wrong" | Prove it: render the model alone |
| "I'll check after sending" | The user then checks for you |

## Red flags — stop
- About to report "done" without an image-view call on the final file in this turn.
- About to run a git command whose pathspec includes images.
- A render job is still running and you're about to touch its output directory.
