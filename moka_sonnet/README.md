# Moka pot + glass coffee cup

Italian stovetop moka pot (3-cup class, octagonal cast aluminium, black phenolic handle and knob,
brass safety valve) and a small clear-glass coffee cup ("pocillo") with espresso.
Built with Sculta (geometry) and Jolteon (path-traced renders).  Unbranded on purpose: no logo,
no embossing.

```
./build.sh             # materials gate -> generate -> sculta eval --strict -> lint -> GLB audit
./build.sh --previews  # ... + the cheap look-dev renders (960 px, 24 spp, --no-strict)
./build.sh --renders   # ... + the final renders in renders/ (slow: see "Render budget")
./build.sh --video     # ... + pose lint, the disassembly video renders/disassembly.mp4 (2.5 h on 4 free cores, 3.4 h measured on shared ones; see "Video")
```
Needs `sculta 0.4.6`, `jolteon` (both in `~/.cargo/bin`), `python3` with `numpy` and `Pillow`.

## Layout

| Path | What |
|---|---|
| `params.py` | every dimension (mm), each tagged `[S]` source or `[A]` assumed |
| `materials.py` | the single material library (14 entries: 10 product materials, the `section_cut` marker, 3 set materials) + emitters for Sculta and Jolteon + the gates (`python3 materials.py --check [glb ...]`) |
| `scl.py` | small helpers for emitting Sculta-Pipe (number formatting, octagonal revolve, Catmull-Rom paths) |
| `gen_moka.py` | pot generator. `--lid DEG` open pose, `--cutaway` section variant, `--explode T` pose of the video at motion time T (for the pose lint) |
| `explode.py` | the choreography of the disassembly video: ONE source of every part's pose over time (phases, easing, hinge and thread maths); read by the video renderer, the camera fit and the pose lint |
| `gen_cup.py` | cup generator. `--coffee` adds espresso + crema |
| `render/make_env.py` | procedural studio HDRI (feathered softboxes) + the facet-derived rig |
| `render/make_shot.py` | writes one `.jolt` per shot from the GLBs and the library, renders it |
| `render/make_video.py` | the video: camera, one `.jolt` per frame, motion-blur sub-frames, `frames.csv`, grade, ffmpeg, verification (`--plan`, `--anim`, `--render`, `--fill-holds`, `--encode`, `--verify`) |
| `build.sh` | the whole pipeline |
| `renders/` | final PNGs and `disassembly.mp4` (see below) |
| `out/` | regenerated intermediates (.sculta, .glb, .jolt, lint JSON, previews, `out/video/` frames and `frames.csv`, `out/pose/`); git-ignored |

## Parts

Pot (`out/moka.glb`, 13 parts + 2 instanced rivets, all watertight, 0 non-manifold edges):

| Part | Material | Notes |
|---|---|---|
| `boiler` | `alu_polished` outside, `alu_cast_raw` inside | hollow cast shell, 3 mm walls, funnel seat web, plain bore for the collector spigot, shallow base recess |
| `collector` | same two | hollow, 2.4 mm walls, tapered flat-sided skin, spigot, gasket seat, riser column with bore, handle boss pad, spout with pouring trough |
| `funnel` | `alu_satin` | spun cone + flange + hollow stem (the real water path) |
| `filter_plate` | `stainless_brushed` | disc between funnel and gasket |
| `gasket` | `silicone_gasket` | ring in the collector seat |
| `valve` | `brass_valve` | hex flange + body on the front flat |
| `bracket` + `rivet_0/1` | `alu_satin` | stamped strap on the handle flat, riveted to the boss, hinge ear |
| `handle` + `handle_rivet` | `bakelite_black`, `stainless_brushed` | phenolic head sleeve + swept horn, steel rivet through boss |
| `lid` | `alu_polished` | hollow pressed lid, locating lip, hinge lugs |
| `lid_knob`, `lid_screw` | `bakelite_black`, `stainless_brushed` | knob with blind screw pocket, pan-head screw |
| `hinge_pin` | `stainless_brushed` | through ear and both lid lugs |

Cup (`out/cup_filled.glb`): `cup` (`glass_clear`, one solid with the tube handle, thick punted base,
rounded rim), `coffee` (`coffee_liquid`), `crema` (`coffee_crema`).  The coffee keeps a 0.12 mm air
film to the glass so there are no coincident dielectric faces.

