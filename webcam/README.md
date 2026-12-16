# Webcam — hero asset

USB webcam modeled in millimetres with the wrong-nebula stack:
**Sculta** (modeling) → **Hullyeah** (game-ready conditioning) → **Jolteon** (path-traced renders).

| File | What it is |
|---|---|
| `gen_webcam.py` | Parametric source. Generates `webcam.sculta` (all dimensions at the top). |
| `webcam.sculta` | Sculta-Pipe script, 29 named watertight parts. |
| `webcam.glb` | Hero asset: Y-up glTF with PBR, clearcoat, iridescence, anisotropy, transmission, UVs and tangents. Hierarchy `webcam/head`, `webcam/mount`, `webcam/cable`. The head pivot sits on the tilt-hinge axis. ~33k triangles. |
| `webcam_game.glb` | Game version from Hullyeah: LOD1 (16.7k triangles), LOD2 (6.7k triangles), 29 `UCX_*` convex collision hulls, mass 105 g with inertia, checked watertight, grounded and stable. |
| `webcam.stl` | Single mesh for 3D printing. |
| `render/` | Jolteon lookdev (`lookdev.jolt.in`), shots (`shot_*.jolt.in`) and the final PNGs. |
| `out/` | Blueprint SVG and the Hullyeah QC sheet. |

## Parts

- **Head:** lofted soft-touch housing with rear vents, shadow-gap seam and piano-black bezel. Also recessed cover glass with 2×20 mic holes, a layered lens (aluminium trim, baffle, AR-coated glass element, aperture, sensor), white LED, ambient-light sensor, printed legends, privacy shutter and strain relief.
- **Mount:** tilt hinge (barrel, grooves, hex pin caps) and an L-shaped clip with a recessed front panel. Also a kick-stand flap on a three-knuckle hinge, a 1/4" brass tripod insert and rubber pads.
- **Cable:** NURBS-routed cable and a USB-C plug with a nickel shell and tongue.

## Rebuild

```bash
./build.sh            # model, glTF extensions, game version
./build.sh --renders  # also renders hero / lens / rear (SPP=512 default)
```

Needs `sculta`, `hullyeah` and `jolteon` built under `~/src/<name>/target/release` (or set `STACK_BIN`).
