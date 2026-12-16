---
name: directing-videos
description: Use when asked for any video, animation, film, clip, turntable, fly-through, walkthrough, flyover, reveal, disassembly or assembly ("desarmándose", "armándose") or any moving shot of a 3D scene, object, vehicle, building or character, in any renderer; when a user says the camera is boring, the motion looks fake or stiff, the cuts or fades look amateur, or wants to give feedback before the final render.
---

# Directing Videos

## Overview
A video is judged on two things: **what moves, moves as it really would**, and **the camera and the editing tell it well**. Both are decided in a cheap low-res animatic that the user approves before any final frame is rendered. Final frames cost hours; a change after them throws those hours away.

**Renderer specifics:** rendering-animations-with-jolteon (posing, grain, motion blur, encode). **Stills checks:** verifying-renders-before-delivery.

## 1. Motion true to the subject
Write it in one source (`anim.py`): each moving thing's keyframes, read from the scene's parameters (`params.py`).
- **Real behaviour:** whatever moves follows its real mechanics, the way a viewer who knows it expects:
  - a vehicle banks into a turn and its wheels roll without sliding;
  - an aircraft pitches before it climbs;
  - a door swings on its hinges;
  - things fall with gravity and settle;
  - a character shifts weight before stepping.
- **Mechanisms** (hinges, linkages, rams, rotors, gear): solve the motion in BoneDry, see rigging-mechanisms-with-bonedry.
- **Assemblies and disassemblies:**
  - follow the real order: what comes off first moves first, one phase at a time;
  - a hinge rotates about its real pin axis, and a pin slides out along its own axis before what it holds moves.
- **Threads:**
  - A threaded part turns until the thread is free: turns = engaged length ÷ lead, where lead = pitch × number of starts. The rise during the turns equals the engaged length.
  - A right-hand thread unscrews counter-clockwise seen from the head.
  - Speed the turns up if the time is short. Never cut them or stylise the pitch.
- **Holds:** hold ≥ 2 s on the opening state and on the final state.
- **Assert the mechanics in the script** (turns, rise, order, speeds, contact with the ground) and print them in the report.

## 2. Shot list
Write a table before rendering: shot, time range, framing, lens (mm), camera move, object move, transition in, what happens, why. A real camera move with parallax is the default. Zooming or reframing a fixed camera is a fallback, not a style: it reads as a flat, cheap video.

### Camera
Use several of these per video, each one motivated by the action:
- **Push-in / pull-out (dolly):** push in as the action starts; pull back to reveal the whole. Openers usually push in, closers pull back.
- **Orbit or arc** around the object, with the target locked on it. An orbit combined with a dolly-in gives a sweeping reveal.
- **Truck / crane:** slide sideways or rise along the object to follow something moving up or along.
- **Follow cam:** the camera rides with what moves (a part rising, a car driving, a character walking) and keeps it in the same place in frame while the world moves past.
- **Fly-through:** the camera passes **between objects** (exploded parts, columns, trees, furniture) or through an opening (a door, a window, a gap), with things sliding past close to the lens. Parallax sells the depth.
- **Macro / probe:** a very close camera on the detail that matters while it acts (a mechanism, a texture, a face, a dial), with shallow depth of field. Keep that detail sharp.
- **Rack focus:** move the focus from one subject to another to send the eye there.
- **Low hero angle** for the subject; **top-down** or aerial to show a layout; an **impossible angle** (from inside, from below the floor) that a real camera cannot get.
- **Dolly zoom** once, at the most dramatic moment, if at all.

### Lenses
- Change the focal length between shots, not only the distance (focal lengths are full-frame equivalents, 36 mm sensor width):
  - **wide (18–28 mm)** close to the object for energy and strong perspective;
  - **normal (35–50 mm)** for the overview;
  - **long (85–135 mm)** for compressed, elegant shots;
  - **macro (100 mm+, very close)** for small details.
- Animate the focal length or the aperture inside a shot only on purpose.
- Keep the object's shape readable: a wide lens very close distorts it.

### Subject motion
- The subject moves too, not only the camera: it turns, lifts, drives, walks, tilts toward the camera.
- **Everything moves with animation craft:**
  - stagger their starts (offsets of a few frames);
  - ease every move, with a little anticipation and a small overshoot that settles;
  - no linear starts or stops.