Variants are poses/verification aids, not new models: `moka_open.glb` (lid 62 deg about the hinge pin),
`moka_cut.glb` (y>0 half removed, cut faces painted `section_cut`).  The exploded layout is not a GLB either:
it exists only as the poses of the video (`explode.py`) applied to `moka.glb` at render time.  Not built because the
brief did not ask for them: game asset (Hullyeah LODs/collision), print variant, a still exploded-view image.

## Dimensions and sources

Reference class: Bialetti-type 3-cup pot.  `[S]` = retail data sheets (JB Hi-Fi, Maxicoffee,
John Lewis, Linen Chest listings): about 160 mm tall with the knob, about 90 mm across the base,
about 150 mm with the handle, 130 ml, about 480-500 g.  Everything else is `[A]` assumed from standard
construction (wall thicknesses, seam, riser, funnel depth, bracket, rivets, hinge, knob).  See `params.py`;
nothing was measured from a physical sample.

Check numbers (from `sculta eval`): pot bbox x -58 ... 92.4 (spout to handle tip), z 0 ... 162.5;
cup 62 mm tall, 63.8 mm rim diameter, coffee about 69 ml at 51 mm.
Triangles (GLB audit): pot 17.6k (15 nodes), cup 26.4k, cup + coffee + crema 31.8k, cutaway 10.8k; pot GLB 0.5 MB.

## Materials

One table (`materials.py: LIB`) feeds Sculta (`mat(name, color=, metallic=, roughness=)`, full arguments,
never a bare name) and Jolteon (`jolt()` overrides, linear `base=`); the walnut board and the black acrylic slab of the
shots are library entries too (their grain colours are scaled from the entry).  Rules enforced by
`materials.py --check`: metallic exactly 0 or 1; metals from measured linear F0 (aluminium
0.913/0.922/0.925, stainless 0.58, brass 0.91/0.78/0.42), dielectric sRGB albedo 0.03-0.90, glass IOR
1.52, kwargs must exist in `jolteon spec` (one exception, `spec=`: implemented in jolteon-dsl but missing from the spec text, see `UNLISTED_BUT_IMPLEMENTED`), every GLB primitive must carry a library material
(the gate caught a stray `default` material from a cutter without one).

Jolteon `mat()` replaces every material of a part, so the two-material boiler and collector are rebuilt
in a surface shader (`jolt_dual`: octagonal-norm distance to the outer skin decides skin vs cast
interior; machined rim above `rim_z`; optional section-plane colour for the cutaway).  The pot is therefore
never yawed in the `.jolt`: the camera and the HDRI rotate instead.

## Lint: findings and why they stay

`sculta lint --unit mm` on the assembled pot: 6 `PART_INTERSECTION` warnings, all deliberate press fits
(the finding does not name its pair; pairs come from the `Intersecting` contacts):

| Pair | Why |
|---|---|
| `boiler` / `valve` | valve body sunk 0.6 mm into the facet (threaded seat) |
| `collector` / `handle_rivet`, `collector` / `rivet_0`, `rivet_1` | rivet shanks go into the boss pad |
| `handle` / `handle_rivet` | steel rivet through the phenolic head (0.001 mm sink) |
| `lid` / `lid_knob` | knob sunk 0.3 mm on its seat |

`FlushContact` pairs are real seats (funnel flange on the boiler web, filter plate on funnel and gasket,
strap on the boss, `coffee`/`crema`).  Bevel width clamps on tiny edges (collector vertical bevel falls
back to a 1-segment chamfer; riser and screw edges) are accepted; they only soften sub-millimetre edges.
Cup lint is clean apart from `coffee`/`crema` flush contact.

## Renders

Set: walnut-like board (procedural shader, no textures) on a dark HDRI void; the cup macro stands on a gloss
black acrylic slab instead (dark-field).  Both are library entries (`walnut_board`, `acrylic_black`) built from
Jolteon primitives, not part of the product GLBs.  The lighting is derived from
the pot's geometry: a flat facet reflects the environment at twice its normal azimuth, so
`make_env.facet_rig()` puts one soft strip per visible facet (bright / dim / dark / rim) so that the
polished facets show different tones and soft falloffs instead of one grey; a big top box lights the lid
and a dim back box is reflected by the flat lid top.  Every pot camera looks down, so the whole frame is
below the horizon and no softbox shows in the background.  The cup uses `make_env.cup_rig()` (two tall strips
behind the glass for the edge lines, a top box for the crema).

Strict notes (all six finals were rendered with `strict=true`; no `--no-strict` image is delivered):

