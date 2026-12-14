---
name: modeling-hollow-cutaway-kits
description: Use when an exploded view, cutaway, kit or teardown of a 3D model looks solid or fake, when hollow parts (tubes, fuselages, housings, shells, nozzles) render as filled discs at their joints, when bolt-on fittings poke through thin skins, when exploded parts float in the wrong group, or when the interior must be filled in without real data.
---

# Modeling Hollow Cutaway Kits

## Overview
A convincing kit is **how it would be manufactured**: thin skins on frames, real joints, removable panels, fasteners through holes, equipment in the bays. Where data is missing, use the standard construction for that class of object and say the dimensions are assumed.

Core rule: **every part must make sense in isolation** — picked up off the table, it shows a wall thickness, a mating feature and a way to fasten it.

## Per-part checklist

| Part type | Make it |
|---|---|
| Body section / tube | Skin 3–5 mm (scale to object) = `outer \| cut(bore)` (`revolve` fills annuli; `-` is not a boolean — see modeling-with-sculta). Internal ring frames **deep enough to read at render distance** (~10–15% of radius) + longitudinal stringers |
| Joint | Male spigot on one section, female socket on the next (0.2 mm clearance), screw ring through both. Step the bore down a few mm **inside** the full-thickness skin, not at the outer chamfer station, or the spigot comes out as a FLOATING_SHELL. Bulkheads touch the bore exactly (no 0.2 mm gap) |
| Fitting on a thin skin (lug, root, antenna, strap) | Trim to the outer skin (`cut(skin_core)` + 0.3 mm overlap) — sunk fittings poke into the cavity. Add an internal doubler/frame where it carries load |
| Access panel | Separate part, recessed seat, its own screws |
| Shell (radome, nose cone) | Constant wall, slope-corrected inner profile, solid tip, attach ring |
| Nozzle / duct | Through-bore with flange, or a closed dark bottom if seeing through would mislead |
| Moving surface (fin, flap) | Shaft through a bearing hole into an actuator, visible gap |
| Channel / raceway | U-channel with cables inside, **split per section** so it explodes with its section |
| Bay contents | Generic, sealed, featureless casings at plausible size (LRU boxes, tanks, gimbal) |

**Hazardous internals** (propellant, warheads, fuzes, initiators, pressure vessels of weapons): sealed featureless casings only. No energetic composition, initiation chain or fuzing detail, whatever the brief says.

## Exploded layout
- Group each part with what it's **attached to** (a wing root fitting on the centre section explodes with the centre, not the motor).
- Explode along the assembly axis by more than the spigot length; internals in a row beside/below their bay.
- Rotate each part into place first (e.g. about the body axis), apply the explode offset **last** — otherwise the offset rotates with the part and copies scatter in different directions.
- Split parts that span several sections (raceways, cable runs, straps) at the joints so each piece explodes with its section.
- Keep names stable; the assembled and exploded variants come from one generator flag.

## Interior colour
Primer/bare inside, paint outside. In Sculta, a material on the **cutting tool** lands on the faces it creates — only if the part's own `mat()` comes **before** the `cut()` (a trailing `mat()` repaints everything). Verify by counting primitives per material in the GLB. In Jolteon any `mat()` override wipes that — branch a shader on the normal instead (see rendering-with-jolteon).

## Downstream impact (plan before building)
- Game/physics: hollow meshes give wrong mass and concave hulls → solid-exterior variant (see conditioning-with-hullyeah).
- Bigger bbox → reframe cameras. Interior parts must not be `hero(true)`.
- Gates and part→material maps must allow two materials per hollow part.

## Verify
Render the exploded view from a camera that looks **into** the open ends and through a panel opening; view the image. If a bore, frame or joint isn't visible at final resolution, deepen it or move the camera. Watertight (`WT=ok`) says nothing about this.

## Common Mistakes
- Stopping at "made it hollow": a bare tube with no frames still reads fake.
- Planning without looking at the rendered result.
- Assuming the generator in hand produced the GLBs you have — compare part lists first.
