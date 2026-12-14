#!/usr/bin/env python3
"""Second shot: same set and light rig, lid swung open 100 deg (lint: no interference in
that pose) and freshly brewed coffee in the collector, seen from higher up.

The pose is a generator flag on the SAME model (gen_moka.py --lid 100 --coffee ->
out/moka_open.glb), not a separate asset.

python3 render/make_open.py                 # final: 1600x1067, 192 spp, strict
python3 render/make_open.py --res 720x480 --spp 32 --no-strict --tag ld1
"""
from make_hero import CFG, build as build_hero
from scene import cli

OPEN = dict(
    CFG,
    name="open",
    moka_glb="moka_open.glb",
    cam_el=34.0, cam_dist=0.70, lens=100.0, target=(0.012, 0.004, 0.116),
    cup_right=0.105, cup_fwd=0.035,
    cup_hero=False,      # supporting prop, cropped by the frame on purpose
    ev=-4.2,
    # the chamber now faces the top light and fill_r: both drop a stop. The open lid's
    # underside mirrors rim_r (diagnosed by dimming each light 3 stops: only rim_r moved
    # the lid, 190 -> 135 of 255; roughness 0.55/0.38/0.28 barely changed it), which
    # turned the as-cast face into a flat white plate; rim_r drops 1.6 stops in this shot.
    lights=dict(CFG["lights"], fill_r=(40, 12, 0.80, (0.5, 0.9), 0.6, 5600),
                top=(0, 70, 0.70, (0.6, 0.4), 1.4, 5200),
                rim_r=(130, 10, 0.60, (0.12, 0.9), 2.0, 6500)),
    # the chamber, the lid underside and its screw are in view now; coffee_upper is
    # transmissive (never "visible" to strict), the rest stays inside the pot
    hidden_moka=("funnel", "gasket", "filter_plate", "handle_screw", "boiler__alu_machined",
                 "boiler__alu_cast_raw", "collector__alu_machined", "valve_pin", "coffee_upper"),
)


def build(res, spp, strict):
    return build_hero(res, spp, strict, cfg=OPEN)


if __name__ == "__main__":
    cli(build)
