# Dassault-Breguet Super Étendard (Armada Argentina, 3-A-209)

A procedural model of the Super Étendard, parked nose-high on its gear, in the markings
of Argentine Navy (COAN) aircraft 3-A-209. It is built with Sculta, gated in Python and
rendered with Jolteon. One generator produces every output. This is **revision 4e**
(geometry and matching only, with the alignment gate of the matching-reference-photos skill as updated for r4e: marking precision measured, sphere/Cryptomatte renderer check; **no photo passes it**, so nothing is compared and more photos are needed; **the finals in `out/final_*.png` are still the revision 3
renders** and have not been re-rendered: the photo matches, the feature crops,
`refs/DIFFS.md` and the sweep sheet are waiting for the user's review first).
Revision 3 sources are in `out/before/params_r3.py` and `gen_r3.py`; the r2 build is in
`out/before/`. The model is checked against a 3-view drawing and eight photos with
solved cameras (see *Reference matching*).

## Limitations (read first)
1. **References.** One 3-view (aerospaceweb.org, 272 × 484 px, about 17 px/m: ±0.06 m
   per pixel) and about 30 photos (`refs/SOURCES.md`): three were sent by the user, the
   others come from aerospaceweb, Dassault Aviation, argentina.gob.ar, the Toulouse museum
   (aatlse.org), all-andorra.com and Wikimedia Commons (`refs/commons/`). Eight have a
   solved camera, including a top view (c09) and a high rear 3/4 (c01). There is still no
   true head-on or rear photo with a known lens, so cross-sections between the matched
   views (spine, trunk fairing, canopy cross-section) are interpolated.
2. **Drawing and photos disagree** on the depth of the forward fuselage. The drawing
   puts the top line lower, the profile photo puts the chin higher, both by about
   0.1–0.2 m. The model takes the middle: radome 0.61 m tall, 0.75 m deep at 1.3 m.
   The drawing's front view is also inconsistent with its own side view (intake width,
   fin height), so the front view was used for anhedral and the radome centre only.
3. **Assumed, not measured** (tagged `[A]` in `params.py`): wing section and thickness,
   flap/slat/aileron split, gear-leg details, cockpit furniture, nozzle, antennas,
   the pitch angle of the static attitude (4°, from user_photo_4 and the Dassault
   catapult photo, not from a data sheet).
4. **Markings** follow photos of 3-A-209 (`refs/user/user_photo_3.png`, `user_photo_5.png`):
   "09", "3-A-209", "ARMADA", fin-tip bands, "0759", the anchors on the upper wings (r4; r3 had
   them underneath: the solved camera of user_photo_5 is above the wing),
   the red ejection triangle. Fonts are DejaVu Sans Bold squeezed to 78 %, not the real
   stencil. The serial is 0.35 m further aft than in the photo, because the intake-trunk
   blend smears a projected decal there. Upper-wing markings are unknown and left off.
5. **Not modelled**: stores other than the two drop tanks (added in r4), SEM-specific
   antennas (fin-LE box), the main-gear trailing arm, rivets and stencils. Panel lines are shader bands at regular stations, not geometry.
6. The cockpit is simplified to read through the canopy only: tub, consoles, panel with
   9 instanced dials, coaming, HUD, seat with handle, stick.
7. The level-frame overall length is 14.40 m against the published 14.31 m: the fin-tip
   antenna fairing and tail light overhang the fin trailing edge by 0.09 m. Span 9.66 m
   (+0.6 %) includes the wing-tip nav lights.
8. No game or print variant: the brief asked for renders only.
9. **Alignment gate (r4e): no photo passes.** The skill now accepts parked or in-flight
   photos of the exact variant (moving and bending parts get the photo's own pose or are
   left out), and sets the tolerance to max(0.5 % of the projected bbox diagonal,
   3 x the measured marking precision):
   - `top` (c09) is too small to gate (3 sigma 8.1 px > 1 % of its diagonal, 7.1 px);
   - `ara` (exact, 3-A-209) and `parked` (SEM) were marked 3 times and fail on residuals and edges;
   - the other photos miss by more than 1 % of their diagonal on their best solve, so no marking precision can make them pass.

   So **no photo comparison is valid**:
   - every `refs/DIFFS.md` row is "not re-checked";
   - lighting from shadows (skill 4a2) and the estimated-depth comparison (`depth_compare.py`) were not run.

   **Needed from the user:** at least 3 sharp, high-resolution photos of an Argentine SuE (parked with wings spread, or in level flight): a side, a 3/4 and a top or underside view.

