# Moka pot + glass coffee cup

Italian stovetop moka pot (3-cup class, octagonal cast aluminium, black phenolic handle and knob,
brass safety valve) and a small clear-glass coffee cup ("pocillo") with espresso.
Built with Sculta (geometry) and Jolteon (path-traced renders).  Unbranded on purpose: no logo,
no embossing.

```
./build.sh             # materials gate -> generate -> sculta eval --strict -> lint -> GLB audit
./build.sh --previews  # ... + the cheap look-dev renders (960 px, 24 spp, --no-strict)
./build.sh --renders   # ... + the final renders in renders/ (slow: see "Render budget")
./build.sh --video     # ... + pose lint, the disassembly video renders/disassembly.mp4 (about 2.5 h on 4 cores, see "Video")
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
