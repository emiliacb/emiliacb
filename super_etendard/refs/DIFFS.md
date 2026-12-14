# Photo vs render differences (revision 4c, alignment gate)

Skill: matching-reference-photos, steps 4a (alignment gate) and 4b. Revision 4c redoes
every comparison: **a photo is compared only if its solved camera passed the gate**:
- the gizmo sits on its anchors in the photo and in the render;
- every straight edge is within 1 deg;
- every landmark used (fit + held out, at least 6) is within 0.5 % of the 14.31 m length.

The 0.5 % limit is about 7 cm, converted to px at the aircraft's image scale.

How the gate is measured (`render/photo_match.py`):
- **Landmarks** are picked on 12x zoom tiles.
  - Model landmark positions are measured on the level GLB (`out/match/level_split.glb`, or `level_gearup_split.glb` for gear-up photos), not taken from the data sheet.
  - Parts that move or bend in flight are excluded from the fit as "check" points:
    - the all-moving tailplane (trimmed in flight);
    - the main and nose gear in flight (extended oleos).
- **Edges** (wing LE inboard and outboard of the dogtooth, fin LE above the fillet, fin TE) are found automatically next to the projected model edge:
  - 24 sub-pixel luminance-step samples are taken along the edge;
  - a robust line is fitted through them;
  - the photo and model angles are printed on the gate sheet;
  - the edges also enter the camera fit as angle residuals.
- **Gizmo**: 2 m forward (red), starboard (green) and up (blue) axes at 3 anchors.
  - They are drawn with the same pinhole model on the photo and on the un-rolled render, rotated by the solved roll.
  - A renderer check re-projects each anchor from the rendered depth. On `landing` it gives 0.3-0.6 px and 2-10 mm, so the projection is the renderer's.

## Cameras and the gate (read this first)

Gate sheets: `out/match/photo_<key>_gate.png`. Each one shows:
- the photo with the gizmo;
- the render with the same gizmo;
- cyan photo edges against magenta model edges, with the yellow detected samples;
- the angle table.

| Key | Photo | Variant | Landmarks (fit + held) | Fit RMS | Held out | Limit | Worst | Edges (photo - model) | Gate |
|---|---|---|---|---|---|---|---|---|---|
| `landing` | `refs/da_DA00018383_Si.jpg` | **SEM (sister variant)** | 5 + 1 | 6.2 px = 0.30 % | fin_tip_le 10.1 px = 0.48 % | 10.6 px | 10.1 px | fin_le -0.24, wing_le_out_stbd +0.79 (wing_le_in_stbd +0.55 measured, not gated: the detection snakes along the slat steps) | **PASSED** (margin small: 0.5 px) |
| `ara` | `refs/user/user_photo_3.png` | SuE 3-A-209 (exact) | 5 + 0 | 5.2 px = 0.55 % | none | 4.7 px | 8.8 px (port wing tip TE) | wing_le_in_port -0.69, fin_le -0.62 (wing_le_out_port +1.75, not gated: wing flex) | **FAILED**: with the edges fitted the wing-tip landmarks miss by up to 8.8 px; with the points fitted the fin and wing edges miss by 1.4-1.7 deg. The aircraft is in a banked, pulling turn: the wings flex up and the tailplane is trimmed, so the rigid model cannot meet both. 5 landmarks only. |
| `parked` | `refs/user/user_photo_4.png` | SEM (sister variant), on the ground | 6 + 1 | 7.4 px = 0.45 % | fin_tip_te 9.4 px | 8.2 px | 9.6 px (nose wheel contact) | fin_le +0.80, fin_te -1.66, wing LE not found | **FAILED**: the tyre contacts disagree with the 4 deg static pitch of the posed model (nose contact 6 px low, main contact 9 px high). The SEM's oleo extension differs, or the attitude is wrong. |
| `underside` | `refs/user/user_photo_5.png` | SuE 3-A-209 (exact) | 5 + 1 | 4.4 px = 0.47 % | wing_tip_te_port 58.7 px | 4.7 px | 58.7 px | fin_le -1.78, wing_le_out_stbd -2.96, wing_le_in_stbd -0.92 | **FAILED**: the far (port) wing tip in the photo lies 0.9 m further out than any camera can project the model's. A free lens runs to its 0.8 deg bound. |
| `top` | `refs/commons/c09.jpg` | SuE 3-A-204, 1982 | 5 + 1 | 6.1 px = 0.98 % | fin_tip_te 15.4 px | 3.1 px | 15.4 px | wing LE +2.97, +6.65, +2.63, -0.88 | **FAILED**: a noisy print scan, picks good to 2-3 px only. The wing LE detection is unreliable on the grain. |
| `rear34` | `refs/commons/c01.jpg` | SuE 3-A-211 | 5 + 1 | 12.9 px = 1.07 % | wing_tip_te_stbd 18.3 px | 6.0 px | 18.6 px | fin_le +0.84, fin_te -14.43 (detection locks on the flag band), wing_le_out_stbd -0.01 | **FAILED**: touching down, attitude and gear free. The picks need a re-do. |
| `side` | `refs/commons/c04.jpg` (new in r4c) | SuE 3-A-207 (exact) | 5 + 0 | 14.3 px = 1.87 % | none | 3.8 px | 25.7 px | fin_le -0.09, fin_te -5.49 | **FAILED**: a near-profile with gear, hook and tailplane trim all in the landing pose. Only 5 rigid points, all close to one plane, so the lens runs to its bound. |
| `profile` | `refs/aw_photo_02.jpg` | SuE (Aeronavale) | 3 + 0 | - | - | 4.0 px | - | fin_le -1.14, fin_te +15.9 | **FAILED / dropped**: once the trimmed tailplane is excluded, only 3 rigid landmarks are left (fewer than 6), and the camera is undetermined. |
| `museum34` | `refs/aatlse_sem_04.jpg` | SEM museum (sister variant) | 6 + 1 | 17.9 px = 1.74 % | main_wheel_contact_port 41 px | 5.2 px | 41 px | fin_le -0.97, wing_le_out_stbd +1.01 | **FAILED / dropped**: a close wide-angle night shot (56 deg lens, probably distorted). |

