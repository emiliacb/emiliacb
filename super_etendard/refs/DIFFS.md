# Photo vs render differences (revision 4f: camera error instead of a gate, fixes in the same round)

Skill: matching-reference-photos, as updated for r4f (15-12, 02:35). Changes against r4e:
- **no pass/fail gate**: each photo's camera is solved as well as possible and its **camera error** is printed (landmark residuals, held-out marked, edge angles, gizmo, sphere check); a difference counts as a model error only when it is **clearly larger than the camera error near that part** (4a.3);
- **fix in the same round what you can see**, starting with the critical parts, and show before/after crops (4b);
- sister-variant-only comparisons no longer block: compare the shared shapes and leave the exact-variant rows open.

**Result of r4f:** 4 photos compared (`ara` and `underside` of 3-A-209, `parked` and `landing` of the SEM); **3 model changes** (jet pipe, windscreen, pipe material), each with before/after crops; one r4e lead retracted (intake). The replica is still **not done** (rows open below; lighting not solved; markings missing in the match renders).

## Cameras and camera error (`out/match/photo_<key>_gate.png`, `photo_match.json`)
Per photo: landmarks fit + held out (marks of `refs/marks.json` where measured), lens, fit RMS, held-out residual, independent edge differences, renderer check (largest Jolteon sphere centroid vs projection). Photos with a fit RMS above 1 % of the length are not compared: every difference would be inside their camera error.

| Key | Variant / state | Landmarks fit + held | Lens | Fit RMS | Held out (px) | Edges not in the fit (deg) | Sphere check | Use |
|---|---|---|---|---|---|---|---|---|
| `ara` | exact 3-A-209, banked turn | 4 + 1 | fixed 2.000 deg vfov | 3.69 px = 0.53 % | fin_tip_te 2.4 | wing_le_in_port -5.05, fin_te -9.50 | 0.395 px | **compared** |
| `profile` | SuE (Aeronavale), in flight | 3 + 0 | fixed 2.800 deg vfov | - | - | fin_le -1.14, fin_te +15.87 | 2 spheres hidden | not compared (3 landmarks: no camera) |
| `parked` | SEM (sister), parked | 5 + 1 | fixed 7.500 deg vfov | 7.93 px = 0.72 % | fin_tip_te 2.3 | fin_te -0.79, wing_le_out_port not found | 0.311 px | **compared** |
| `underside` | exact 3-A-209, banking, from below | 5 + 1 | fixed 3.900 deg vfov | 4.33 px = 0.53 % | wing_tip_te_port 57.6 | fin_le -2.33, wing_le_out_stbd -3.36, wing_le_in_stbd -1.16 | 0.162 px | **compared** |
| `museum34` | SEM museum, night, wide angle | 6 + 1 | free (7 landmarks) | 17.95 px = 1.94 % | main_wheel_contact_port 40.6 | fin_le -1.06, wing_le_out_stbd +1.99 | 0.124 px | not compared (camera error > 1 % of length) |
| `landing` | SEM (sister), landing | 5 + 1 | free (6 landmarks) | 3.26 px = 0.22 % | fin_tip_le 8.8 | fin_le -0.07, wing_le_out_stbd +1.15 | 0.255 px | **compared** |
| `top` | exact 3-A-204, in flight, from above | 5 + 1 | free (6 landmarks) | 5.51 px = 0.78 % | fin_tip_te 30.1 | wing_le_out_port +1.23, wing_le_out_stbd -1.66, wing_le_in_port -3.68, wing_le_in_stbd +6.24 | 0.274 px | too small: features/paint only |
| `rear34` | exact 3-A-211, touch-and-go | 5 + 1 | free (6 landmarks) | 12.62 px = 1.33 % | wing_tip_te_stbd 18.6 | fin_le +0.61, fin_te -15.43, wing_le_out_stbd +1.16 | 0.214 px | not compared (camera error > 1 % of length) |
| `side` | exact 3-A-207, deck pass | 5 + 0 | free (5 landmarks) | 12.06 px = 1.5 % | - | fin_le +0.11, fin_te +11.65 | 0.246 px | not compared (camera error > 1 % of length) |
| `c13` | exact 3-A-204, hangar, wings folded | 7 + 1 | free (8 landmarks) | 21.8 px = 2.78 % | fin_tip_te 16.1 | fin_le -2.21, fin_te -5.20, wing_le_in_port +1.20 | 0.388 px | not compared (camera error > 1 % of length) |

