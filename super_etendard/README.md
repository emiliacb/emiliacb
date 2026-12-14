# Dassault-Breguet Super Étendard (Armada Argentina, 3-A-202)

A procedural model of the Super Étendard, parked on its gear, in Argentine Navy (COAN)
markings. It is built with Sculta, gated in Python and rendered with Jolteon. One
generator produces every output.

## Limitations (read first)
1. **No reference photos or drawings could be fetched.** Commons rate-limited the
   request, and the other hosts are outside this session's network. Wikipedia gave the
   main data (length, span, height, wing area, sweep) and a short description of the
   airframe. Everything else is **assumed** from proportions: fuselage sections,
   canopy, intake shape, gear geometry, the demarcation line and the layout of the
   markings. Each row in `params.py` is tagged `[W]`, `[D]` or `[A]`.
2. Two things are not confirmed: whether the nose gear has one or two wheels, and the
   wing dihedral. The model uses a single nose wheel and a flat wing.
3. The markings are a plausible COAN layout, not a researched one. They are a roundel
   with an anchor, ARMADA, 3-A-202 and a fin flash. Their placement and fonts are
   assumed.
4. The cockpit is simplified to read through the canopy only. It has a tub, consoles,
   a panel with 9 dials, a coaming, the HUD, a seat with a handle, and the stick.
5. The panel lines are painted on in the shader as regular x/y/z bands. They are not
   real panel geometry, and there are no rivets or stencils.
6. No stores are carried, only the inner pylons. No game or print variant was built,
   because the brief did not ask for one.

## Files
| File | Role |
|---|---|
| `params.py` | every dimension with its source tag |
| `materials.py` | the only material library (`LIB`), the physics checks, and `sculta()`/`jolt()`/`part_materials()` |
| `gen_super_etendard.py` | generator → `super_etendard.sculta` + `super_etendard.parts.txt` |
| `decals/make_decals.py` | procedural PNG markings |
| `render/glb_post.py` | GLB gate. It also splits multi-material nodes into `<part>__<material>` and checks that the tyres touch the floor |
| `render/make_shot.py` | writes `render/<shot>.jolt` (hero, profile, rear, cockpit) |
| `build.sh` | builds everything; `./build.sh --renders` also runs the finals (about 10–12 min each on 4 cores) |
| `out/super_etendard.glb` | assembled model, Sculta GLB (Y-up glTF, metres) |
| `out/final_*.png` | final renders, 1600×1067, 192 spp, path traced, strict on |

## Construction (101 nodes: 83 parts + 18 instances)
- **Fuselage**: lofted superellipse sections with a dorsal spine. It has a separate
  radome with a 1.5 mm seam. The cockpit is an open-top cut with a tub. The two
  D-intakes have 6 mm splitter plates standing 5 cm off the skin, and open white ducts
  run 1.4 m deep. The jet-pipe bore is sooted. There are two DEFA gun troughs with
  muzzles and a nose-gear bay. The cut faces carry their own materials: cockpit grey,
  duct white and soot.
- **Canopy**: an 8 mm acrylic windscreen and canopy, each a real shell. Painted frame
  bands form the windscreen arch and the rear arch. There are sill rails, an opaque aft
  fairing, and 0.5 mm gaps between the pieces.
- **Wing, per side**: an inner droop leading edge, a dogtooth leading edge on each side
  of the fold (W_FOLD_Y = 3.90 m), an inner box and an outer folding panel. The
  double-slotted flap and the aileron have round noses that sit in a cove gap. There is
  a tip cap, a nav light (port red, starboard green) and an inner pylon.
- **Tail**: a fin with a dorsal fillet and an acorn fairing at the cruciform junction,
  a rudder, and a dielectric fin-tip fairing with a tail light. The all-moving
  tailplanes carry elevators.
- **Engine**: a convergent nozzle ring 5 mm inside the bore, and a turbine exhaust cone.
- **Gear (parked)**: main struts with chrome pistons, an axle and hub, torque links, a
  side brace and a leg door. The tyres have three tread grooves. The nose gear has a
  strut, piston, fork, wheel and two bay doors.
- **Details**: pitot, retracted refuelling probe fairing, stowed tail hook (white with a
  black point), blade antennas, red beacon, and 9 instanced instrument dials.

## Materials
There are 19 library entries. `metallic` is either 0 or 1, metal base colours sit
inside the measured F0 table, and dielectric albedo stays within 0.03–0.9 sRGB. The
gate in `materials.check_lib()` enforces all three. `se_nozzle` is a warm-tinted
stainless steel without a reference photo, and the gate prints a warning about it.

The grey/white scheme is a Jolteon shader whose colours come from `LIB`. It applies:
- white below z = FRL − 0.27 m on the fuselage;
- white on faces pointing down;
- panel-line bands.

The shader **modulates the incoming `base`** instead of setting it, because Jolteon
runs `shader=` after the decal compositor.

## Verification
- `sculta eval --strict`: all 83 parts and 18 instances are `WT=ok NM=0`.
- GLB gate: every primitive has a library material, the node list matches the
  generator's part list, and metallic is 0 or 1.
- Contact: the lowest vertex is on `tyre_main_L` at z = 0.000 mm. The cyclorama floor
  is z = 0, per Jolteon's `make_studio_cyclorama` source.
- Lint findings that are accepted, with the reason:
  - `THIN_WALL canopy_glass`: the 8 mm acrylic is deliberate.
  - `PART_INTERSECTION` (73): roots and fittings sunk into **solid** parts, such as the
    wing, fin and pylon roots, gear struts and braces, door hinges, antennas, beacon,
    nav lights, pitot, probe, hook, the hub bead seat in the tyre, the dial bezels in
    the panel, and the HUD in its base. None of them crosses a thin skin into a visible
    cavity.
  - `GRAZING_GAP` (19): deliberate seams of 0.5–2 mm. They sit between the canopy
    pieces, at the radome seam, and around the cockpit furniture clearances. Sculta
    flags any gap below 5e-4 × the pair's bounding-box diagonal, which is several
    millimetres at aircraft scale.
  - Bevel clamps on `seat_frame`, `mlg_axle_*` and `nlg_fork` are cosmetic.
- Renders: strict was on for all finals, and every image was viewed in full and in
  crops.
- The finals use `render(..., dark_field=true)`. At 192 spp the first hero final
  failed `NOISE_OK` (noise_p95 = 0.178) because of the dark cyclorama. A
  480×320 A/B test with and without `dark_field` produced the **same image hash**: the
  flag changes only how the noise metric weights the dark backdrop (0.178 → 0.057).
  The image itself does not change.

## Rebuild
```bash
./build.sh             # model, GLB, gate, scenes (~10 s)
./build.sh --renders   # + 4 finals (~45 min CPU)
```
