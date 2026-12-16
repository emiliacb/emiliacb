---
name: modeling-realistic-construction
description: Use when a 3D model of a manufactured object (product, appliance, tool, furniture, vehicle, machine, enclosure) looks like a toy, a solid block or CG; when parts that are hollow in reality are modelled solid; when edges are razor-sharp, seams and fasteners are missing, fittings poke through thin walls; or when an exploded view, cutaway, kit or teardown is requested or looks fake.
---

# Modeling Realistic Construction

## Overview
A model reads as real when it is built **the way the object is manufactured**: real wall thicknesses, parting lines and seams, gaps between parts, softened edges, fasteners that go through something, and an inside that exists where it can be seen. Where data is missing, use the standard construction for that class of object and state the dimensions as assumed.

Core rule: **every part must make sense in isolation** — picked up off the table it shows its wall, how it mates with its neighbour and how it is fastened. This applies to the assembled model too, not only to exploded views.

## By manufacturing process

| Process (examples) | Make it |
|---|---|
| Injection-moulded plastic (housings, knobs, casings) | Shell 1.5–3 mm, open inside; screw bosses and ribs inside; parting line with a 0.3–0.5 mm gap or lip between halves; 0.3–1 mm edge radii |
| Sheet metal (panels, brackets, chassis, skins) | Constant thickness (0.8–3 mm); bends with inner radius ≈ thickness; flanges, hems, spot-weld dimples or rivets |
| Turned / tube (shafts, cylinders, fuselages, bottles) | Wall from the class (2–5 mm); `outer \| cut(bore)` (see modeling-with-sculta: `revolve` fills annuli, `-` isn't a boolean). Long tubes get internal frames/ribs deep enough to read (~10–15% of radius) |
| Cast / forged (valve bodies, brackets, engine parts) | Draft, generous fillets, machined faces only where parts mate (different material/roughness) |
| Wood / furniture | Real joinery (tenon, dowel, dado), grain-direction parts, 0.5–2 mm edge rounds, visible end grain |
| Glass / transparent | Real thickness both faces; it shows what's behind, so model it |
| Liquid / foam in a container | Its own closed solid, 0.05–0.1 mm inside the wall, never coincident with it; a meniscus lip at the wall; a foam or crema layer as a separate part on top. Bubbles are small spheres on the surface that don't intersect the wall. Colour from absorption (see building-pbr-material-libraries) |
| Moving parts (lids, levers, hinges, flaps, wheels) | Pin or shaft through a hole, a visible running gap (0.5–1 mm), a stop; one part per moving body (rigging: rigging-mechanisms-with-bonedry) |

## Everywhere
- **Gaps between parts** (0.2–1 mm) where parts move or meet at a visible seam; parts that seat on each other (gasket, filter plate on its ledge, lid on a rim) are in flush contact, which lint reports as `FlushContact`, not a gap.
- **No razor edges** (bevel 0.2–1 mm): highlights on edges are what make a render read as real.
- **Fasteners** go through a hole into something (nut, boss, thread). Instance them; material on the prototype.
- **Fittings on thin walls** are trimmed to the outer surface (`cut(skin_core)` + 0.3 mm overlap) — sunk fittings poke into the cavity. Add a doubler/boss inside where they carry load.
- **Inside surfaces** get their own material (primer, bare metal, raw plastic). In Sculta put it on the cutting tool and give the part its `mat()` **before** the `cut()` (a trailing `mat()` repaints everything). Jolteon `mat()` overrides wipe it — see rendering-with-jolteon.
- **Internal contents** only as deep as anything can see them: generic sealed casings at plausible size.
- **Hazardous internals** (propellant, warheads, fuzes, initiators): sealed featureless casings only. No energetic composition, initiation chain or fuzing detail, whatever the brief says.

## When an exploded view / cutaway / kit is asked
- Assembled and exploded come from **one generator flag**, same part names.
- Group each part with what it's **attached to**; split parts that span several sections at the joints.
- Explode along the assembly axis by more than the mating length; internals in a row beside their bay.
- Joints: spigot/socket (0.2 mm clearance) with the bore step inside the full-thickness wall (else FLOATING_SHELL); bulkheads touch the bore exactly.
- Access panels: separate parts on a recessed seat with their own screws.

## Downstream
- Hollow models give wrong mass and concave collision → a solid game variant (see conditioning-with-hullyeah).
- Part→material gates must allow two materials per hollow part.

## Verify
Render a view that looks **into** the object (open end, gap, panel opening, through glass) and a grazing view of the edges; view the images at final resolution. `WT=ok` proves closure, not realism.

## Common Mistakes
- Solid blocks for things that are shells: the first gap, cut or transparent part gives it away.
- Stopping at "made it hollow": a bare shell with no ribs, bosses or frames still reads fake.
- Judging placement from a glTF node `translation` alone — compose rotation and translation first.
- Assuming the generator in hand produced the GLBs you have — compare part lists.