- **Speed ramps:** slow down at the key moment (a thread coming free, a jump, an impact), speed up the travel between moments.
- An exploded or transformed state often **returns** at the end, or the camera keeps moving through the held state.

### Transitions between shots
- **Cut on action** is the default: cut in the middle of a movement, and match its direction and speed across the cut.
- **Match cut:** end one shot and start the next on the same shape, position or motion (a round lens → the sun; a turning wheel → a turning part; a door closing → a lid closing).
- **Object wipe:** something passes close to the lens (a part, a pillar, a passer-by) and fills the frame, and the cut happens behind it. The next shot starts from a similar occlusion.
- **Whip pan:** a fast pan with motion blur at the end of one shot and the start of the next, in the same direction. Use it once or twice; it draws attention.
- **Focus or light transition:** defocus out and refocus into the next shot, or a light sweep across the surface that hides the cut.
- **Fade from and to black** only at the start and the end. A plain cross-dissolve or fade between shots reads as amateur.
- Use few transition types per video, and keep screen direction consistent (the 180° rule).

### Rules
- Every shot needs a reason in the "why" column. Two fixed shots for the whole video is the boring default.
- **Anything that matters and is smaller than ~20 px** in a wide shot gets a close shot or a follow cam.
- **Framing:** in a wide shot nothing leaves the frame. In a close shot only what the shot is about must stay inside.
- **Final state:** it must show what changed. A part that moved along the line of sight looks still installed, so pick that view's angle off its axis.
- **Fill the frame:** a tall subject (an exploded stack, a tower, a standing figure) fills ~20 % of a 16:9 frame. Choose the aspect (16:9, 1:1, 9:16) if the user hasn't fixed one, or frame and track the camera, so the subject reads.
- **Fit the rules to the duration:** in a short video, scale holds and shot lengths down together, overlap phases where the real mechanics allow, or ask for more time. Say which rule you bent.
- **Pacing:** commercial and trailer shots usually last 1–3 s; a calm walkthrough can hold 4–8 s. Hold longer only on the reveal and the final pose.
- **Lighting from every angle:** check each shot's angle in the animatic.
  - A flat polished face swings from bright to black as it turns, and reads as a flash.
  - A dark surface can go black from the reverse angle.
  - Detect a flash by measuring the mean brightness of the subject per frame: a swing of more than ~20 % at the facet rate is a strobe.
  - Fix these with lights or angles, not in post. Raising or lowering the camera a few degrees changes what flat faces reflect and often removes the strobe.
  - A 4-spp animatic darkens dark surfaces: judge exposure on a few frames rendered at final spp.
- **Cost:** a moving camera needs several times the samples per frame to stop the grain boiling (see the renderer's skill). Budget it, and cut the duration or resolution before you cut the camera work. Say the cost of each move in the shot list.

## 3. Animatic and feedback (mandatory)
1. Render the **whole video at low resolution and few samples** (e.g. 480×270), with the real choreography, cameras and cuts.
2. Encode it to MP4. Make a contact sheet with **one row per shot** (first, middle, last frame), labelled with shot, frame and time.
3. **Send both to the user, with:**
   - the shot list, one line per camera move;
   - the mechanics as numbers (turns, rise);
   - an estimate of the final render time for each shot;
   - the options with their cost (keep or shorten the expensive shot, add a light).
4. **Wait for feedback.** Change the animatic and resend until the user approves it. Only then render the finals.

## 4. Finals and delivery
- **Render:** render the approved animatic's timeline unchanged, with resumable rendering.
- **Verify:**
  - the mechanics, as numbers;
  - a contact sheet of the MP4;
  - frames taken from the MP4 at each cut, at the fastest motion and at the final pose;
  - the stability of static areas.
- **Report:** say that you cannot watch the video yourself, only check frames. Give duration, fps, resolution and sound. List what remains imperfect: noise, small parts, flashes.

## Common Mistakes
- Rendering finals before the user has seen the animatic.
- Motion that breaks the subject's real mechanics: one turn on a four-turn thread, wheels sliding, a stylised pitch "so it reads".
- Two fixed shots for the whole video, or only zooms from a fixed camera; a camera move with no reason.
- Fades or cross-dissolves between every shot instead of cuts on action, match cuts or wipes.
- One lens for the whole video; things that start and stop linearly, all at once.
- Tiny important details in a wide shot with no close shot; a final state where the change doesn't show.
- Discovering a flash or a black surface in the finals instead of the animatic.