- `detail` crops the boiler on purpose: `render(crop=true)` (macro framing mode) is set, otherwise `CLIP=0` fails.
- `cup` uses `render(dark_field=true)`; the frame really is a dark field (black slab, black void), but the flag also
  changes the noise gate (RGB-sum normalisation, 12x instead of 5x the adaptive threshold).
- Frames above 2,000,000 px (`hero`, `pot`) go through Jolteon's streaming PNG path, where the strict noise
  gate is not evaluated (the log prints `noise_p95=0.000`).  Their real noise was measured on 480 px probes with the same
  spp and the same scene (0.088 and 0.080 against the 0.10 gate) and checked on 1:1 crops.  The four images at
  1440x900 do have the real gate (`open` 0.083).
- Hidden internals (`funnel`, `filter_plate`, `gasket`), the board/slab and the coffee seen through the glass are
  `hero(false)`: strict VIS_OK would otherwise fail on parts that are meant to be invisible or occluded.

All six are `strict=PASS` (final run, no `--no-strict` image).  "noise gate" says whether `NOISE_OK` was really evaluated
(see the strict notes above); times are wall clock on a shared 4-core machine.

| File | Size | spp | Time | noise_p95 in the log (gate 0.10) | Shows |
|---|---|---|---|---|---|
| `renders/hero.png` | 1920x1200 | 896 | 23 min | 0.000, gate not evaluated (>2 Mpx); 480 px probe at 768 spp: 0.088 | pot + filled cup on the walnut board, three-quarter view, `lens=70` |
| `renders/pot.png` | 1280x1600 | 896 | 18 min | 0.000, gate not evaluated (>2 Mpx); probe 0.080 | catalogue portrait of the closed pot, `lens=85`, slightly low |
| `renders/open.png` | 1440x900 | 896 | 42 min | 0.083, real gate | lid open (62 deg), looking down into the collector from 44 deg elevation |
| `renders/cup.png` | 1440x900 | 512 | 28 min | 0.081, real gate with `dark_field` (limit 0.24) | dark-field macro of the cup on black acrylic, `lens=100`, f/5.6 |
| `renders/detail.png` | 1440x900 | 896 | 40 min | 0.085, real gate | hinge and handle close-up from the rear right, `lens=100` f/6.3 focused on the hinge (valve soft), `crop=true` |
| `renders/cut.png` | 1440x900 | 960 | 27 min | 0.087, real gate | cutaway (y>0 half removed, section faces orange): funnel, filter plate, gasket, riser, wall thickness, hollow lid |

`lens=N` is converted with the aspect of the config at the `camera()` statement; the `render(res=)` line comes last, so
the default square aspect applies and `lens=85` gives 24 deg vertical (a real 85 mm on 36x24 mm would be 15 deg).  The
numbers are nominal; the framings were tuned by eye.


## Video: the pot taking itself apart

`renders/disassembly.mp4`: 20.67 s (496 frames at 24 fps), 1280x720, H.264 High@4.1 yuv420p, BT.709 limited range
(tagged), 12.3 MB (4.8 Mbit/s), no sound.  The closed pot, the lid opens, the top chamber unscrews and lifts off,
the gasket, filter plate and funnel leave the boiler, the hinge pin slides out, the lid lifts off and swings flat, the
knob lifts and the lid screw spins out, the safety valve slides out, and the film rests on the exploded pot.

```
./build.sh --video                       # pose lint, final frames, held frames, grade + encode, verification (3.4 h measured on 4 shared cores)
python3 render/make_video.py --plan      # timeline, shots, framing check, sub-frame counts (seconds, no rendering)
python3 render/make_video.py --anim      # animatic: 480x270, pt, 4 spp, every frame (--every 3 for a quick one)
python3 render/make_video.py --render --res 1280x720 --spp 48 --focus 12 --hold-spp 384 --every 2 --from 0   # worker 0 ...
python3 render/make_video.py --render --res 1280x720 --spp 48 --focus 12 --hold-spp 384 --every 2 --from 1   # ... and worker 1 (resumable)
python3 render/make_video.py --fill-holds && python3 render/make_video.py --encode && python3 render/make_video.py --verify renders/disassembly.mp4
```

