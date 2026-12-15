# Photo vs render differences (revision 4e, alignment gate with measured marking precision)

Skill: matching-reference-photos, as updated for r4e. Changes against r4d:
- gate photos may be parked **or in flight** (section 1); moving or bending parts (gear, all-moving tailplane, wing tips under load) get the photo's own pose or are left out of the fit;
- tolerance = max(0.5 % of the projected bbox diagonal, 3 x marking precision), with the precision **measured** by marking every landmark 3 times on fresh 8x crops; a photo with 3 x sigma > 1 % of its diagonal is too small to gate (4a.3);
- renderer check with small named spheres rendered by Jolteon and their Cryptomatte centroids (4a.1), not through rendered depth;
- `depth_compare.py` now picks its own framing.

**Result of r4e: no photo passes the gate.** As the skill requires, **no photo is compared**:
- `out/match/crops/index.json` lists every photo as "not compared";
- every photo-based row below is **not re-checked**.

The replica is **not done**. What would close it is listed under *Photos needed*.

## How the gate is measured (`render/photo_match.py`)
- **Landmarks:**
  - 3D position measured on the GLB the photo is rendered with (level, level gear-up, posed, or `parked_fc` for c13).
  - Marked 3 times per landmark on fresh 8x tiles with a random window offset and no earlier marks shown (`refs/marks.json`); the fit uses the mean, sigma = RMS of the per-axis standard deviations. Measured for `top`, `ara` and `parked` (see below for why not the others).
  - "check" points (not fitted): the all-moving tailplane in flight, the gear in flight, shape points (intake lip, windscreen base).
- **Lens:** fixed unless 8 or more landmarks are used. r4e fixes `ara` at 2.0 deg and `parked` at 7.5 deg vfov, the best RMS of a lens scan (`fov_why` in the photo table).
- **Fit size:** landmarks plus edges in the fit >= 6, at least 1 landmark held out.
- **Edges** (wing LE inboard/outboard of the dogtooth, fin LE, fin TE): 24 sub-pixel gradient-peak samples and a robust line fit next to the projected model edge. An edge in the fit (`fit_edges`) is not gated; at least 2 other edges within 1 deg are needed.
- **Tolerance:** max(0.5 % of `bbox_diag_px`, 3 x `marking_sigma_px`) in `out/match/photo_match.json`.
- **Renderer check (new):** `render/pm_<key>_spheres.jolt` puts a sphere about 3 px across at each anchor; Jolteon renders it with `--exr`; the Cryptomatte centroid of each sphere is compared with the projection. Result: 0.01-0.39 px on 9 photos; on `profile` two spheres are hidden from its degenerate camera. All values are in `photo_match.json` (`renderer_check`).
- **Sheets:**
  - `out/match/photo_<key>_gate.png`: gizmo on photo and render, edge table, tolerance rule, sphere check;
  - `out/match/photo_<key>_compare.png`: photo | render | red/cyan blend (photo red, render cyan, grey where they agree);
  - `out/match/photo_<key>_redcyan.png`: the blend alone.

## Cameras and the gate

**A bound that follows from the tolerance rule.** The tolerance is never more than 1 % of the diagonal (above that the photo is too small to gate). So a photo whose best solve leaves a residual above 1 % of its diagonal cannot pass, whatever its marking precision. That rules out `underside`, `museum34`, `rear34`, `side` and `c13` (worst residual 19-58 px against 7.8-9.5 px), so only `top`, `ara` and `parked` were marked 3 times. `landing` is under the bound but cannot be gated honestly (below). `profile` has 3 landmarks.

