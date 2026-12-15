---
name: rendering-animations-with-jolteon
description: Use when asked for a video, animation, turntable, disassembly ("desarmándose"), assembly, exploded-view animation or any moving shot of a 3D model rendered with Jolteon; when frames flicker or boil with noise, motion looks stepped, a frame loop takes hours, or strict fails on every frame of a sequence.
---

# Rendering Animations with Jolteon

## Overview
Jolteon renders stills: it has no timeline, shutter or motion blur. A video is **one generated `.jolt` per frame**, posed by a script, rendered in a resumable loop, and encoded with ffmpeg. Plan the budget before rendering a single final frame.

**REQUIRED:** directing-videos (choreography, shots, animatic feedback), rendering-with-jolteon (scene, materials, lighting) and verifying-renders-before-delivery (still checks; video checks below).

## Plan first
Choreography, shot list, animatic and user feedback: **REQUIRED SUB-SKILL** directing-videos. Jolteon specifics for those steps:
- **Animatic** at 480×270, `pt`, 4 spp, every frame. `engine="fast"` looks CG and misleads.
- **Budget**: `frames × sub-renders per frame × seconds per render`. The denoiser adds a fixed few seconds per render (3.5–6 s measured) whatever the spp, so N sub-renders pay it N times. Cost also grows with how much of the frame the subject fills: a close-up costs more than a wide shot. Other sessions' `jolteon` processes on the same machine (`pgrep -a jolteon`, `uptime`) can double or triple the time: re-estimate under that load, and don't kill processes you didn't start. If the total exceeds the time you have, cut frames (fps, duration) or resolution before cutting spp.

