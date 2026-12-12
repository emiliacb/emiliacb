#!/usr/bin/env python3
"""make_exploded.py MODEL ENGINE RES SPP [CAM] > exploded.jolt -- studio render of the exploded kit.

The kit is lifted so the missile axis sits at z=ZC; the inner faces of the airframe
skins get a zinc-chromate primer through a shader that looks at the radial
direction from that axis (inner skin, frames and bulkheads -> primer; outer
paint stays white).
"""
import sys

model, engine, res, spp = sys.argv[1:5]
view = sys.argv[5] if len(sys.argv) > 5 else "aft"
ZC = 0.684            # exploded kit bottom is z=-0.624 m in model space; +0.06 floor gap

paint = 'substrate="metal", edge_wear=0.25, wear_mm=0.8, scratches=0.15, scratch_mm=0.06, cavity=0.5'
PRIMER = "rgb(0.33, 0.39, 0.22)"
# radial vector from the missile axis; a = inside the outer skin radius, b = face not pointing outwards
inner = ("q=rgb(0, y(pos), z(pos)-%.3f); rr=length(q); a=min(1, max(0, (0.1725-rr)*3000)); "
         "b=min(1, max(0, (0.35-dot(normal, q)/rr)*6)); "
         "base=mix(base, %s*(0.9+0.2*noise(pos*40)), a*b)") % (ZC, PRIMER)
inner_only = ("q=rgb(0, y(pos), z(pos)-%.3f); rr=length(q); "
              "b=min(1, max(0, (-0.15-dot(normal, q)/rr)*6)); base=mix(base, %%s, b)") % ZC

sections = ["tail_section", "motor_section", "center_section", "guidance_section"]
surfaces = [f"wing_{i}" for i in range(1, 5)] + [f"fin_{i}" for i in range(1, 5)] + ["raceway"]
panels = ["aft_closure", "panel_tail", "panel_belly", "panel_guid_stbd", "panel_guid_port", "panel_guid_top"]

lines = [
    "# Exploded view of the Exocet AM39 kit: hollow airframe, access panels, generic internals (studio)",
    'stage = studio_cyclorama(size=60, color=(0.05, 0.052, 0.058), rough=0.7)',
    f'hero = import("{model}", as="kit") | move(0, 0, {ZC})',
]
for p in sections:
    lines.append(f'{p} | mat("k_{p}", from="paint_white", base=(0.66, 0.66, 0.62), rough=0.42, {paint}, '
                 f'shader="{inner}")')
for p in panels:
    lines.append(f'{p} | mat("k_{p}", from="paint_white", base=(0.66, 0.66, 0.62), rough=0.42, {paint}, '
                 f'shader="{inner_only % PRIMER}")')
for p in surfaces:
    lines.append(f'{p} | mat("k_{p}", from="paint_white_surface", base=(0.66, 0.66, 0.62), rough=0.42, {paint})')
lines += [
    f'seeker_band | mat("k_band", from="band_navy", rough=0.4, substrate="metal", edge_wear=0.3, shader="{inner}")',
    f'radome | mat("k_radome", from="radome_grey", rough=0.32, substrate="polymer", '
    f'shader="{inner_only % "rgb(0.52, 0.44, 0.30)"}")',
    # generic internals
    'motor_case | mat("k_motor", from="case_steel", rough=0.4, edge_wear=0.35, wear_mm=1.0, scratches=0.3, cavity=0.6, dust=0.1)',
    'payload_case | mat("k_payload", from="case_olive", rough=0.5, edge_wear=0.3, wear_mm=1.0, cavity=0.6, dust=0.1)',
    'blast_tube | mat("k_blast", from="case_steel", rough=0.45, edge_wear=0.3, cavity=0.6)',
    'nozzle_manifold | mat("k_manifold", from="case_steel", rough=0.45, edge_wear=0.3, cavity=0.6)',
    'hero | hero(false)',
    'tail_section | hero(true)',
    'guidance_section | hero(true)',
    'motor_case | hero(true)',
    'rig = env("studio_soft", ev=-1.2, rot=30)',
    '  + area_light("key", size=(4.0, 2.0), ev=3.4, temp=5600) | aim(hero, az=-50, el=50, dist=7)',
    '  + area_light("rim", size=(1.0, 4.0), ev=3.0, temp=7200) | aim(hero, az=150, el=25, dist=6)',
    '  + area_light("fill", size=(3.0, 2.0), ev=1.0, temp=5000) | aim(hero, az=60, el=15, dist=7)',
]
CAMS = {
        "aft":  'cam = camera(fov=38, pos=(-2.3, -4.0, 3.1), target=(1.55, -0.5, 0.42))',
    "detail": 'cam = camera(fov=34, pos=(-1.25, -1.75, 1.55), target=(0.75, -0.35, 0.6), fstop=5.6, focus=2.0)',
}
lines += [
    CAMS[view],
    f'render(engine="{engine}", res=({res}), spp={spp}, tone="agx", denoise="atrous", bloom=0.01, auto_ev=true, strict=true)',
]
print("\n".join(lines))