**Only `landing` is compared** in the crops (`out/match/crops/<feature>__landing.png`). It shows a French
**Super Etendard Modernise**, a sister variant. Its crops are valid for the shapes the SEM shares with
the Argentine SuE: fuselage, radome, canopy, intakes, wing, fin. They are not valid for the tanks (the SEM's
are bigger), the fin-top antenna or the paint. Every row below that relies on it says so.

## Model changes made from the gate measurements (r4c)

| Change | Evidence | Re-checked |
|---|---|---|
| Fin LE sweep 60 -> 65 deg (`FIN_ROOT_LE` 10.00 -> 9.22) | The fin-LE edge angle (auto-detected, 16-24 samples) was off in all 6 photos where it is visible: ara -5.7, landing +3.4, parked +6.0, underside +6.1, c04 -5.0, c01 +0.1 deg (the sign depends on the view). Per-photo sensitivity analysis: every photo but underside asked for the root LE 0.13-0.33 m further forward. | After: ara -0.6, landing -0.2, parked +0.8, c04 -0.1, c01 +0.8, underside -1.8 deg. `crops/f07_fin__landing.png`: the LE lines up along its whole length |
| Fin tip cut rising aft by 0.10 m (`FIN_TIP_RISE`) | The tip TE corner stands 0.03-0.23 m above the r4 model in ara, landing, underside, parked and c09, while the LE corner is at the model height or slightly below. | ara with the points fitted: worst landmark 5.6 -> 2.9 px (limit 4.7), fit RMS 3.1 -> 2.0 px. `crops/f07_fin__landing.png` (SEM: has an extra tip antenna) |
| Tried and reverted: fin tip chord 0.96 -> 1.60 m | Read off c04 and aw_photo_02 by eye | ara's tile put the 1.6 m tip LE 18 px in empty sky: rejected |
| Tried and reverted: tailplane 0.25 m higher | Read off an ara blend | The blend had photo and model swapped: rejected |

## Differences (from the gate-passing `landing` crops, path traced 64 spp)