Camera error **near each part** is printed on every crop (the residuals of the 3 nearest fitted / held-out landmarks, also in cm): `out/match/crops/<feature>__<photo>__before.png` and `__after.png`, index in `out/match/crops/index__before.json` / `index__after.json`. Typical: 4-6 px (6-9 cm) on `ara` and `underside`, 6-9 px (6 cm) on `landing`, 6-13 px (6-11 cm) on `parked`. The underside held-out wing tip (57.6 px) is a wing tip under load in a banked turn and was not used to judge any part.

## Differences (skill 4b)
Rows that rely on a sister variant (SEM) say so. "Before / after" are the crops named above.

| Feature, photo | What the photo shows | What the render shows | 3D cause | Fix | Re-checked |
|---|---|---|---|---|---|
| **c8 jet pipe** - `underside` (exact), `side` (exact, weak camera), `parked`/`landing` (SEM) | A separate, near-black tube standing well out of the rear fuselage; the skin tapers and ends around it. | Before: the skin runs to the exit, leaving an 8 cm flat annular face round a light steel ring; the pipe-exit check point lands 24 px (0.36 m) **forward** of the photo's, against 5.8 px camera error near it; `side` agrees (0.28 m). | The nozzle ended flush with the skin at `FUS_END`. | `PIPE_EXT` = 0.40 m: a slightly convergent tube past the skin, exhaust cone moved back with it; `se_nozzle` changed to a dark oxide (was bright stainless). | After: the pipe reads as a dark protruding tube (`f09_rear_fuselage_pipe__after.png`); underside residual 24 -> 10.3 px, side 8.5 -> 7.6 px, side fit RMS 14.3 -> 12.1 px. **Still open:** in `underside` the photo's exit sits lower or is larger by about 0.1 m; `side` does not confirm that direction, so not changed. |
| **c3 windscreen** - `ara`, `underside` (exact), `parked`, `landing` (SEM) | A flat front panel and two flat side panels with heavy frames; the corner frames run from the base up to the arch and converge upward; in profile the front panel is a straight rake. | Before: a smooth bubble with the same round section as the canopy and no corner frames. | The windscreen was lofted from the canopy section (superellipse n = 2.25). | `ws_n`: section exponent 5 at the base easing to 2.25 at the bow (flat-sided panels); `CANOPY` 2.04 / 2.29 m moved onto a straight rake; corner posts 20 x 14 mm converging from 85 % to 55 % of the half-width. | After (`f03_canopy__after.png`): framed panels now read in all 4 photos. **Still open:** the photo's front panel is flatter near the top and the windscreen narrower there; the glass reads speckled at 64 spp. |
| **c2 intake** - `parked`, `ara`, `landing` | D intake, lip ends at the splitter top and bottom. | r4e reported the lip 0.25 m off. | **Retracted.** Triangulated on the splitter plane, the photo's lip/splitter junctions are at z = 0.45-0.47 (top) and -0.27/-0.31 (bottom) m from the FRL, x = 3.03-3.19 m; the model has 0.51 / -0.29 m and 3.20 m. That is within 5 cm, under the camera error. The r4e residual came from the shape-check points (`intake_top/bot_*` at abs(y) = 0.70, the outer lip), not where the photo was marked (the splitter junction). | none | Lip paint (red on the SEM, a light ring on 3-A-209) is not compared: the match renders carry no markings. |
| Drop tank / pylon - `ara` (exact) | Tank close under the wing on a short swept pylon, slimmer, a small tail fin. | Tank about 0.25 m lower on a tall boxy pylon. | Pylon height / `TANK_DZ`. | **Not changed:** `parked` (SEM, other tanks) shows a gap like the model's, and the `ara` camera is rolled 23 deg with 4 landmarks, so lateral and vertical mix there. Open; a straight side photo of 3-A-209 with tanks would settle it. | open |
| Radome base ring - `parked`, `landing`, `ara`, `underside` | No bright ring in `parked`, `landing`, `ara`; a thin pale seam in `underside`. | A wide bright metal ring. | Ring width and material. | **Not changed:** the two exact-variant photos disagree (none / pale seam). Open; ask the user. | open |
| Nose gear - `parked` (SEM) | A large machined leg casting with a forward torque link, the twin wheels close together under it. | A plain cylinder with a cross tube; wheels further apart and lower (contact 12.7 px = 11 cm). | Leg and wheel track. | **Not changed:** 11 cm is not clearly larger than the camera error near it (6-13 px), and the SEM gear may differ. Open. | open |
| Refuelling probe - `parked`, `landing` (SEM) | A small rounded cap on a slim fairing. | An open black tube end on a bulky housing. | Probe tip geometry. | Not changed (small, sister variant). | open |
| Fin markings - `ara`, `underside` (exact) | Celeste and white tip bands, "0759". | Grey: the match renders use the level GLB without decals. | Pipeline: no markings in match renders. | Not done this round. | open |