Jolteon has no timeline, so every frame is its own `.jolt`, written by `render/make_video.py` from the one assembled
`out/moka.glb` (no GLB per pose).  `explode.py` is the single source of the motion: every part's pose is a chain of
world-frame `move`/`rot` ops (Euler Rz*Ry*Rx in degrees, applied in pipe order) as a function of time, and the same
function feeds the three consumers: the `.jolt` emitter, the camera fit (bounding-box corners of every posed node) and
the Sculta pose lint (`gen_moka.py --explode T`).

| Film time | Frames | Phase | Motion |
|---|---|---|---|
| 0.0 - 2.5 s | 0 - 59 | hold | closed pot, camera and pot at rest (0.5 s fade in) |
| 2.5 - 4.0 s | 60 - 96 | lid opens | 100 deg about the hinge pin, smootherstep |
| 3.8 - 6.2 s | 91 - 149 | unscrew | collector + handle + hinged lid turn one full turn counter-clockwise seen from above and rise `turns x pitch` = 16 mm |
| 6.3 - 7.6 s | 151 - 182 | lift | straight lift off, 131 mm in total |
| 7.4 - 9.8 s | 178 - 235 | gasket, filter plate, funnel | each leaves the boiler as the previous one is nearly clear |
| 9.9 - 11.9 s | 237 - 286 | **cut-in 1** | the hinge pin slides out of both ears and the bracket (side view) |
| 11.95 - 13.6 s | 287 - 326 | lid | lifts off the bracket ears, swings flat |
| 13.6 - 15.5 s | 327 - 371 | **cut-in 2** | the knob lifts, the lid screw spins out downwards (two turns) |
| 15.5 - 16.2 s | 372 - 388 | wide | nothing moves, the camera settles |
| 16.2 - 17.95 s | 389 - 430 | **cut-in 3** | the safety valve slides out of the boiler flat |
| 17.96 - 20.67 s | 431 - 495 | hold | final exploded pose, three-quarter view from the opening azimuth: one render copied 64 times (0.7 s fade out) |

Camera.  The wide shot is a 20 deg vertical-fov orbit (azimuth -34 -> -8 deg, elevation 8.5 -> 20 deg) that starts with
the first move and stops with the last, so the opening hold is fixed camera + fixed pose.  Distance and target come from
fitting the eight corners of every posed node box with an 8.5 % margin, then a max filter and Gaussian smoothing (the
assembly grows from 162 mm to 352 mm tall; the framing check in `--plan` gives a worst border of 0.952 of the half-frame
over all frames).  The hinge pin (10 px wide in the wide shot), the lid screw (12 px) and the valve (20 px) are too
small there, so each gets a cut-in from the side that shows its axis-parallel move; a cut-in rests 0.25 s before and
0.35 s after its action, and only the nodes listed for the shot are kept inside the frame (everything else may be
cut by it, which is what the VIS_OK lines in `frames.csv` say).  Cut-in azimuths are the wide orbit's range plus
multiples of 45 deg: an octagon repeats its facet reflections every 45 deg, so the same light ring works.  The wide
orbit ends at az -8 deg, where the valve's 50 mm travel runs along the line of sight and would look as if the valve
were still installed, so the last hold is a three-quarter view from the azimuth the film opened on (az -34, el 20).

### Video lighting

`make_env.build_video()` is a dim studio: a ring of vertical softboxes found by a random search (`VIDEO_BOXES`: at
every azimuth of the orbit the four visible flats of the octagon, whose reflection directions are 90 deg apart, see at
least one strip >= 6 and one gap <= 1, graded in between), a big soft overhead key and a soft glow behind the subject.  No strip
reaches the camera's field of view, so none shows in the backdrop.  The map is camera-relative (`env(rot=-az)` in every
frame), so the facet tones keep their look while the camera orbits and the cut-ins use the same light.  The floor is
`plane() | shadow_catcher(true)`: it shows only the contact shadow over the map's own graded lower hemisphere, with no
floor texture that could shimmer.

### Sampling and budget

Per output frame: `pt`, 1280x720, `denoise="atrous"`, AgX punchy, 48 spp split over K sub-renders (K = fastest projected
corner displacement in the 180 deg shutter / 4 px, between 1 and 8; at least 12 spp each, so K = 5 costs 60 spp;
measured: K = 1 on 145 renders, 2 on 85, 3 on 51, 4 on 43, 5 on 19), sub-frames at times spread over the shutter,
averaged in linear light, fixed seeds (7 + sub-frame index).  `focus(parts=<all pot parts>, context_spp=12)` gives
the pixels that never touch the pot (backdrop, floor) 12 spp at K = 1 and at least 8 per sub-render above that, instead
of the full 48.  Pot and camera at rest means identical pictures, so the opening hold, the closing hold and the rests of
each cut-in are ONE render each, copied (`--fill-holds`): 343 distinct renders (735 sub-renders) for 496 frames.  The
two long holds are rendered once at 384 spp without `focus`.

