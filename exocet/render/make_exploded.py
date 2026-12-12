#!/usr/bin/env python3
"""make_exploded.py MODEL ENGINE RES SPP [aft|detail] > exploded.jolt -- studio render of the exploded kit.

Every part (screws included) gets the OpenPBR definition of its material from
../materials.py. The kit is lifted so the missile axis sits at z=ZC; the inner
faces of the airframe skins get the zinc-chromate primer through a shader that
looks at the radial direction from that axis (inner skin, frames, stringers and
bulkheads -> primer; outer paint stays white). The radome's inner face shows the
bare glass-fibre laminate.
"""
import pathlib
import sys

here = pathlib.Path(__file__).parent
sys.path.insert(0, str(here.parent))
from materials import LIB, jolt, lin, part_materials  # noqa: E402

model, engine, res, spp = sys.argv[1:5]
view = sys.argv[5] if len(sys.argv) > 5 else "aft"
ZC = 0.684            # exploded kit bottom is z=-0.624 m in model space; +0.06 floor gap


def coating(mat, all_inside=True):
    """Blend toward a coating on faces inside the skin (all_inside) or facing the axis only."""
    m = LIB[mat]
    head = f"q=rgb(0, y(pos), z(pos)-{ZC:.3f}); rr=length(q); "
    if all_inside:   # inside the outer skin radius and not facing outwards
        k = "a=min(1, max(0, (0.1725-rr)*3000)); b=min(1, max(0, (0.35-dot(normal, q)/rr)*6)); k=a*b; "
    else:            # faces pointing at the axis (panels, aft closure, radome)
        k = "k=min(1, max(0, (-0.15-dot(normal, q)/rr)*6)); "
    return (head + k + f"base=mix(base, {lin(mat)}*(0.9+0.2*noise(pos*40)), k); "
            f"rough=mix(rough, {m['rough']}, k)")


SECTIONS = {"tail_section", "motor_section", "center_section", "guidance_section", "seeker_band"}
SHELLS = {"aft_closure", "panel_tail", "panel_belly", "panel_guid_stbd", "panel_guid_port", "panel_guid_top"}

lines = [
    "# Exploded view of the Exocet AM39 kit: hollow airframe, access panels, generic internals (studio)",
    "# materials: one OpenPBR definition per library material (materials.py), applied to every part",
    'stage = studio_cyclorama(size=60, color=(0.05, 0.052, 0.058), rough=0.7)',
    f'hero = import("{model}", as="kit") | move(0, 0, {ZC})',
]
for part, mat in sorted(part_materials(here / model).items()):
    if part in SECTIONS:
        lines.append(jolt(part, mat, shader=coating("primer_green")))
    elif part in SHELLS:
        lines.append(jolt(part, mat, shader=coating("primer_green", all_inside=False)))
    elif part == "radome":
        lines.append(jolt(part, mat, shader=coating("radome_tan", all_inside=False)))
    else:
        lines.append(jolt(part, mat))
lines += [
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
    "aft": 'cam = camera(fov=38, pos=(-2.3, -4.0, 3.1), target=(1.55, -0.5, 0.42))',
    "detail": 'cam = camera(fov=34, pos=(-1.25, -1.75, 1.55), target=(0.75, -0.35, 0.6), fstop=5.6, focus=2.0)',
}
lines += [
    CAMS[view],
    f'render(engine="{engine}", res=({res}), spp={spp}, tone="agx", denoise="atrous", bloom=0.01, auto_ev=true, strict=true)',
]
print("\n".join(lines))
