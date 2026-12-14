# Photo vs render differences (revision 4d, updated alignment gate)

Skill: matching-reference-photos, as updated for r4d. The skill now asks for:
- gate-passing photos parked, on the ground and at rest, of the exact variant, at least 3 of them (section 1);
- a lens fixed unless 8 or more landmarks (4.1);
- gating only on edges not in the camera fit (4a.2);
- a limit of 0.5 % of the on-screen bbox diagonal (4a.3);
- lighting solved from shadows (4a2);
- depth images per critical part (4d).

**Result of r4d: no photo passes the gate.** As the skill requires, **no photo is compared**:
- the r4c crops of `landing` are superseded (moved to `out/match/crops/_superseded_r4c/`);
- `out/match/crops/index.json` lists every photo as "not compared";
- every photo-based row below is **not re-checked**.

The replica is **not done**. What would close it is listed under *Photos needed*.

## How the gate is measured (`render/photo_match.py`)
- **Landmarks:**
  - Picked on 8-12x zoom tiles.
  - Their 3D position is measured on the GLB the photo is rendered with:
    - level or level gear-up for in-flight photos;
    - posed for parked ones;
    - `out/match/parked_fc_split.glb` for c13: posed, outer wings folded 100 deg, no pylons or tanks.
  - Parts in another pose are "check" points, not fitted: the all-moving tailplane and the gear in flight.
- **Lens:** fixed unless 8 or more landmarks (fit + held out) are used. A photo that frees it with fewer fails.
- **Edges** (wing LE inboard/outboard of the dogtooth, fin LE above the fillet, fin TE):
  - detected automatically next to the projected model edge;
  - 24 sub-pixel gradient-peak samples and a robust line fit;
  - **no edge is in the camera fit in r4d**, so every listed edge is an independent check;
  - at least 2 edges within 1 deg are needed.
- **Limit:** 0.5 % of the diagonal of the model's projected bounding box with the solved camera (`bbox_diag_px` in `out/match/photo_match.json`).
- **Renderer check:**
  - each anchor is projected;
  - the nearest rendered model pixel and its depth point are compared with the anchor;
  - required: at most 1 px and at most 0.10 m.
  - It passes on every photo (0.08-0.92 px) except `profile` (degenerate camera) and `underside` (one anchor at 1.07 px). So the projection is the renderer's.
- **Sheets:**
  - `out/match/photo_<key>_gate.png`: gizmo on photo and render, the edge table, eligibility.
  - `out/match/photo_<key>_compare.png`: photo | render | **red/cyan blend**, photo red and render cyan, grey where they agree.
  - `out/match/photo_<key>_redcyan.png`: the blend alone.

## Cameras and the gate