Measured on 4 cores: the atrous denoiser adds 3.5 s to every render whatever the spp; a wide frame at K = 1 costs 25-35 s
uncontended, a close-up that fills the frame with bakelite and metal 0.9 s per spp, and K sub-renders multiply the
fixed denoise cost, so a K = 4 close-up frame is 2-3 minutes.  Two workers (one hides the other's serial phases: scene
load, denoise, PNG write) took 3 h 22 min of wall time and 6.6 h of renderer time summed over both, against 2 h 28 min
predicted from the uncontended costs: another session's renders shared the machine for the last two hours (load average
10-18; a wide K = 1 frame then took up to about 185 s).  Median seconds per output frame in that pass: wide 33 s,
pin cut-in 118 s, knob 123 s, valve 135 s.

Post (numpy, display referred, after Jolteon's tone map): S-curve 0.20, vignette 0.24, a static luma dither (sigma 0.6
levels: the backdrop is a very smooth dark gradient that bands in 8-bit 4:2:0), 0.5 s fade in and 0.7 s fade out.  The
graded RGB frames are piped into ffmpeg, which does one RGB -> YCbCr conversion with the BT.709 matrix (limited range)
and tags the stream bt709/tv.  `libx264 -preset slower -crf 14 -profile:v high -level 4.1`, aq-mode 3, keyint 96, with
forced IDR frames at frame 0, at every cut and at the first frame of every hold (0, 237, 279, 287, 327, 364, 372, 389,
431): without them x264 kept refining the first still frame after a move (up to 39 levels, only 66 of 124 held pairs
identical); with them the worst held pair differs by 0.010 levels on average (5 at most).

### Video checks

The video cannot be watched, so it is measured (`make_video.py --verify` plus the checks below).

- Pose lint: 15 poses (T = 0 ... 15.45 s) through Sculta with `gen_moka.py --explode T`: every `sculta eval --strict`
  passes and no interpenetration appears beyond the assembled model's 6 press-fit findings (they fall to 4 and the
  contacts from 12 to 7 as the parts separate).  Sculta refuses any rigid transform of the collector mesh (the pinched
  bevel fallback fails even with `--no-strict`), so the poses are linted in the collector's frame: it stays at rest
  and every other part takes the inverse of the collector's motion.
- Animatic (480x270, 4 spp, every frame) for order, timing and framing before any final frame; `--plan` framing check
  worst border 0.952.
- Per frame strict log (`out/video/frames.csv`, 496 rows): no NaN pixels, 0 % blown highlights, at most 4.6 % black, and
  `clip` (hero pixels on the frame border) is 0 in every wide-shot render.  The only non-noise strict failures are by design:
  `CLIP=0` / `VIS_OK` on the 108 cut-in renders (the shot keeps only its own parts in frame: the boiler is off-screen in the
  pin and knob shots, the collector and lid in the valve shot; up to 1411 border pixels) and `VIS_OK:lid_knob` on frames
  103-108 (the knob is hidden behind the open lid).
- Encode fidelity: decoded MP4 against the graded frames, mean PSNR 48.5 dB, worst frame 45.6 dB (frame 134), none below 38 dB.
- Temporal stability: all 124 held frame pairs have bit-identical source PNGs; decoded, 74 are bit-identical and 121 differ
  by at most 3 levels.  A static backdrop box changes by 0.17 levels per frame on average in the wide shot (median 0.04,
  max 1.6 at frame 309; all 14 frames above 1 level are frames where K changes and the sub-renders are re-seeded) and by
  0.33 in the cut-ins (max 1.46).  The only discontinuities are the six cuts (frames 237, 287, 327, 372, 389, 431).
- Contact sheet of the MP4 (7 x 6), frames taken from the MP4 itself at the fastest motions (lid opening, unscrew, pin,
  knob, valve), at all six cuts and at the final pose, viewed in full and as 1:1 crops.

### Known limits of the video

- Noise is not gated.  All 343 renders ran with `--no-strict` (the NOISE_OK gate, 0.10, cannot be met at 48 spp).  Median
  `noise_p95` of one sub-render against that gate: wide shot 0.22 (0.14 - 0.50), pin cut-in 0.68, knob 0.40, valve 0.59; each
  output frame averages K of them, and the two 384 spp holds measure 0.081 and 0.068 (they would pass).
