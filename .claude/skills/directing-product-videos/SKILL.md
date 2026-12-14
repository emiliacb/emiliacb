---
name: directing-product-videos
description: Use when asked for a video, animation, turntable, disassembly or assembly ("desarmándose", "armándose"), exploded-view animation, product film or any moving shot of a 3D object, in any renderer; when a user says the camera is boring, the motion looks fake, a mechanism moves wrong, or wants to give feedback before the final render.
---

# Directing Product Videos

## Overview
A product video is judged on two things: the **mechanism moves as it really does**, and the **camera shows it well**. Both are decided in a cheap low-res animatic that the user approves before any final frame is rendered. Final frames cost hours; a change after them throws those hours away.

**Renderer specifics:** rendering-animations-with-jolteon (posing, grain, motion blur, encode). **Stills checks:** verifying-renders-before-delivery.

## 1. Choreography from the real mechanism
Write it in one source (`anim.py`): each part's keyframes, read from `params.py`.
- **Order:** follow the real disassembly. What comes off first moves first, one phase at a time, with an ease in and out.
- **Threads:**
  - A threaded part turns until the thread is free: turns = engaged length ÷ lead, where lead = pitch × number of starts. The rise during the turns equals the engaged length.
  - A right-hand thread unscrews counter-clockwise seen from the head.
  - Speed the turns up if the time is short. Never cut them or stylise the pitch.
- **Hinges and pins:** a hinge rotates about its real pin axis. A pin slides out along its own axis, before what it holds moves.
- **Holds:** hold ≥ 2 s on the assembled object at the start and on the exploded result at the end.
- **Assert the mechanics in the script:** the turns, the rise and the order. Print them in the report.

## 2. Shot list
Write a table before rendering: shot, time range, framing, lens (mm), camera move, object move, transition in, what happens, why. A real camera move with parallax is the default. Zooming or reframing a fixed camera is a fallback, not a style: it reads as a flat, cheap video.

### Camera
Use several of these per video, each one motivated by the action:
- **Push-in / pull-out (dolly):** push in as a part starts to move; pull back to reveal the whole. Openers usually push in, closers pull back.
- **Orbit or arc** around the object, with the target locked on it. An orbit combined with a dolly-in gives a sweeping reveal.
- **Truck / crane:** slide sideways or rise along the object to follow a part moving up or out.
- **Follow cam:** the camera rides with the part that moves (the collector rising, the lid swinging) and keeps it in the same place in frame while the rest moves.
- **Fly-through:** the camera passes **between the exploded parts** or through an opening, with the parts sliding past close to the lens. Parallax sells the depth.
- **Macro / probe:** a very close camera on the mechanism while it acts (thread, hinge pin, valve), with shallow depth of field. Keep the part itself sharp.
- **Rack focus:** move the focus from one part to another to send the eye there.
- **Low hero angle** for the assembled object; **top-down** to show the layout of the exploded parts; an **impossible angle** (from inside, from below the floor) that a real camera cannot get.
- **Dolly zoom** once, at the most dramatic moment, if at all.

### Lenses
- Change the focal length between shots, not only the distance:
  - **wide (18–28 mm)** close to the object for energy and strong perspective;
  - **normal (35–50 mm)** for the overview;
  - **long (85–135 mm)** for compressed, elegant product shots;
  - **macro (100 mm+, very close)** for the mechanism.
- Animate the focal length or the aperture inside a shot only on purpose.
- Keep the object's shape readable: a wide lens very close distorts it.

### Object motion
- The object moves too, not only the camera: it turns on a turntable, lifts, tilts toward the camera.
- **Parts move with animation craft:**
  - stagger their starts (offsets of a few frames);
  - ease every move, with a little anticipation and a small overshoot that settles;
  - no linear starts or stops.
- **Speed ramps:** slow down at the key moment (the thread coming free), speed up the travel between moments.
- A good exploded sequence often **reassembles** at the end, or the camera keeps moving through the held exploded pose.

### Transitions between shots
- **Cut on action** is the default: cut in the middle of a movement, and match its direction and speed across the cut.
- **Match cut:** end one shot and start the next on the same shape, position or motion (the octagonal body → the octagonal lid; a turning part → another turning part).
- **Object wipe:** a part passes close to the lens and fills the frame, and the cut happens behind it. The next shot starts from a similar occlusion.
- **Whip pan:** a fast pan with motion blur at the end of one shot and the start of the next, in the same direction. Use it once or twice; it draws attention.
- **Focus or light transition:** defocus out and refocus into the next shot, or a light sweep across the surface that hides the cut.
- **Fade from and to black** only at the start and the end. A plain cross-dissolve or fade between shots reads as amateur.
- Use few transition types per video, and keep screen direction consistent (the 180° rule).

### Rules
- Every shot needs a reason in the "why" column. Two fixed shots for the whole video is the boring default.
- **Parts smaller than ~20 px** in a wide shot get a macro or a follow cam.
- **Framing:** in a wide shot nothing leaves the frame. In a close shot only the parts the shot is about must stay inside.
- **Final pose:** it must show every part's displacement. A part that moved along the line of sight looks still installed, so pick that view's angle off its axis.
- **Fill the frame:** a tall exploded stack fills ~20 % of a 16:9 frame. Choose the aspect (16:9, 1:1, 9:16), or tilt and track the camera, so the subject reads.
- **Pacing:** commercial shots usually last 1–3 s. Hold longer only on the reveal and the final pose.
- **Lighting from every angle:** check each shot's angle in the animatic.
  - A flat polished face swings from bright to black as it turns, and reads as a flash.
  - A dark part can go black from the reverse angle.
  - Fix these with lights or angles, not in post.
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
- One turn on a four-turn thread, or a stylised pitch "so it reads".
- Two fixed shots for the whole video, or only zooms from a fixed camera; a camera move with no reason.
- Fades or cross-dissolves between every shot instead of cuts on action, match cuts or wipes.
- One lens for the whole video; parts that start and stop linearly, all at once.
- Tiny parts in a wide shot with no cut-in; a final pose where a part looks installed.
- Discovering a flash or a black part in the finals instead of the animatic.