| Key | Photo | Variant / state | Eligible (sec. 1) | Landmarks fit + held | Lens | Fit RMS | Held out | Limit (0.5 % of bbox diag) | Worst | Edges (photo - model, deg) | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `c13` (new) | `commons/c13.jpg`, 800 x 478 | **exact SuE 3-A-204, parked in a hangar, wings folded** | yes | 7 + 1 | free (8) | 21.8 px | fin_tip_te 16.1 | 3.9 px | 33.9 (canopy_top) | fin_le -2.21, fin_te -5.20, wing_le_in_port +1.20 | **FAILED** (see below) |
| `parked` | `user/user_photo_4.png` | SEM (sister), parked, telephoto | yes | 6 + 1 | free with 7: not allowed | 7.4 px | fin_tip_te 9.7 | 5.5 px | 9.7 | fin_le +0.72, fin_te -1.82, wing LE not found | **FAILED** |
| `museum34` | `aatlse_sem_04.jpg` | SEM museum (sister), night, wide angle | yes | 6 + 1 | free with 7: not allowed | 17.9 px | main_wheel_contact_port 40.6 | 4.6 px | 40.6 | fin_le -1.06, wing_le_out_stbd +1.99 | **FAILED** |
| `landing` | `da_DA00018383_Si.jpg` | SEM (sister), landing | **no**: in flight | 5 + 1 | free with 6 | 3.3 px | fin_tip_le 8.8 | 7.4 px | 8.8 | fin_le -0.07, wing_le_out_stbd +1.15 | FAILED (passed in r4c with the old 0.5 %-of-length limit and fitted edges) |
| `ara` | `user/user_photo_3.png` | exact 3-A-209, banked turn | **no**: in flight | 5 + 0 | free with 5 | 1.9 px | none | 3.1 px | 2.9 | wing_le_in_port -1.09, fin_le -1.69 | FAILED |
| `underside` | `user/user_photo_5.png` | exact 3-A-209, banking | **no**: in flight | 5 + 1 | fixed 3.9 | 4.3 px | wing_tip_te_port 57.6 | 4.1 px | 57.6 | fin_le -2.33, wing_le_out_stbd -3.36, wing_le_in_stbd -1.16 | FAILED |
| `top` | `commons/c09.jpg` | exact (3-A-204, 1982), in flight | **no** | 5 + 1 | free with 6 | 5.0 px | fin_tip_te 6.9 | 3.5 px | 6.9 | +4.61, +6.73, +1.35, +1.45 | FAILED |
| `rear34` | `commons/c01.jpg` | exact (3-A-211), touch-and-go | **no** | 5 + 1 | free with 6 | 12.6 px | 18.6 | 4.8 px | 19.2 | fin_le +0.61, fin_te -15.43 (flag band), wing_le_out_stbd +1.16 | FAILED |
| `side` | `commons/c04.jpg` | exact (3-A-207), deck pass | **no** | 5 + 0 | free with 5 | 14.3 px | none | 4.0 px | 25.8 | fin_le -0.18, fin_te -4.66 | FAILED |
| `profile` | `aw_photo_02.jpg` | SuE (Aeronavale), in flight | **no** | 3 + 0 | fixed 2.8 | - | - | 3.6 px | - | fin_le -1.14, fin_te +15.9 | FAILED (3 landmarks) |

**Why c13 fails** (the only exact-variant photo of an aircraft at rest that shows more than the nose):
- **It is too small to pick to the limit.** At 800 x 478 px the limit is 3.9 px; the fin-tip and canopy picks are good to about 2-3 px only.
- **The wings are folded**, so no wing-tip landmarks. A folded variant of the model was built for it (`--folded --clean`).
- **The main gear is hidden** in shadow behind bomb trolleys.
- **The tyre contacts and the nose hub do not fit a level camera.** The camera roll is held at 0 because the hangar wall seams are vertical. The fit then leaves 25-34 px on the nose wheel, windscreen and canopy. So the posed stance (4 deg nose-up, nose leg length) does not match this airframe at rest, or the floor is not level.
- **Airframe only, in the body frame,** with the gear excluded (gear pose = a moving part): rms 6.5 px. The canopy top is still 12 px (about 0.25 m) **higher in the photo** than on the model, and the fin-tip rear 14 px. These are **leads, not fixes**: the camera did not pass.

Other exact-variant photos looked at in r4d:
- `commons/c05.jpg` (3-A-213 on USS Ronald Reagan) is a touch-and-go: nose wheel off the deck, smoke at the main wheels. Not eligible.
- `commons/c10.jpg` (Espora, ground) is a wide-angle nose close-up with too few rigid landmarks spread in depth.
- Wikimedia (API and upload server) answered HTTP 429 for the whole session.
- airhistory.net and airfighters.com (static-display photos of 3-A-202 / 0752 at Espora) answered 403.

## Photos needed (skill: ask the user)
At least **3 sharp, high-resolution photos of an Argentine Navy Super Etendard parked on its gear, wings spread**. Ideally:
1. a straight or near **side view**;
2. a **3/4 front** or **3/4 rear** view from about 1.5-2 m height;
3. a **top or underside** view, for example from a tower, a ladder or a crane.