## Errors fixed in revision 3 (r2 → r3; all checked in `out/match/`)
| Previous build | Real aircraft (evidence) | Now |
|---|---|---|
| Long grey needle radome (1.55 m) plus a 0.3 m nose boom; nose 1.2 m too long | Short **black** radome, about 0.7 m, no boom (all photos; r4 found it is a pointed cone, not blunt) | `RADOME_END` 0.70, `se_radome` black, boom removed, small steel tip |
| Cockpit and windscreen 1.21 m too far aft | Windscreen base at about 1.85 m (profile photo, 3-view) | whole cockpit moved forward (`CK_DX = -1.21`) |
| Forward fuselage too deep and too high | Slim nose, straight top line (profile photo, 3-view) | stations 0–3.3 m rebuilt (r3) |
| Intakes 0.56 m tall, boxy, low, light interior, no red lip | Large D intakes 0.86 m tall right under the canopy, red lips, dark inside (user_photo_4, profile) | `INT_Z0/Z1` −0.40/+0.46, D section n = 2.1, stand-off 0.33 m, `se_duct` interior, red lip decal |
| Wing LE sweep about 49°, tip 0.67 m too far aft, tip chord 1.54 m, flat wing | LE 45°, tip chord about 1.85 m, about 3° anhedral (3-view plan and front, Dassault landing photo) | `W_TIP_LE` 9.95, `W_TIP_C` 1.85, `W_DIHEDRAL` −3° |
| Fin LE 53°, tip and TE wrong | LE about 60°, tip fairing pointing forward (3-view, user_photo_4) | fin re-derived from the 3-view; fillet added |
| Tailplane 35 % up the fin, high taper | Tailplane set low on the fin (about 20–26 %) (3-view, user_photo_3/5) | `TP_Z` = fin root + 0.45 m |
| Single nose wheel on a fork, short leg, aircraft level | **Twin** nose wheels on a **trailing link**, long leg, nose-high stance (Dassault photos, user_photo_4) | new trailing-link nose gear, the whole airframe pitched 4° about the main axle |
| Grey upper / white under scheme | 3-A-209 is dark grey all over, undersides included (user_photo_5) | shader keeps panel lines and fading only |
| Serial on the nose, roundels on the intake and wings, 3-A-202 | "09" on the nose, 3-A-209 above the wing root, ARMADA aft, celeste/white fin tip, anchor under the wing (user_photo_3/5) | `decals/make_decals.py` + `render/make_shot.py` |
| Jet pipe and rear fuselage proportions, probe off-centre | pipe exit at 13.35 m, probe on the centreline (3-view, profile photo) | re-anchored |

## Revision 4 changes (each found on a photo | render crop, see `refs/DIFFS.md`)
| Was (r3) | Photos show | Now (r4) |
|---|---|---|
| blunt round radome | pointed straight-sided cone, metal tip, bare-metal ring at the base (6 views) | radome rows rewritten as a cone r ~ x^0.58; `radome_ring` part |
| short probe hump at 1.34-1.86 m | a tube on the nose top from the windscreen to over the radome base | tilted tube 0.66-1.95 m with a web fairing, dark nozzle cap |
| intake cowl bulging behind a recessed lip, mouth hidden, opening about 0.27 m | lip is the widest point, mouth top +0.51 / bottom -0.29 m at x 3.1-3.3 | `INT_X0` 3.20, `INT_Z0/Z1` -0.29/+0.51, lip apex 0.46 m out, duct 5.5 m deep |
| nose wheels 0.30 m apart, under the leg | wheels nearly touching, 0.4 m aft of the leg | `NOSE_TRACK` 0.20, `NOSE_LINK` 0.40 |
| no drop tanks, empty pylons at 2.05 m | two tanks, axes at about +-2.5 m, noses about 2 m ahead of the wing LE (4 solved cameras) | `tank_L/R` 4.5 m × 0.50 m, nose at 5.6 m, pylons moved to 2.50 m |
| (r4c) fin LE swept 60 deg | the measured fin-LE edge angle was off by 3-6 deg in six photos | `FIN_ROOT_LE` 9.22: 65 deg; edge errors now 0.1-0.8 deg (underside 1.8) |
| (r4c) flat fin tip | tip TE corner 0.03-0.23 m above the model in five photos | tip cut rising 0.10 m aft (`FIN_TIP_RISE`), tip fairing follows it |

