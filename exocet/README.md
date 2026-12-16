# Exocet AM39: cutaway-kit scale model

A replica of the air-launched Exocet AM39, as carried by the Argentine
Navy's Super Étendards in 1982. It is built like a museum cutaway or a
plastic model kit: each airframe section, flying surface, access panel and
bolt-on fitting is a separate, watertight part.

- The airframe sections are thin-walled skins (3.5 mm) with internal
  stringers, ring frames and a male/female coupling spigot that slides into
  the next section. Inner faces render in zinc-chromate primer.
- Access panels are separate skin patches with their own screws; the shell
  carries the matching cut-out.
- The radome is an 8 mm shell, open at the base.
- The interior is **representative, not documented**: generic equipment
  shapes placed where such equipment usually sits, with no internal data of
  the real missile. The motor and the payload are deliberately sealed,
  featureless casings: no propellant, explosive, fuzing or initiation detail.

Materials live in one library, `materials.py`: 16 physical materials
(painted skin, navy band, radome coating, bare glass-fibre, zinc-chromate
primer, painted avionics, machined aluminium, turned steel, olive enamel,
cable jacket, gold-plated antenna, cadmium and zinc-plated hardware,
stainless screws, heat-tinted nozzles). Each entry drives both outputs:

- the GLB's PBR factors: sRGB base colour, metallic strictly 0 or 1 (metals
  use measured F0 reflectances), roughness;
- the full OpenPBR definition every Jolteon render applies to each part:
  anisotropy, clear coat, thin-film, micro-finish, and what shows through
  when the coating wears.

Every part, all 384 screws included, carries exactly one library material;
the render scripts refuse a GLB part whose material is not in the library.

Stack: **Sculta** (model) → **Hullyeah** (game-ready LODs and hulls) →
**Jolteon** (path-traced renders).

## Reference

- Length 4.69 m, body diameter 0.35 m, span about 1.1 m (public
  specifications).
- Proportions were read off photographs:
  - Argentine Super Étendard 3-A-202 with an AM39;
  - a museum display round;
  - an AM39 under a Rafale at Le Bourget.
- Matched from those photos:
  - grey radome with a dark band behind it;
  - cropped-delta wings with a forward-swept trailing edge;
  - small in-line tail fins;
  - twin nozzles in a flat base plate;
  - external cable raceway;
  - two suspension lugs;
  - stencils.

## Parts (51 + 384 fasteners)

| Group | Parts |
|---|---|
| Aft | `aft_closure` (hollow boat-tail, base plate, bolt circle), `nozzle_port`, `nozzle_stbd` |
| Tail | `tail_section` (2 frames), `panel_tail`, `fin_1..4` (with spindles); inside: `fin_actuator_1..4`, `blast_tube`, `nozzle_manifold` |
| Motor | `motor_section` (3 frames), `wing_1..4` (with root spigots); inside: `motor_case` (sealed) |
| Center | `center_section` (3 frames, strongback), `panel_belly`, `lug_1`, `lug_2` (762 mm spacing), `sway_pad_*` ×4, `umbilical`; inside: `payload_case` (sealed) |
| Guidance | `guidance_section` (3 frames, 2 bulkheads), `panel_guid_stbd/port/top`, `altimeter_antenna_1..2`; inside: `equipment_tray`, `inertial_unit`, `flight_computer`, `altimeter_unit`, `power_unit`, `cable_loom` |
| Seeker | `seeker_band` (bulkhead), `radome` (8 mm shell, spherically blunted tangent ogive); inside: `seeker_electronics`, `seeker_gimbal`, `seeker_antenna` |
| Raceway | `raceway` (U-channel), `raceway_cables`, `raceway_straps` |

The fasteners are instanced per section (`screws_*`).

## Files

- `gen_exocet.py`: parametric generator. It writes `exocet.sculta`, and
  `exocet_exploded.sculta` with `--exploded`.
- `exocet.glb` / `.stl`: assembled model. `exocet_exploded.glb`: the kit
  pulled apart, with the internals laid out in a row in front of the
  airframe.
- `render/exocet_exploded.png` (aft three-quarter) and
  `render/exocet_exploded_detail.png` (tail and motor close-up): studio
  renders of the kit.
- `exocet_game.glb`: built from the solid-exterior variant
  (`gen_exocet.py --game`: no internals, closed sections) so the collider
  and LODs ignore the cutaway. LOD0 90k tris, LOD1 45k, LOD2 18k,
  24 convex hulls, mass fixed at 670 kg (public launch mass), CoM 2.22 m
  from the base.
- `gen_grass.py`: solves the rest pose and writes `out/grass.glb` (about
  11 M triangles, not committed).
  - The rest pose comes from the mesh: the missile settles on its two lower
    wing tips and pitches 4.6° nose-down onto the radome, sunk 18 mm into
    the turf.
  - The grass is a camera-adaptive scatter: full density near the camera,
    then about 1/d² with proportionally larger blades. This keeps ground
    coverage even, with no visible patch edges.
- `make_decals.py`: stencil decals (text only).
- `render/`: lookdev, shot templates, and `fisheye.py`.
  - `fisheye.py` remaps the rectilinear render to a mild
    stereographic-blend fisheye. Jolteon has no fisheye projection, so this
    is done in post.

## Rebuild

```bash
./build.sh             # model, kit, game asset, pose + grass, decals
SPP=192 ./build.sh --renders
```