Static-display photos of 3-A-202 at Base Comandante Espora (Naval Aviation Day) or of museum airframes would do. Photos with the whole aircraft in frame and the wing tips, fin tip, wheels and jet pipe visible are best.

## Lighting from the photo (4a2)
Not solved. The skill solves the light only for photos that passed the gate, and none did.

`depth_compare.py` (4d, estimated photo depth) was not run for the same reason. Its environment is set up and tested: Depth-Anything-V2-Large on CPU, in a scratch venv.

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
| c3 canopy | A low canopy with vertical sides and a sharp crease along the top, sitting on a flat sill ledge. The rear fairing is a flat-topped box. | c13 airframe-only fit: canopy top about 0.25 m higher in the photo. The real canopy is a taller, rounder hood. Lead. |
| c4 fin | Flat-plate sides, sharp LE and TE. The tip is a long pod-like fairing. The rudder is an inset outline. | The Argentine fin tip is a rounded cap with celeste/white bands. The c13 fin-tip rear sits 14 px off. Lead. |
| c5 wing root / trunk | The intake trunk is a straight, near-cylindrical tube along the fuselage side. It meets the wing upper surface along a hard intersection line, with no fillet. | Photos show a blended root. Not re-checked. |
| c6 dogtooth / fold | The dogtooth is a clean step in the LE. The fold line shows only as a panel gap (the folded variant works: `parked_fc`). | - |
| c7 tailplane / acorn | A thin flat tailplane through a bullet fairing on the fin. | Not re-checked. |
| c8 jet pipe | The rear fuselage ends in a **thick flat annular face**. The nozzle barely protrudes: no visible pipe length aft of the skin. | FEATURES row 9 says the pipe protrudes past the rear fuselage. Likely too short or too flush. |
| c9 nose gear | A plain vertical cylinder strut with a horizontal cross tube, a straight diagonal link and flat door plates. The bay is a deep dark cut. | The real leg is a trailing-link unit with a slimmer, stepped leg and a lightened door. Not re-checked. |
| c10 tank / pylon | The pylon is a thin flat plate with no aerofoil fairing. The tank (a long ogive with a tapered tail) hangs with a clear gap under the wing, and that plate is the only link. | The r4c (SEM) crop showed the tank close under the wing on a short faired pylon. Not re-checked. |

## Model changes in r4d
| Change | Why | Effect on the default model |
|---|---|---|
| `--folded` (outer panels folded `W_FOLD_DEG` = 100 deg about the hinge at y = +-3.90 m) and `--clean` (no pylons or tanks) switches in `gen_super_etendard.py` | to render c13 (3-A-204 parked with folded wings and no stores) in its own configuration | none: the default build is unchanged (`build_check.sh`: check ok) |

The r4c fin changes (LE 65 deg, tip rise 0.10 m) were measured on cameras that do not pass the r4d gate. They are kept but are **not re-checked**. In r4d's independent edge checks the fin LE reads:
- -1.06 to +0.72 deg on parked / museum34;
- -2.2 deg on c13.

## r4c and r4 rows now not re-checked
All rows of the r4c table (from the `landing` crops) and the r4 rows listed in r4c return to **not re-checked**: their photos are not eligible or fail the gate. They remain the best current descriptions and are kept below as open items:
1. Radome base ring and disk too large / too bright (SEM crop).
2. Canopy glass dark and speckled at 64 spp, frames thick (material issue, path tracer).
3. Intake mouth too short and set aft, no rake, no splitter slot, lower lip too high (SEM crop). The r4d depth images agree that the mouth is shallow.
4. Drop tanks: the SEM's are bigger and hang closer under the wing. The model pylon is a plain plate (SEM crop, shape not comparable).
5. Main gear in the model: a straight strut, not the trailing arm of `aa_main_gear.png`.
6. Not re-checked from r4: the intake lip position, the nose-gear track and link, the tank station, the upper-wing anchors, the planform and the rear 3/4 outline.
7. Still open: the canopy rear step, the SEM fin-LE antenna box, and the panel lines drawn as shader bands.