## Rendering the frames
- **Pose on the assembled GLB** with `move`/`rot` in each frame's `.jolt`. Don't export a GLB per frame. `rot(x,y,z)` is degrees, `Rz·Ry·Rx`, about the **world origin**, applied after the part's current transform. Rotate about a pivot `p` with `move(-p) | rot(...) | move(p)`. There is no hierarchy: compose parent and child poses yourself. GLB coordinates map to Jolteon as (x, −z, y). Lint a sample of poses (e.g. 10) in Sculta with the generator's `--explode T` flag. Parts rigged in BoneDry get their per-frame pose lines from rigging-mechanisms-with-bonedry.
- **Fixed camera + fixed `render(seed=)`** freezes the grain: static areas come out bit-identical between frames, so residual noise reads as texture, not boiling. This holds only while the number of sub-renders N stays the same: a change of N reshuffles the grain and shows as a one-frame flicker. Change N only at a cut, or keep it constant through a shot.
- **Moving camera** (dolly, orbit, fly-through: the default for a product video): the grain can't be frozen, so it boils unless the spp is high. Render a 12-frame test of each moving shot at its final settings, measure the grain by rendering the same frame with two seeds (the difference is pure noise, without the image's own motion), and raise spp until frame-to-frame grain change is < 1–2 levels of 255. `flip_diff.py seedA.png seedB.png --out grain/` (verifying-renders-before-delivery) prints that mean change in levels and maps where it is: judge on its worst boxes. Measured at 16 spp (one aircraft frame): raw 8.1 levels, À-Trous 3.3, OIDN (rendering-with-jolteon) 2.1. OIDN filters each frame alone, so check its leftover blotches in the 12-frame test too. With a fixed seed the grain sticks to the screen as a fine static pattern; judge it on the brightest rough surface. Budget from that test, not from the stills. If the time doesn't fit, shorten the moving shots or lower the resolution; don't fall back to a fixed camera without asking the user.
- **Motion blur**: render N sub-frames at times spread over the shutter, average them **in linear light**. Pick N so that consecutive sub-exposures are ≤ 4 px apart at the fastest-moving part (6 px already shows steps). In a macro that can mean 40+ sub-renders: cap N (e.g. 16–32), slow the motion in that shot, or accept slight steps on out-of-focus parts. 3 × 8 spp has the same noise as 1 × 24 spp. Below 8 spp per render the denoiser darkens dark surfaces (~10 %). Better: render each sub-frame with `denoise="off"` and `--exr`, and denoise their average once with `oidn_denoise.py --exr <all sub-frame EXRs>` (rendering-with-jolteon). Measured on 4 × 4 spp: object FLIP 0.039, against 0.045 with OIDN on each sub-frame and 0.055 with À-Trous on each.
- **Strict per frame**: NOISE_OK is out of reach at video spp. Render with `--no-strict`, parse each log for the other checks (exposure, clipping, VIS) into a `frames.csv`, and say in the README that noise was not gated. Parts that are hidden at some point (internals, a handle passing behind the body) need `hero(false)`.
- **Resumable loop**: skip frames whose PNG exists; write each PNG to a temp name and rename. A background shell task stops at its timeout (≤ 2 h) unless it is detached (`nohup`/`setsid`). Either way, the loop must restart where it stopped. Any GLB the loop reads must be written atomically too, if another process can rebuild it.
- **Hard noise spots** (a dark glossy dielectric next to polished metal stays speckled at video spp; roughness doesn't help): re-render a small window around that part at high spp with the same camera and composite it with a mask. `focus()` changes the surrounding pixels too, so it can't be used for that.

## Rendering on another machine or on a GPU
- **Never mix backends or denoisers in one video.** CPU and GPU (Metal, with its own denoiser) give slightly different images: a cut between them shows. Put the backend in each frame's cache key and render a whole video on one backend.
- **GPU**: one render process at a time; CPU: several (cores ÷ threads per process). Measure the grain and the seconds per render on the backend that will render the finals, not on another one.
- **N sub-renders stays fixed per shot** with a moving camera too: pick it per shot from the fastest motion and keep it for every frame of that shot.
- **Resume inside a frame**: keep each sub-render on disk until its frame is written, so a stop costs at most one render. Trap Ctrl-C and terminal close, and kill the child renders.
- **A script for the user's machine**:
  - no paths of your own machine; find the renderer through an env var, the PATH and the default build folder, and print the build command if it is missing;
  - POSIX/bash 3.2 for macOS; keep the machine awake (`caffeinate -i` on macOS);
  - check its dependencies at start (python modules, ffmpeg) and say how to install them;
  - commit every input it reads, including files your `.gitignore` would hide (part boxes, eval output), and test it from a clean `git archive` copy;
  - never commit the video or its frames.

## Encode
```bash
ffmpeg -y -framerate 24 -i frames/f_%04d.png \
  -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" \
  -c:v libx264 -profile:v high -crf 16 -force_key_frames "0,4.6,8.4" \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -movflags +faststart out.mp4
```
Put fades and the colour-matrix scale in **one** `-vf` chain (a second `-vf` replaces the first). List in `-force_key_frames` the times of the first frame, each cut and each static hold start (with a moving camera there are no static holds): otherwise the encoder keeps refining held frames and they stop being identical. Without the BT.709 matrix and tags, players read the video as BT.601 and shift colours slightly.

Fades: `-vf "fade=in:0:10,fade=out:st=10.4:d=0.6"`.

## Verify the video
You can't watch it: check it.
1. **Motion against the mechanism**: for each threaded part, print the angle and height at the first and last frame of its unscrew phase and check turns = engaged length ÷ lead.
2. **Contact sheet** of every Nth frame (`ffmpeg -i out.mp4 -vf "select=not(mod(n\,12)),scale=426:-1,tile=5x6" -frames:v 1 sheet.png`) and view it.
3. **Frames from the MP4 itself** (`ffmpeg -ss T -i out.mp4 -frames:v 1 f.png`) at the fastest motion, at each cut and at the final pose; view them in full and in crops.
4. **Encode fidelity**: decode the MP4 and compare with the PNGs **as encoded** (after grade and fades); mean PSNR ≥ 40 dB. Below that, lower the crf (16 → 14 → 12) and re-encode.
5. **Temporal stability**: held frames bit-identical; a static region changes < 1 level of 255 per frame.
6. In the reply, state the duration, fps, resolution and what remains imperfect (noise not gated, missing sound, small parts).

## Common Mistakes
- Rendering finals before the animatic shows the order and framing are right, or before the user has seen the animatic.
- A new seed per frame (boiling grain), or a moving camera at still-frame spp.
- A screw-off with fewer turns than the thread has.
- Treating a 264-frame sequence like a still: 192–960 spp per frame is days of CPU.
- A loop that restarts from frame 0 after an interruption.
