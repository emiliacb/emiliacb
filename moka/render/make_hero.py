#!/usr/bin/env python3
"""Hero shot: assembled moka (lid closed) + glass cup of coffee on the stone worktop.

python3 render/make_hero.py                 # final: 1600x1067, 192 spp, strict
python3 render/make_hero.py --res 640x427 --spp 24 --no-strict --tag ld1   # lookdev
"""
import math
import os

from scene import OUT, Scene, cli

# Everything is placed RELATIVE to the camera azimuth, so another shot can move the
# camera and keep the light <-> facet logic (make_open.py reuses this with overrides).
# Jolteon lens= maps 36 mm to the VERTICAL field of view (fov = 2 atan(18/lens)), so
# 135 here frames like a ~90 mm lens on a 3:2 full-frame body.
CFG = dict(
    name="hero",
    moka_glb="moka.glb",
    cam_az=20.0, cam_el=15.0, cam_dist=0.85, lens=135.0, fstop=22.0,
    target=(0.032, 0.012, 0.068),        # rotated with the camera: given for cam_az=20
    moka_yaw_rel=-25.0,                  # spout toward image-right, a little toward camera
    cup_right=0.100, cup_fwd=0.060, cup_yaw_rel=60.0,   # cup right of + in front of the pot
    ev=-4.2, env_ev=-6.0,
    # facet normals (world) are yaw + k*45 deg; a facet mirrors the light at azimuth
    # 2*normal - cam_az + 180 -> one light per visible facet.  Boiler facets tilt 9 deg
    # up (mirror the horizon); collector facets tilt 7 deg down (mirror the table
    # ~0.2 m in front of the pot) -> the bounce card on the table.
    #        name: (az relative to camera, el, dist, size (w, h), ev, temp)
    lights={
        "key": (-55, 15, 0.80, (0.5, 0.9), 3.9, 5000),      # valve facet, cup front-left
        "fill_r": (40, 12, 0.80, (0.5, 0.9), 1.6, 5600),    # right camera-facing facet
        "rim_l": (-140, 10, 0.60, (0.12, 0.9), 3.4, 6500),  # receding left facet + handle
        "rim_r": (130, 10, 0.60, (0.12, 0.9), 3.6, 6500),   # receding spout facet, glass edge
        "top": (0, 70, 0.70, (0.6, 0.4), 2.2, 5200),        # lid, shoulders, crema
        "back": (180, 22, 0.75, (0.9, 0.35), 1.6, 5200),    # mirrored by the lid top + crema
    },
    card=dict(fwd=0.24, size=(0.45, 0.25), ev=0.2, temp=5600),   # bounce card on the table
    bg_ev=1.2,
    hidden_moka=("funnel", "gasket", "filter_plate", "knob_screw", "handle_screw",
                 "boiler__alu_machined", "boiler__alu_cast_raw", "collector__alu_machined",
                 "collector__alu_cast_raw", "lid__alu_cast_raw", "valve_pin"),
    meter=(0.03, -0.06, 0.08),
)


def image_axes(az):
    a = math.radians(az)
    return (math.cos(a), math.sin(a)), (math.sin(a), -math.cos(a))   # right, toward camera


def rot_z(p, deg):
    a = math.radians(deg)
    return (p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a)) + tuple(p[2:])


def build(res, spp, strict, cfg=CFG):
    c = cfg
    sc = Scene(c["name"])
    az = c["cam_az"]
    right, fwd = image_axes(az)
    target = rot_z(c["target"], az - 20.0)
    cup_at = (right[0] * c["cup_right"] + fwd[0] * c["cup_fwd"],
              right[1] * c["cup_right"] + fwd[1] * c["cup_fwd"])
    sc.set_piece(os.path.join(OUT, "set.glb"), yaw=az)
    sc.asset("moka", os.path.join(OUT, c["moka_glb"]), yaw=az + c["moka_yaw_rel"],
             hidden=c["hidden_moka"])
    # coffee is seen only through glass / as a liquid surface; strict visibility rays pass
    # through transmissive solids, so it can never count as visible -> hero(false)
    sc.asset("pocillo", os.path.join(OUT, "pocillo.glb"), yaw=az + c["cup_yaw_rel"], at=cup_at,
             hidden=("coffee",) if c.get("cup_hero", True) else ("cup", "coffee", "crema"))

    moka_c = (0.0, 0.0, 0.08)
    away = (-fwd[0], -fwd[1])
    sc.add("", "# --- light: low-key studio. Facet reflections decide the metal: key mirrored in",
           "# the valve facet, strip rims in the receding facets, a bounce card on the table",
           "# for the down-tilted upper facets (they mirror the table).")
    sc.add(f'env("studio_soft", ev={c["env_ev"]}, rot=0)')
    for name, (l_az, el, dist, size, l_ev, temp) in c["lights"].items():
        sc.area(name, moka_c, az=az + l_az, el=el, dist=dist, size=size, ev=l_ev, temp=temp)
    cd = c["card"]
    card = (fwd[0] * cd["fwd"], fwd[1] * cd["fwd"], 0.002)
    sc.add(f'area_light("card", size={cd["size"]}, ev={cd["ev"]}, temp={cd["temp"]}, '
           f'pos=({card[0]:.4f}, {card[1]:.4f}, {card[2]}), target=(0, 0, 0.11), spread=120)')
    # warm pool of light on the far counter, behind the cup
    pool = (target[0] + away[0] * 0.66 + right[0] * 0.15,
            target[1] + away[1] * 0.66 + right[1] * 0.15, 0.05)
    sc.area("bg", pool, az=az - 10, el=35, dist=0.6, size=(0.5, 0.5), ev=c["bg_ev"], temp=3800,
            spread=60)

    sc.add("", "# --- camera")
    sc.camera(target, az, c["cam_el"], c["cam_dist"], c["lens"], fstop=c["fstop"])
    m = rot_z(c["meter"], az - 20.0)
    sc.add(f'incident("meter_moka", pos=({m[0]:.4f}, {m[1]:.4f}, {m[2]:.4f}), facing="camera")')
    sc.add(f'render(engine="pt", res=({res[0]}, {res[1]}), spp={spp}, bounces=12, tone="agx", '
           # low-key frame (dark counter, black coffee): dark_field makes strict judge
           # exposure on the foreground and noise against max(signal, floor) instead of
           # the relative error of near-black pixels
           f'denoise="atrous", bloom=0.02, ev={c["ev"]}, dark_field=true, '
           f'strict={"true" if strict else "false"})')
    return sc


if __name__ == "__main__":
    cli(build)
