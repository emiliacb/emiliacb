# Exocet AM39: exterior scale model

An exterior-only replica of the air-launched Exocet AM39, as carried by the
Argentine Navy's Super Étendards in 1982. It is built like a plastic model
kit: each airframe section, flying surface and bolt-on fitting is a
separate, watertight part. Nothing inside the skin is modelled.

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

## Parts (28 + 384 fasteners)

| Group | Parts |
|---|---|
| Aft | `aft_closure` (boat-tail, base plate, bolt circle), `nozzle_port`, `nozzle_stbd` |
| Tail | `tail_section` (access panel), `fin_1..4` (with hinge bosses) |
| Motor | `motor_section` (mid-case joint), `wing_1..4` (with root shoes) |
| Center | `center_section` (belly panel), `lug_1`, `lug_2` (762 mm spacing), `sway_pad_*` ×4, `umbilical` |
| Guidance | `guidance_section` (3 access panels), `altimeter_antenna_1..2` |
| Seeker | `seeker_band`, `radome` (spherically blunted tangent ogive) |
| Raceway | `raceway`, `raceway_straps` |

The fasteners are instanced per section (`screws_*`).

## Files

- `gen_exocet.py`: parametric generator. It writes `exocet.sculta`, and
  `exocet_exploded.sculta` with `--exploded`.
- `exocet.glb` / `.stl`: assembled model. `exocet_exploded.glb`: the kit
  pulled apart.
- `exocet_game.glb`: LOD0 81k tris, LOD1 41k, LOD2 16k, 23 convex hulls,
  estimated mass 641 kg.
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