- Bakelite grain.  The black phenolic handle and knob next to polished metal stay speckled at video spp (sigma about 10
  levels in the knob and pin cut-ins).  While K is constant the grain is frozen (1.2 - 1.4 levels of frame-to-frame
  change on the handle); when K changes the seeds change and the grain re-randomises for one frame (7 levels at K 1 -> 2),
  seen as a one-frame shimmer.  The backdrop grain breathes the same way (0.7 levels at K = 1, 1.5 at K = 2, 0.8 at K = 4 - 5,
  0.3 on the holds).  A windowed high-spp re-render of the bakelite composited with a mask was not done: the window
  would cover about 27 % of the frame (63 min for one 384 spp render of it) and the parts move.
- The flat polished inside of the lid sweeps across the strip ring while the lid turns with the top chamber (frames 96 - 131)
  and goes bright -> near black -> bright (frames 100 - 114).  It is the correct reflection of a flat mirror, but it reads as a flicker.
  The brass valve cut-in shows a blurred second valve: its reflection in the polished facet.
- The thread is stylised: the model has no thread geometry, and one turn at a real moka pitch (about 2.5 mm) would be
  invisible, so the unscrew rises 16 mm per turn and the lid screw sinks 15 mm per turn.
- The exploded stack is 352 mm tall and fills about 21 % of a 16:9 frame; a 9:16 cut would fit it, none was built.
- Frames on the 384 spp holds are cleaner than the moving frames: the grain changes at the start of the first move and at the end of the last.
- 24 fps, 720p, no sound.  1080p costs 2.25x per frame.

## Known limits (honest list)

- Not a scan-level asset: no logo, no stamped markings, no thread geometry (plain bores with clearance),
  no casting texture or tool marks beyond Jolteon's procedural cast finish, no wear, no mould parting
  line on the phenolic parts.  Handle is one swept horn plus a block head, simplified against a real moulding.
- Dimensions are class-typical, not a measured product.
- The glass cup has no hand-made imperfections (seeds, cords).  The 0.12 mm air film is a modelling
  convenience.  The two handle attachment pads are flattened ellipsoids; in the dark-field macro they read as
  dark knots.  Espresso is near-black (opaque dielectric, no translucency).
- Satin rather than mirror metal: the tapered collector facets reflect the walnut board, so the upper body reads
  bronze-grey in the shots that look slightly down.
- Procedural wood: reads well at product-shot distance, would not survive a macro of the board itself.
- Fine speckle (unconverged caustic paths) remains in the glass edges and in the slab reflection of the cup macro
  at 512 spp; visible at 2x zoom.
- Cutaway exists for the pot only: Sculta's boolean cannot cut the fused revolve + tube-handle glass cup with
  a half-space (`SCULTA_BOOLEAN_APPROXIMATE` / coplanar at every plane offset tried).
- Not built because the brief did not ask: game asset (LODs, collision, mass), print variant, a still exploded-view image
  (the disassembly exists as the video only; its limits are listed under "Video").

## Render budget

Four CPU cores, shared with other jobs while these were rendered.  960 px preview at 24 spp: 10-15 s.
Strict finals need far more than the usual 192 spp for this kind of scene (glossy metal + glass + dark
dielectrics + several small strip lights): `noise_p95` measured on the hero was 0.21 at 96 spp, 0.22 at
192 spp (960x600), 0.13 at 384 spp, 0.088 at 768 spp against a gate of 0.10 (scales about N^-0.42).  Probe strict
at 480 px with the final spp first (a failing strict render writes no PNG, so a failure costs the whole render);
the probe predicted the 1440x900 result within 1 % (`open`: 0.090 at 768 spp, 0.083 measured at 896 spp).
Observed wall times: hero 1920x1200@896 23 min, pot 1280x1600@896 18 min, open 1440x900@896 42 min,
cup 1440x900@512 28 min (glass is the slowest per sample).

Video (`./build.sh --video`): 343 distinct 1280x720 renders (735 sub-renders at 12-24 spp, 48 spp per output frame; two
holds at 384 spp) for 496 frames: 6.6 h of renderer time, 3 h 22 min of wall time with two workers on 4 shared cores
(2 h 28 min predicted for free cores).  Costs and the sampling rules are under "Video".