| Key | Photo | Variant / state | Landmarks fit + held (+ fit edges) | Lens | Fit RMS | Held out | sigma | Tolerance | 1 % diag | Worst | Gated edges (photo - model, deg) | Gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ara` | `user/user_photo_3.png` | exact 3-A-209, banked turn | 4 + 1 (+1) | fixed 2.000 deg vfov | 3.84 px | [2.5] | 1.41 px | 4.23 px | 7.0 px | 5.9 (windscreen_front) | wing_le_in_port -2.18, fin_te +0.98 | FAILED |
| `profile` | `aw_photo_02.jpg` | SuE (Aeronavale), in flight | 3 + 0 (+0) | fixed 2.800 deg vfov | 0.0 px | [] | not measured | 3.62 px | 7.2 px | 0.0 (nose_tip) | fin_le -1.14, fin_te +15.87 | FAILED |
| `parked` | `user/user_photo_4.png` | SEM (sister), parked | 5 + 1 (+1) | fixed 7.500 deg vfov | 7.93 px | [2.3] | 0.81 px | 5.51 px | 11.0 px | 12.7 (nose_wheel_contact) | fin_te -0.79, wing_le_out_port not found | FAILED |
| `underside` | `user/user_photo_5.png` | exact 3-A-209, banking, from below | 5 + 1 (+0) | fixed 3.900 deg vfov | 4.33 px | [57.6] | not measured | 4.05 px | 8.1 px | 57.6 (wing_tip_te_port) | fin_le -2.33, wing_le_out_stbd -3.36, wing_le_in_stbd -1.16 | FAILED |
| `museum34` | `aatlse_sem_04.jpg` | SEM museum, night, wide angle | 6 + 1 (+0) | free (7 landmarks) | 17.95 px | [40.6] | not measured | 4.62 px | 9.2 px | 40.6 (main_wheel_contact_port) | fin_le -1.06, wing_le_out_stbd +1.99 | FAILED |
| `landing` | `da_DA00018383_Si.jpg` | SEM (sister), landing | 5 + 1 (+0) | free (6 landmarks) | 3.26 px | [8.8] | not measured | 7.35 px | 14.7 px | 8.8 (fin_tip_le) | fin_le -0.07, wing_le_out_stbd +1.15 | FAILED |
| `top` | `commons/c09.jpg` | exact 3-A-204, in flight, from above | 5 + 1 (+0) | free (6 landmarks) | 5.51 px | [30.1] | 2.71 px | 8.12 px | 7.1 px | 30.1 (fin_tip_te) | wing_le_out_port +1.23, wing_le_out_stbd -1.66, wing_le_in_port -3.68, wing_le_in_stbd +6.24 | **too small to gate** |
| `rear34` | `commons/c01.jpg` | exact 3-A-211, touch-and-go | 5 + 1 (+0) | free (6 landmarks) | 12.62 px | [18.6] | not measured | 4.75 px | 9.5 px | 19.2 (fin_tip_le) | fin_le +0.61, fin_te -15.43, wing_le_out_stbd +1.16 | FAILED |
| `side` | `commons/c04.jpg` | exact 3-A-207, deck pass | 5 + 0 (+0) | free (5 landmarks) | 14.26 px | [] | not measured | 4.04 px | 8.1 px | 25.8 (fin_tip_le) | fin_le -0.18, fin_te -4.66 | FAILED |
| `c13` | `commons/c13.jpg` | exact 3-A-204, hangar, wings folded | 7 + 1 (+0) | free (8 landmarks) | 21.8 px | [16.1] | not measured | 3.92 px | 7.8 px | 33.9 (canopy_top) | fin_le -2.21, fin_te -5.20, wing_le_in_port +1.20 | FAILED |

**Why `parked` fails** (SEM sister variant, the closest photo):
- at the fixed lens the fit leaves 12.7 px on the nose wheel contact, 7.6 on the nose tip and 6.6 on the port main wheel; the tolerance is 5.5 px;
- the gear is a moving part: leaving it out leaves 3 rigid landmarks plus 1 edge, below the 6 the skill needs. The canopy and windscreen points could not be marked repeatably on this photo;
- the outer wing LE (`wing_le_out_port`) is not found as a clean edge (it runs into the tank and the fold);
- even if it passed, it is a sister variant: the replica would still not be done.

**Why `landing` is not gated** (SEM sister variant, carrier approach): its fit uses both wing tips, which are under load in flight; the skill now leaves those out. What remains rigid is the nose tip and the two fin-tip points (the all-moving tailplane is trimmed): 3 landmarks plus 2 usable edges, below 6. Its fit (with the tips) still misses the held-out fin tip LE by 8.8 px against 7.35.

**Why `ara` fails** (exact variant, 3-A-209 in a banked turn): with the wing tips and the tailplane left out (under load / trimmed), it has 4 rigid landmarks plus the fin LE edge. The windscreen front stays at 5.9 px at every lens from 2 to 8 deg (tolerance 4.2, 1 % of the diagonal 7.0), and the gated wing LE inboard flips sign as the lens changes (-2.2 at 2 deg, +5.9 at 3 deg).

**Why `top` is too small:** its marking precision is 2.71 px, so 3 sigma (8.1 px) is above 1 % of its diagonal (7.1 px). It also leaves 30 px on the held-out fin tip and frees the lens with 6 landmarks.

**Why `c13` fails** (exact, 3-A-204 in a hangar, wings folded): at 800 x 478 px, with the roll held at 0 by the vertical hangar seams, the stance leaves 22-34 px on the nose wheel, windscreen and canopy. Airframe-only (gear left out): rms 6.5 px, canopy top 12 px (about 0.25 m) higher in the photo, fin tip rear 14 px. Leads, not fixes.

Other exact-variant photos looked at (r4d): `commons/c05.jpg` is a touch-and-go (nose wheel off the deck); `commons/c10.jpg` is a wide-angle nose close-up with too few rigid landmarks. Wikimedia answered HTTP 429 all session; airhistory.net and airfighters.com answered 403.

## Leads from the failed `parked` solve (SEM, not a comparison)
These come from a camera that did **not** pass, on a sister variant. They are recorded as leads to check against gate-passing photos, never as fixes:
- **Intake (c2), the clearest lead:** the two shape-check points of the port intake lip land 29 px (top) and 26 px (bottom) from the photo, about 0.22-0.25 m, far more than the fit residuals. Side by side (`out/match/photo_parked_compare.png`, intake area):
  - photo: a large half-D mouth facing forward and out, going **black within a few cm** (a deep duct); a thick rounded lip, painted red and white, standing proud of the fuselage; a flat splitter plate stood off the fuselage side with a visible gap; the lip front about level with the windscreen's rear frame;
  - render: a light grey, shallow concave face, no dark duct; the lip nearly flush with the fuselage and about 0.25 m further aft than the splitter; no visible stand-off gap.
  - 3D cause (to confirm on a gate-passing photo): the duct is modelled as a shallow cup instead of a tube that runs aft and inboard; the lip is a thin edge on the fuselage skin instead of a rounded torus-like rim on a cowl that stands off by the boundary-layer gap; INT_X0 is too far aft relative to the splitter.
  - The depth images (c2 below) and r4c row 3 point the same way.
- **Auxiliary slot behind the intake:** the photo shows a dark louvred slot on the trunk above the "6", behind the intake; the render has nothing there.
- **Canopy:** the photo's canopy is lower and more compact, with a framed, raked windscreen; the render's hood is taller and fuller with a long light rear section (c13 suggested the opposite, a higher canopy top: the two leads disagree, so neither is acted on).
- **Nose gear:** the model's nose wheels sit lower and further apart than the photo's (nose wheel contact 12.7 px, about 0.11 m).

## Photos needed (skill: ask the user)
At least **3 sharp, high-resolution photos of an Argentine Navy Super Etendard** (ideally 2000 px or more across, so that 3 x the marking precision stays far under 1 % of the aircraft's diagonal). Parked with the wings spread is best; level flight also works now, but then the wing tips and the tailplane are left out of the fit. Ideally:
1. a straight or near **side view**;
2. a **3/4 front** or **3/4 rear** view from about 1.5-2 m height;
3. a **top or underside** view, for example from a tower, a ladder or a crane.

Static-display photos of 3-A-202 at Base Comandante Espora (Naval Aviation Day) or of museum airframes would do. The whole aircraft in frame, with the wing tips, fin tip, canopy frame, wheels and jet pipe visible, is best. The original files with EXIF (focal length) would let the lens be fixed from data instead of a scan.

## Lighting from the photo (4a2)
Not solved. The skill solves the light only for photos that passed the gate, and none did.

`depth_compare.py` (4d, estimated photo depth) was not run for the same reason: it needs a gate-passing photo, a render lit like it (4a2) and that render's EXR. Its environment is set up and tested: Depth-Anything-V2-Large on CPU, in a scratch venv.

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
3. Intake mouth too short and set aft, no rake, no splitter slot, lower lip too high (SEM crop). The r4d depth images agree that the mouth is shallow.
4. Drop tanks: the SEM's are bigger and hang closer under the wing. The model pylon is a plain plate (SEM crop, shape not comparable).
5. Main gear in the model: a straight strut, not the trailing arm of `aa_main_gear.png`.
6. Not re-checked from r4: the intake lip position, the nose-gear track and link, the tank station, the upper-wing anchors, the planform and the rear 3/4 outline.
7. Still open: the canopy rear step, the SEM fin-LE antenna box, and the panel lines drawn as shader bands.
