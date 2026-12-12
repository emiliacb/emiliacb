#!/usr/bin/env python3
"""make_exploded.py MODEL ENGINE RES SPP > exploded.jolt -- studio render of the exploded kit."""
import sys

model, engine, res, spp = sys.argv[1:5]
paint = ('substrate="metal", edge_wear=0.25, wear_mm=0.8, scratches=0.15, scratch_mm=0.06, cavity=0.5')
parts_white = (["aft_closure", "tail_section", "motor_section", "center_section", "guidance_section", "raceway"]
               + [f"wing_{i}" for i in range(1, 5)] + [f"fin_{i}" for i in range(1, 5)])
lines = [
    "# Exploded view of the Exocet AM39 exterior kit (studio)",
    'stage = studio_cyclorama(size=60, color=(0.05, 0.052, 0.058), rough=0.7)',
    f'hero = import("{model}", as="kit") | place(z=0.06)',
]
for p in parts_white:
    src = "paint_white_surface" if p.startswith(("wing", "fin", "race")) else "paint_white"
    lines.append(f'{p} | mat("k_{p}", from="{src}", base=(0.66, 0.66, 0.62), rough=0.42, {paint})')
lines += [
    'seeker_band | mat("k_band", from="band_navy", rough=0.4, substrate="metal", edge_wear=0.3)',
    'radome | mat("k_radome", from="radome_grey", rough=0.32, substrate="polymer")',
    'hero | hero(false)',
    'tail_section | hero(true)',
    'guidance_section | hero(true)',
    'rig = env("studio_soft", ev=-1.2, rot=30)',
    '  + area_light("key", size=(4.0, 2.0), ev=3.4, temp=5600) | aim(hero, az=-50, el=50, dist=7)',
    '  + area_light("rim", size=(1.0, 4.0), ev=3.0, temp=7200) | aim(hero, az=150, el=25, dist=6)',
    '  + area_light("fill", size=(3.0, 2.0), ev=1.0, temp=5000) | aim(hero, az=60, el=15, dist=7)',
    'cam = camera(fov=34, pos=(0.9, -6.4, 3.3), target=(2.62, 0.0, 0.42))',
    f'render(engine="{engine}", res=({res}), spp={spp}, tone="agx", denoise="atrous", bloom=0.01, auto_ev=true, strict=true)',
]
print("\n".join(lines))
