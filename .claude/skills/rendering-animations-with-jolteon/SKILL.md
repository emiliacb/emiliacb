---
name: rendering-animations-with-jolteon
description: Use when asked for a video, animation, turntable, disassembly ("desarmándose"), assembly, exploded-view animation or any moving shot of a 3D model rendered with Jolteon; when frames flicker or boil with noise, motion looks stepped, a frame loop takes hours, or strict fails on every frame of a sequence.
---

# Rendering Animations with Jolteon

## Overview
Jolteon renders stills: it has no timeline, shutter or motion blur. A video is **one generated `.jolt` per frame**, posed by a script, rendered in a resumable loop, and encoded with ffmpeg. Plan the budget before rendering a single final frame.

**REQUIRED:** rendering-with-jolteon (scene, materials, lighting) and verifying-renders-before-delivery (still checks; video checks below).

## Plan first
1. **Choreography** in one source (`explode.py` or `anim.py`): each part's keyframes from the real motion.
   - Disassembly follows the real order: what comes off first moves first, one phase at a time, with an ease in and out.
   - A threaded part turns and rises together: rise = turns × lead (lead = pitch × number of starts). A right-hand thread unscrews **counter-clockwise seen from above**.
   - **It turns until the thread is free**: turns = engaged thread length ÷ lead, read from `params.py` (e.g. 12 mm engaged at 2 mm pitch = 6 turns). Only after that does it lift away. Fewer turns with the same rise is a fake: the viewer sees a part sliding off a thread. Speed the turns up if the shot is short; don't cut them. Don't stylise the pitch either (for example one turn rising 16 mm): with the real turns, the rise is the real engaged length, and a close-up of the joint makes it readable.
   - Assert it in the choreography script: total angle ÷ 360 equals engaged length ÷ lead, and the rise during the turns equals the engaged length.
   - Hold the start and the final exploded pose for ≥ 2 s each. The final pose must show every part's displacement: a part that moved along the line of sight looks still installed, so pick that view's azimuth off its axis.
   - Parts smaller than ~20 px in the wide shot need their own closer shot or a slower camera move.
2. **Budget**: `frames × sub-renders per frame × seconds per render`. The denoiser adds a fixed few seconds per render (3.5–6 s measured) whatever the spp, so N sub-renders pay it N times. Cost also grows with how much of the frame the subject fills: a close-up costs more than a wide shot. Other sessions' `jolteon` processes on the same machine (`pgrep -a jolteon`, `uptime`) can double or triple the time: re-estimate under that load, and don't kill processes you didn't start. If the total exceeds the time you have, cut frames (fps, duration) or resolution before cutting spp.
3. **Animatic** at 480×270, `pt`, 4 spp, every frame: check timing, framing and the order. In a wide shot no part leaves the frame. In a cut-in, only the parts that shot is about must stay inside, and the rest is cropped on purpose. Leave ≥ 0.6 s of wide shot between two cut-ins. `engine="fast"` looks CG and misleads.
4. **Send the animatic to the user and wait for feedback** on motion and camera before rendering any final frame: encode it to MP4, send it with a contact sheet and a one-line description of each camera move. Finals are hours of CPU; a camera change after them throws all of it away.

## Rendering the frames
- **Pose on the assembled GLB** with `move`/`rot` in each frame's `.jolt`. Don't export a GLB per frame. `rot(x,y,z)` is degrees, `Rz·Ry·Rx`, about the **world origin**, applied after the part's current transform. Rotate about a pivot `p` with `move(-p) | rot(...) | move(p)`. There is no hierarchy: compose parent and child poses yourself. GLB coordinates map to Jolteon as (x, −z, y). Lint a sample of poses (e.g. 10) in Sculta with the generator's `--explode T` flag.
- **Fixed camera + fixed `render(seed=)`** freezes the grain: static areas come out bit-identical between frames, so residual noise reads as texture, not boiling. This holds only while the number of sub-renders N stays the same: a change of N reshuffles the grain and shows as a one-frame flicker. Change N only at a cut, or keep it constant through a shot. A moving camera needs several times the spp.
- **Motion blur**: render N sub-frames at times spread over the shutter, average them **in linear light**. Pick N so that consecutive sub-exposures are ≤ 4 px apart at the fastest-moving part (6 px already shows steps). 3 × 8 spp has the same noise as 1 × 24 spp. Below 8 spp per render the denoiser darkens dark surfaces (~10 %).
- **Strict per frame**: NOISE_OK is out of reach at video spp. Render with `--no-strict`, parse each log for the other checks (exposure, clipping, VIS) into a `frames.csv`, and say in the README that noise was not gated. Parts that are hidden at some point (internals, a handle passing behind the body) need `hero(false)`.
- **Resumable loop**: skip frames whose PNG exists; write each PNG to a temp name and rename. A background shell task stops at its timeout (≤ 2 h) unless it is detached (`nohup`/`setsid`). Either way, the loop must restart where it stopped. Any GLB the loop reads must be written atomically too, if another process can rebuild it.
- **Hard noise spots** (a dark glossy dielectric next to polished metal stays speckled at video spp; roughness doesn't help): re-render a small window around that part at high spp with the same camera and composite it with a mask. `focus()` changes the surrounding pixels too, so it can't be used for that.

## Encode
```bash
ffmpeg -y -framerate 24 -i frames/f_%04d.png \
  -vf "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" \
  -c:v libx264 -profile:v high -crf 16 -force_key_frames "0,4.6,8.4" \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -movflags +faststart out.mp4
```
List in `-force_key_frames` the times of the first frame, each cut and each hold start: otherwise the encoder keeps refining held frames and they stop being identical. Without the BT.709 matrix and tags, players read the video as BT.601 and shift colours slightly.

Fades: `-vf "fade=in:0:10,fade=out:st=10.4:d=0.6"`.

## Verify the video
You can't watch it: check it.
1. **Motion against the mechanism**: for each threaded part, print the angle and height at the first and last frame of its unscrew phase and check turns = engaged length ÷ lead.
2. **Contact sheet** of every Nth frame (`ffmpeg -i out.mp4 -vf "select=not(mod(n\,12)),scale=426:-1,tile=5x6" -frames:v 1 sheet.png`) and view it.
3. **Frames from the MP4 itself** (`ffmpeg -ss T -i out.mp4 -frames:v 1 f.png`) at the fastest motion, at each cut and at the final pose; view them in full and in crops.
4. **Encode fidelity**: decode the MP4 and compare with the PNGs **as encoded** (after grade and fades); mean PSNR ≥ 40 dB.
5. **Temporal stability**: held frames bit-identical; a static region changes < 1 level of 255 per frame.
6. In the reply, state the duration, fps, resolution and what remains imperfect (noise not gated, missing sound, small parts).

## Common Mistakes
- Rendering finals before the animatic shows the order and framing are right, or before the user has seen the animatic.
- A new seed per frame (boiling grain), or a moving camera at still-frame spp.
- A screw-off with fewer turns than the thread has.
- Treating a 264-frame sequence like a still: 192–960 spp per frame is days of CPU.
- A loop that restarts from frame 0 after an interruption.
