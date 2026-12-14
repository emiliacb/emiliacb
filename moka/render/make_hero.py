#!/usr/bin/env python3
"""Hero shot: assembled moka (lid closed) + glass cup of coffee on the stone worktop.

python3 render/make_hero.py                 # final: 1600x1067, 192 spp, strict
python3 render/make_hero.py --res 640x427 --spp 24 --no-strict --tag ld1   # lookdev
"""
import math
import os

from scene import OUT, Scene, cli

# composition (metres, Z-up, camera at azimuth CAM_AZ; image-right = (cos az, sin az))
# Jolteon lens= maps 36 mm to the VERTICAL field of view (fov = 2 atan(18/lens)), so
# 135 here frames like a ~90 mm lens on a 3:2 full-frame body.
CAM_AZ, CAM_EL, CAM_DIST, LENS, FSTOP = 20.0, 15.0, 0.85, 135.0, 22.0
MOKA_YAW = -5.0                      # spout toward image-right and a little toward camera
CUP_RIGHT, CUP_FWD, CUP_YAW = 0.100, 0.060, 80.0   # cup: right of + in front of the moka
TARGET = (0.032, 0.012, 0.068)
EV = -4.2
ENV_EV = -6.0
# facet normals (world) are yaw + k*45 deg; a facet mirrors the light at azimuth
# 2*normal + 70 (camera at az 20 sits at -70 deg) -> one light per visible facet.
# Boiler facets tilt 9 deg up (mirror the horizon); collector facets tilt 7 deg down
# (mirror the table ~0.2 m in front of the pot) -> the floor card.
#        name: (az, el, dist, size (w, h), ev, temp)
LIGHTS = {
    "key": (-35, 15, 0.80, (0.5, 0.9), 3.9, 5000),      # valve facet, cup front-left
    "fill_r": (60, 12, 0.80, (0.5, 0.9), 1.6, 5600),    # right camera-facing facet
    "rim_l": (-120, 10, 0.60, (0.12, 0.9), 3.4, 6500),  # receding left facet + handle
    "rim_r": (150, 10, 0.60, (0.12, 0.9), 3.6, 6500),   # receding spout facet, glass edge
    "top": (20, 70, 0.70, (0.6, 0.4), 2.2, 5200),       # lid, shoulders, crema
    "back": (200, 22, 0.75, (0.9, 0.35), 1.6, 5200),    # mirrored by the lid top + crema
}
CARD = dict(fwd=0.24, size=(0.45, 0.25), ev=0.2, temp=5600)   # bounce card on the table
BG_EV = 1.8


def image_axes(az):
    a = math.radians(az)
    return (math.cos(a), math.sin(a)), (math.sin(a), -math.cos(a))   # right, toward camera


def build(res, spp, strict, ev=None):
    sc = Scene("hero")
    right, fwd = image_axes(CAM_AZ)
    cup_at = (right[0] * CUP_RIGHT + fwd[0] * CUP_FWD, right[1] * CUP_RIGHT + fwd[1] * CUP_FWD)
    sc.set_piece(os.path.join(OUT, "set.glb"), yaw=CAM_AZ)
    sc.asset("moka", os.path.join(OUT, "moka.glb"), yaw=MOKA_YAW, hidden=(
        "funnel", "gasket", "filter_plate", "knob_screw", "handle_screw",
        "boiler__alu_machined", "boiler__alu_cast_raw", "collector__alu_machined",
        "collector__alu_cast_raw", "lid__alu_cast_raw", "valve_pin"))
    # coffee is seen only through the glass; strict visibility rays pass through
    # transmissive solids, so it can never count as visible -> hero(false)
    sc.asset("pocillo", os.path.join(OUT, "pocillo.glb"), yaw=CUP_YAW, at=cup_at,
             hidden=("coffee",))

    moka_c = (0.0, 0.0, 0.08)
    away = (-fwd[0], -fwd[1])
    sc.add("", "# --- light: low-key studio. Facet reflections decide the metal: key mirrored in",
           "# the valve facet, strip rims in the receding facets, a low bounce card for the",
           "# down-tilted upper facets (they mirror the table).")
    sc.add(f'env("studio_soft", ev={ENV_EV}, rot=0)')
    for name, (az, el, dist, size, l_ev, temp) in LIGHTS.items():
        sc.area(name, moka_c, az=az, el=el, dist=dist, size=size, ev=l_ev, temp=temp)
    card = (fwd[0] * CARD["fwd"], fwd[1] * CARD["fwd"], 0.002)
    sc.add(f'area_light("card", size={CARD["size"]}, ev={CARD["ev"]}, temp={CARD["temp"]}, '
           f'pos=({card[0]:.4f}, {card[1]:.4f}, {card[2]}), target=(0, 0, 0.11), spread=120)')
    # the visible strip of paper is the cove, z ~ -0.05..0.10 -> pool of warm light behind the cup
    wall = (TARGET[0] + away[0] * 0.66 + right[0] * 0.15,
            TARGET[1] + away[1] * 0.66 + right[1] * 0.15, 0.05)
    sc.area("bg", wall, az=CAM_AZ - 10, el=35, dist=0.6, size=(0.5, 0.5), ev=BG_EV, temp=3200,
            spread=60)

    sc.add("", "# --- camera")
    sc.camera(TARGET, CAM_AZ, CAM_EL, CAM_DIST, LENS, fstop=FSTOP)
    sc.add(f'incident("meter_moka", pos=(0.03, -0.06, 0.08), facing="camera")')
    sc.add(f'render(engine="pt", res=({res[0]}, {res[1]}), spp={spp}, bounces=12, tone="agx", '
           f'denoise="atrous", bloom=0.02, ev={ev if ev is not None else EV}, '
           f'strict={"true" if strict else "false"})')
    return sc


if __name__ == "__main__":
    cli(build)