## Lighting from the photo (4a2)
Not solved for the compared photos:
- `parked` is overcast, with soft shadows and no caster/shadow pairs that can be marked: it needs an overcast environment, not a sun;
- `ara`, `underside` and `landing` are in flight: no ground shadows, and the body shadows are too soft or small at this resolution.

The crops are lit with the generic lit environment of `photo_match.py`, so shading is not compared; the rows above rest on shapes, edges and positions. `depth_compare.py` was not run: it needs a render lit like the photo and with the same markings, and neither is in place.

## Photos needed (skill: ask the user)
At least **3 sharp, high-resolution photos of an Argentine Navy Super Etendard** (ideally 2000 px or more across, so that 3 x the marking precision stays far under 1 % of the aircraft's diagonal). Parked with the wings spread is best; level flight also works now, but then the wing tips and the tailplane are left out of the fit. Ideally:
1. a straight or near **side view**;
2. a **3/4 front** or **3/4 rear** view from about 1.5-2 m height;
3. a **top or underside** view, for example from a tower, a ladder or a crane.

Static-display photos of 3-A-202 at Base Comandante Espora (Naval Aviation Day) or of museum airframes would do. The whole aircraft in frame, with the wing tips, fin tip, canopy frame, wheels and jet pipe visible, is best. The original files with EXIF (focal length) would let the lens be fixed from data instead of a scan.

## Depth images of the critical parts (4d), model only
`out/match/depth/<part>/`, generated by `render/depth_views.py`. Each part has:
- 3 close views (`close_into_*`, `close_along_*`, `close_across_*`), each a panel of render | shaded relief | normal map | iso-depth contours (cm step printed);
- `sweep_views.png`: the same 4 images cropped from every sweep view where the part shows (14-20 views per part).

The critical parts are ranked in `FEATURES.md` ("Critical parts").

What the depth images show of the model's form. These are **model observations, not yet compared to a photo**: each needs a gate-passing photo to close.

| Part | Form in the depth images | Suspected difference to check against photos |
|---|---|---|
| c2 intake (port) | The mouth is a nearly flat face close to the lip: the contours run straight across it, so the duct does not go deep. The splitter is a flat vertical plate. The lip edge is ragged (stepped) in relief and normals. The cowl shows horizontal facet bands. | The real mouth is a deep dark D duct with a smooth, rounded red lip (r4c photo row 4: taller, raked). A shallow mouth and a stepped lip read wrong in any front 3/4 view. |
| c1 radome / nose | The cone is pointed with straight sides. The steel ring is a raised band with a step at both edges. The fuselage just behind the ring is wider than the cone base. The probe tube stands clear on top. | The r4c (SEM) crop showed no bright ring and a fuselage narrowing behind the cone: the ring step and the width jump are likely too large. |
| c3 canopy | (r4f: the windscreen is now flat-panelled with corner posts, see the differences table; the rest below is unchanged) A low canopy with vertical sides and a sharp crease along the top, sitting on a flat sill ledge. The rear fairing is a flat-topped box. | c13 airframe-only fit: canopy top about 0.25 m higher in the photo. The real canopy is a taller, rounder hood. Lead. |
| c4 fin | Flat-plate sides, sharp LE and TE. The tip is a long pod-like fairing. The rudder is an inset outline. | The Argentine fin tip is a rounded cap with celeste/white bands. The c13 fin-tip rear sits 14 px off. Lead. |
| c5 wing root / trunk | The intake trunk is a straight, near-cylindrical tube along the fuselage side. It meets the wing upper surface along a hard intersection line, with no fillet. | Photos show a blended root. Not re-checked. |
| c6 dogtooth / fold | The dogtooth is a clean step in the LE. The fold line shows only as a panel gap (the folded variant works: `parked_fc`). | - |
| c7 tailplane / acorn | A thin flat tailplane through a bullet fairing on the fin. | Not re-checked. |
| c8 jet pipe | r4d: the rear fuselage ended in a thick flat annular face and the nozzle barely protruded. **r4f: fixed** (0.40 m protruding pipe, see the differences table). | Re-checked in the `underside` crops. |
| c9 nose gear | A plain vertical cylinder strut with a horizontal cross tube, a straight diagonal link and flat door plates. The bay is a deep dark cut. | The real leg is a trailing-link unit with a slimmer, stepped leg and a lightened door. Not re-checked. |
| c10 tank / pylon | The pylon is a thin flat plate with no aerofoil fairing. The tank (a long ogive with a tapered tail) hangs with a clear gap under the wing, and that plate is the only link. | The r4c (SEM) crop showed the tank close under the wing on a short faired pylon. Not re-checked. |

## Model changes in r4f
See the differences table: `PIPE_EXT` (params.py), `ws_n` and `windscreen_post_L/R` (gen_super_etendard.py), `CANOPY` 2.04 / 2.29, `se_nozzle` (materials.py). `build_check.sh`: check ok.

## Model changes in r4e
None to the geometry: with no gate-passing photo, the skill gives no valid comparison to act on, and the leads above disagree with each other (canopy) or come from a sister variant on a failed camera (intake). r4e changed only the gate (`render/photo_match.py`: sphere/Cryptomatte renderer check, marking precision, tolerance rule, fixed lenses for `ara` and `parked`, the mislabelled `parked` starboard main wheel removed) and the sheets.

## Model changes in r4d
| Change | Why | Effect on the default model |
|---|---|---|
| `--folded` (outer panels folded `W_FOLD_DEG` = 100 deg about the hinge at y = +-3.90 m) and `--clean` (no pylons or tanks) switches in `gen_super_etendard.py` | to render c13 (3-A-204 parked with folded wings and no stores) in its own configuration | none: the default build is unchanged (`build_check.sh`: check ok) |

The r4c fin changes (LE 65 deg, tip rise 0.10 m) were measured on cameras that do not pass the r4d gate. They are kept but are **not re-checked**. In r4d's independent edge checks the fin LE reads:
- -1.06 to +0.72 deg on parked / museum34;
- -2.2 deg on c13.

## r4c and r4 rows still not re-checked
All rows of the r4c table (from the `landing` crops) and the r4 rows listed in r4c return to **not re-checked**: their photos are not eligible or fail the gate. They remain the best current descriptions and are kept below as open items:
1. Radome base ring and disk too large / too bright (SEM crop).
2. Canopy glass dark and speckled at 64 spp, frames thick (material issue, path tracer).
3. Intake mouth too short and set aft, no rake, no splitter slot, lower lip too high (SEM crop). **r4f: the lip position is within 5 cm of three photos (triangulated); the mouth reads black in path-traced crops.** Only the lip paint remains open.
4. Drop tanks: the SEM's are bigger and hang closer under the wing. The model pylon is a plain plate (SEM crop, shape not comparable).
5. Main gear in the model: a straight strut, not the trailing arm of `aa_main_gear.png`.
6. Not re-checked from r4: the intake lip position, the nose-gear track and link, the tank station, the upper-wing anchors, the planform and the rear 3/4 outline.
7. Still open: the canopy rear step, the SEM fin-LE antenna box, and the panel lines drawn as shader bands.