## Reference matching (skill: matching-reference-photos)
- `refs/SOURCES.md`: every image with URL, licence and variant. `refs/FEATURES.md`: 18
  distinguishing features, each traced to a photo and to the match that checks it.
- **3-view overlays** (`out/match/compare_{side,top,front}.png`, `overlay_*.png`): the
  `--level` variant (same generator, pitch 0) rendered near-orthographic (fov 5° from
  200 m), mapped to the drawing at 60 px/m. Side and plan outlines agree within 1–2 drawing
  pixels (0.06–0.12 m, under 1 % of length) except the main-gear position (the photos
  were followed) and the canopy top (model 0.07 m lower).
- **Solved-camera photo matches and the alignment gate** (`render/photo_match.py`, r4c, gate rules updated in r4d and r4e: see `refs/DIFFS.md`, *How the gate is measured*).
  - **Camera solve**: a Levenberg-Marquardt solve of position, aim, roll and lens:
    - from 5-6 hand-picked landmarks (12x zoom tiles), measured on the GLB;
    - plus the straight edges, found automatically next to the projected model edges and fitted as angle residuals.
  - **Excluded as moving parts**: the all-moving tailplane and the gear in flight.
  - **Gate (r4e)**:
    - any sharp photo, parked or in flight; moving or bending parts are "check" points or use the photo's own pose;
    - at least 6 constraints (landmarks plus measured edges in the fit), at least 1 landmark held out;
    - every fit and held-out landmark within max(0.5 % of the model's on-screen bbox diagonal, 3 x the marking precision);
    - the marking precision is measured: each landmark marked 3 times on fresh 8x tiles (`refs/marks.json`); if 3 x sigma > 1 % of the diagonal the photo is too small to gate;
    - the lens is fixed unless 8 or more landmarks are used;
    - at least 2 edges that are not in the fit, each within 1 deg;
    - renderer check: a small named sphere at each anchor is rendered by Jolteon with `--exr`, and its Cryptomatte centroid must be within 1 px of the projection (`render/pm_<key>_spheres.jolt`).
  - **Gizmo**: 2 m body axes at three anchors, drawn on the photo and on the render.
  - **Outputs**:
    - `out/match/photo_<key>_gate.png`: gizmo, edges, angle table, tolerance and sphere check;
    - `photo_<key>_compare.png` (photo | render | red/cyan blend), `photo_<key>_redcyan.png` and `photo_<key>_overlay.png`;
    - `photo_<key>_ids.npz`: Cryptomatte IDs and depth of the solved view.

  **r4e: none of the 10 photos passes**, so none is compared. Why each fails is in the camera
  table of `refs/DIFFS.md`. In short:
  - `top` is too small to gate;
  - `ara` (exact) and `parked` (SEM) miss the tolerance on landmarks and edges;
  - every other photo misses by more than 1 % of its diagonal on its best solve (in-flight wing flex and tailplane trim, a parked stance different from the posed model, wide-angle lenses, a folded-wing hangar photo of 800 px).
- **Feature crops** (`render/feature_crops.py`, `out/match/crops/<feature>__landing.png`), only from gate-passing photos:
  - **Window**: the model pixels that are visible in the solved view (depth + Cryptomatte from the EXR) and whose 3D point lies in the feature's box. A hidden feature is not cropped.
  - **Render**: path-traced (64 spp) through the same un-rolled camera, with `lens=` and `shift=` and no frame above 4096 px.
  - **Panels**: the de-rolled photo | the render | a 50/50 blend.
  - **Findings**: `refs/DIFFS.md`.
- **Depth images of the critical parts (r4d, skill 4d)**: `render/depth_views.py` writes `out/match/depth/<part>/`, model only. Each part has 3 close views (into / along / across) and the sweep views where it is seen, each as render | shaded relief | normal map | iso-depth contours. The parts are ranked in `refs/FEATURES.md`, the observations are in `refs/DIFFS.md`.
- **Folded, clean variant (r4d)**: `gen_super_etendard.py --folded --clean` (`out/match/parked_fc_split.glb`): outer wings folded 100 deg, no pylons or tanks, as 3-A-204 in c13.
- **Sweep**: `out/match/sweep_sheet.png` (`render/sweep_sheet.py`).
  - **Views**: 8 azimuths × 2 elevations, plus straight port, starboard, front, rear, top and bottom.
  - **Framing**: each view is framed tight, with the lens computed from the model's vertices to 88 % fill.
  - **Pairing**: each view sits next to the nearest reference photo. Views with no photo within 30 deg are marked as gaps: rear low, starboard, rear high, front-starboard high, straight starboard, rear, top and bottom.
- **Before / after**: `out/compare_before_after_3view.png` (old and new model over the
  same 3-view) and `out/compare_before_after_finals.png`.

## Measured vs reference
| Quantity | Reference | Model | Source |
|---|---|---|---|
| Length (level, incl. fin-tip fairing) | 14.31 m | 14.40 m | [W] |
| Span | 9.60 m | 9.66 m (incl. nav lights) | [W] |
| Height (posed, on gear) | 3.86 m | 3.88 m | [W] |
| Wing area (trapezoid to centreline) | 28.4 m² | 28.4 m² | [W] |
| Wing LE sweep | 45° | 45° | [W, 3V] |
| Wing anhedral | about 3° | 3° | [3V front, P] |
| Fin LE sweep | about 60° | 59.8° | [3V] |
| Static attitude | nose-high | 4.0° | [P] |
| Lowest vertex | on the floor | 0.002 mm (tyre_nose_L) | gate |

## Files
| File | Role |
|---|---|
| `params.py` | every dimension with its source tag (`[W]` data sheet, `[3V]` drawing, `[P]` photo, `[A]` assumed) and the pose (`to_world`, `dir_world`) |
| `materials.py` | the only material library (`LIB`, 20 entries) and its physics gate |
| `gen_super_etendard.py` | generator → `super_etendard.sculta` (`--level` for the matching variant) |
| `decals/make_decals.py` | procedural markings (PNG) |
| `render/glb_post.py` | GLB gate, splits multi-material nodes into `<part>__<material>`, tyre/floor contact check (`--no-contact` for the level variant) |
| `render/make_shot.py` | writes `render/<shot>.jolt` (hero, profile, rear, cockpit); shader and decals in the posed frame |
| `render/make_match.py`, `compare.py`, `photo_match.py`, `feature_crops.py`, `sweep_sheet.py`, `depth_views.py`, `before_after.py` | reference matching and comparison sheets |
| `refs/DIFFS.md` | photo vs render differences, causes, fixes and re-checks |
| `build.sh`, `build_check.sh` | full build / quick geometry + 3-view iteration |
| `out/super_etendard.glb` | assembled, posed model (Y-up glTF, metres) |
| `out/final_*.png` | final renders, 1600 × 1067, 192 spp, path traced, strict on |
| `out/before/` | the previous build's finals, generator and parameters, for comparison |

## Construction (108 nodes: 90 parts + 18 instances)
- **Fuselage**: lofted superellipse sections; separate black radome with a 1.5 mm seam;
  open-top cockpit cut with a tub stepped in three widths (the nose is only 0.44 m
  wide at the sill under the windscreen); two D intakes on 6 mm splitter plates 5 cm off the
  skin, ducts 1.4 m deep in dark `se_duct`; trunk fairings blending into the side by
  7.6 m; sooted jet-pipe bore; two DEFA gun troughs; nose-gear bay.
- **Canopy**: 8 mm acrylic windscreen and canopy shells, painted arches, sill rails,
  opaque aft fairing, 0.5 mm gaps.
- **Wing, per side**: droop LE, dog-tooth either side of the fold (3.90 m), inner box and
  folding outer panel, double-slotted flap and aileron in cove gaps, tip cap, nav
  light, inner pylon at 2.50 m carrying a 4.5 m drop tank; 3° anhedral.
- **Tail**: fin with dorsal fillet and the acorn fairing at the low tailplane junction,
  rudder, fin-tip antenna fairing with tail light, all-moving tailplanes with elevators.
- **Gear**: main legs with chrome pistons, axle, hub, torque links, side brace and leg
  door; **twin-wheel trailing-link nose gear** (strut, piston, link with knuckle and
  axle, shock/catapult tube, two bay doors). The airframe is pitched 4° nose-up about
  the main axle; the nose axle height is solved so all four tyres touch z = 0.
- **Details**: chin pitot, radome tip and bare-metal radome ring, refuelling-probe tube on
  the nose top,
  stowed hook, blade antennas, red beacon.

## Materials and paint
20 library entries; `metallic` is 0 or 1, metals sit inside the measured F0 table,
dielectric albedo stays within 0.03–0.9 sRGB (`materials.check_lib()`); `se_nozzle` is
flagged as a tinted metal without a reference photo. The paint shader adds panel-line
bands and a slow domain-warped fade on top of the material grey; it runs in the level
body frame (`x cos a − z sin a`) so the lines stay perpendicular to the pitched fuselage,
and it **modulates** `base` because Jolteon runs `shader=` after the decals. Decal
positions are computed in the body frame and posed with the same `P.to_world`.

## Verification
- `sculta eval --strict`: 90 parts + 18 instances, all `WT=ok`. Bevel clamps on
  `seat_frame`, `mlg_axle_*`, `nlg_link` are cosmetic.
- GLB gate: 108 nodes match the generator's part list, 18 library materials in use, every
  primitive has one, metallic ∈ {0, 1}; lowest vertex 0.002 mm above the floor.
- `sculta lint --json` (`out/sculta_lint.json`), accepted findings:
  - `THIN_WALL canopy_glass`: the 8 mm acrylic is deliberate.
  - `PART_INTERSECTION` (84): roots and fittings sunk into **solid** parts: wing, fin,
    tailplane, pylon and slat roots, pylon feet in the drop tanks, gear struts, braces, links, hubs in tyres, door
    hinges, antennas, beacon, nav lights, pitot, probe, hook, radome tip and radome
    seat, windscreen base in the skin, dial bezels, HUD, and the edges of the coaming,
    consoles and stick buried in the tub walls/floor. None crosses a thin skin into a
    visible cavity (checked in the cockpit final).
  - `GRAZING_GAP` (17): deliberate 0.5–2 mm seams between canopy pieces and around the
    gear links. Sculta's window is 5e-4 × the pair's
    bounding-box diagonal, several millimetres at this scale.
- Renders: each shot was probed at 480 × 320 with the final 192 spp and strict on
  (noise_p95 0.058–0.074) before the finals. The first profile final failed CLIP by
  1 px and was re-framed (fov 21.5° → 22.5°); a cockpit-tub hole under the windscreen
  seen in the first cockpit final was fixed and all four finals were rendered again; every final was viewed in full and in crops.
  The finals use `dark_field=true` (dark cyclorama; the previous build showed by A/B
  that the flag changes the noise metric, not the image).

## Rebuild
```bash
./build_check.sh       # geometry + level variant + 3-view sheets (~10 s)
./build.sh             # + lint, photo matches, sweep, final scenes (~1 min)
./build.sh --renders   # + 4 finals and the before/after sheet (~1-1.5 h CPU)
```