| # | Feature (crop) | What the photo shows | What the render shows | 3D cause | Fix | Re-checked |
|---|---|---|---|---|---|---|
| 1 | Radome (`f01_radome__landing.png`), **SEM** | A black cone. Its base blends into a fuselage that narrows just behind it: no bright ring, the base looks smaller than the fuselage section behind the probe. | The black cone sits on a large disk ringed by a bright steel band (`radome_ring`). In the blend the model's base circle is wider than the photo's black area on the inboard side. | The radome base radius equals the full fuselage radius at x 0.70. The SEM ring is painted over or absent. | **open**: reduce the radome base radius about 10 %; the ring came from the SEM museum photos (aatlse): keep or drop it for 3-A-209 is a question for the user | no |
| 2 | Probe (`f02_fwd_fuselage_probe__landing.png`), **SEM** | A small knob on the nose top, just above the radome base | The knob is at the same place, slightly larger | - | - | yes (r4 fix holds) |
| 3 | Canopy (`f03_canopy__landing.png`), **SEM** | Clear windscreen and canopy: the pilot and the frame are visible, with thin frames | The glass reads speckled dark grey (path tracer at 64 spp, denoised), with thick frames | The glass material at low spp, and frame widths | **open**: finals use more spp; thinner bows | no |
| 4 | Intake (`f04_intake_stbd__landing.png`, `f05_trunk_wingroot__landing.png`), **SEM** | A tall D mouth: the red lip runs from the canopy rail down to the gun bay and leans back. A dark splitter slot between the lip and the fuselage. A bulging duct fairing behind it, down to the wing root. | The mouth is a shorter dark rectangle set further aft. No visible rounded lip from this angle, and no splitter slot. | The lip lower end (`INT_Z0`) is too high, the lip is not raked, and there is no splitter gap. | **open**: lower `INT_Z0` by about 0.15 m, rake the lip about 10 deg, add a 4 cm splitter slot | no |
| 5 | Fin (`f07_fin__landing.png`), **SEM** | A swept fin with a flat-cut tip carrying a small antenna (SEM) | After r4c the LE and the tip line up. The model tip carries a rounded fairing (the SuE dielectric cap). | - | Sweep and tip rise (above) | yes (r4c) |
| 6 | Tailplane (`f08_tailplane__landing.png`) | The tailplane sits about 10 px below the model's at the tip, converging at the root | - | Landing trim (moving part): not a shape error | none | n/a (excluded) |
| 7 | Wings (`f06_wing_stbd__landing.png`, `f06_wing_port__landing.png`), **SEM** | Planform, dogtooth and tip shape | They match within a few px. The LE slats are drooped in the photo (landing). | - | - | yes |
| 8 | Drop tanks and pylons (`f13_drop_tank_*__landing.png`), **SEM: shape not comparable** | A large tank with a metal nose cone, hanging close under the wing on a short pylon | A thinner tank, about 0.25 m lower, on a tall boxy pylon | The SEM carries bigger tanks. The Argentine tank was sized from ara/c09/c12, whose cameras now fail the gate. | **open**: the pylon height is probably too tall for both variants; re-measure on an Argentine photo that passes the gate | no |
| 9 | Rear fuselage / pipe (`f09_rear_fuselage_pipe__landing.png`), **SEM** | Only the side above the wing root is visible: a fuselage with ventral strakes and panels | Similar | - | - | partly (pipe exit not visible from the front) |
| 10 | Main gear (whole frame) | In flight the oleos are extended: the wheels hang 0.4-0.6 m lower than on the ground | The level variant has the parked (compressed) gear | Pose, not shape | Excluded from the fit | n/a |

## Rows of r4 that are no longer backed by a gate-passing camera

These r4 rows were judged on cameras that now fail the gate (ara, parked, top, rear34, underside,
museum34, profile). They are kept as **not re-checked under the gate**:
- the intake lip position (r4 row 3);
- the nose-gear track and link (r4 row 4);
- the Argentine tank station (r4 row 5);
- the wing anchors on the upper surface (r4 row 10, from the underside/top/c01 cameras);
- the planform (r4 row 11, top);
- the rear 3/4 outline (r4 row 12).

The r4 version of this file is superseded; the open items it listed (canopy rear step, main-gear trailing arm, fin LE antenna box on the SEM, panel
lines as shader bands) remain open.
