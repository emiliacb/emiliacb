#!/usr/bin/env python3
"""Parametric generator for the glass coffee cup ("pocillo").  Emits Sculta-Pipe.

  gen_cup.py                 empty cup (part: cup)
  gen_cup.py --coffee        cup + coffee + crema  (parts: cup, coffee, crema)

z=0 is the resting ring of the foot; axis = Z; handle on +X.
"""
import argparse
import bisect
import math
import sys

import materials as M
import params as P
from scl import Script, n, pts2, pts3, smooth_path, v3

S = Script()
SEGS = 128


def outer_profile():
    """(r, z) samples of the outer wall, foot to rim."""
    ctrl = [(19.5, 1.4, 0), (20.2, 4.0, 0), (21.4, 10.0, 0), (23.4, 20.0, 0), (26.2, 33.0, 0),
            (29.0, 46.0, 0), (31.2, 56.0, 0), (P.CUP_R_RIM, P.CUP_H, 0)]
    pts = smooth_path(ctrl, 10)
    return [(p[0], p[1]) for p in pts]


OUT = outer_profile()


def r_out(z):
    zs = [p[1] for p in OUT]
    i = max(1, min(len(OUT) - 1, bisect.bisect_left(zs, z)))
    (r0, z0), (r1, z1) = OUT[i - 1], OUT[i]
    return r0 + (r1 - r0) * (z - z0) / (z1 - z0)


def cup():
    h = P.CUP_H
    S.comment("CUP: clear soda-lime glass, thick base with a shallow punt, rounded fire-polished rim, tube handle")
    foot = [(0, 2.4), (8.0, 2.2), (14.0, 1.6), (15.4, 0.5), (15.6, 0.0), (18.6, 0.0), (19.2, 0.5)]
    rho = P.CUP_RIM_R
    body = [p for p in OUT if p[1] < h - rho - 0.2]
    ra = r_out(h - rho)
    arc_o = [(ra - rho + rho * math.cos(math.radians(a)), h - rho + rho * math.sin(math.radians(a))) for a in range(0, 91, 15)]
    outer = foot + body + arc_o + [(0, h)]
    # cavity: floor with a curved fillet into the wall (thickness measured horizontally); flared at the lip
    zb = P.CUP_BASE
    wall = P.CUP_WALL
    zf0 = zb + 6.0
    inner = [(0, zb), (7.0, zb - 0.05), (11.5, zb + 0.5), (14.5, zb + 1.6), (r_out(zf0) - wall - 1.2, zb + 3.6)]
    nz = 20
    for k in range(nz + 1):
        z = zf0 + k * ((h - rho) - zf0) / nz
        inner.append((r_out(z) - wall, z))
    ri = r_out(h - rho) - wall
    inner += [(ri + rho - rho * math.cos(math.radians(a)), h - rho + rho * math.sin(math.radians(a))) for a in range(15, 91, 15)]
    inner += [(ri + rho, h + 3), (0, h + 3)]
    S.helper("_cup_cav", f"revolve({pts2(inner)}, segs={SEGS})")
    # handle: tube along a smooth D-shaped path in the XZ plane, ends embedded 1 mm in the wall
    zu, zl = P.CUP_HANDLE_Z
    xu, xl = r_out(zu), r_out(zl)
    p0, p1, p2, p3 = (xu - 1.0, zu), (xu + 27.0, zu + 3.5), (xl + 31.0, zl - 3.0), (xl - 1.0, zl)
    path = []
    for k in range(0, 41):
        t = k / 40
        x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0]
        z = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1]
        path.append((x, 0.0, z))
    S.helper("_cup_handle", f"tube({pts3(path)}, r={n(P.CUP_HANDLE_R)})")
    pads = []
    for x, z in ((xu, zu), (xl, zl)):
        pads.append(f"sphere({n(P.CUP_HANDLE_R + 1.4)}, segs=32) | scale(0.55, 1.0, 1.15) | move({n(x + 0.6)}, 0, {n(z)})")
    S.helper("_cup_pads", f"union([{', '.join(pads)}])")
    expr = (f"revolve({pts2(outer)}, segs={SEGS})\n  | add(_cup_handle)\n  | add(_cup_pads)"
            f"\n  | cut(_cup_cav)\n  | smooth(35)\n  | {M.sculta('glass_clear')}")
    emit("cup", expr)


def coffee():
    h = P.COFFEE_LEVEL
    t = P.CREMA_T
    gap = 0.12
    zb = P.CUP_BASE
    wall = P.CUP_WALL
    zf0 = zb + 6.0
    body = [(0, zb + gap), (7.0, zb - 0.05 + gap), (11.5, zb + 0.5 + gap), (14.5, zb + 1.6 + gap),
            (r_out(zf0) - wall - 1.2 - gap, zb + 3.6)]
    zs = [zf0 + k * ((h - t) - zf0) / 10 for k in range(11)]
    for z in zs:
        body.append((r_out(z) - wall - gap, z))
    body.append((0, h - t))
    S.comment("COFFEE: espresso body + crema layer, 0.12 mm air film to the glass (avoids coincident dielectric faces)")
    emit("coffee", f"revolve({pts2(body)}, segs={SEGS}) | smooth(35) | {M.sculta('coffee_liquid')}")
    cr = [(0, h - t), (r_out(h - t) - wall - gap, h - t)]
    for k in range(1, 6):
        z = (h - t) + k * t / 5
        cr.append((r_out(z) - wall - gap, z))
    cr.append((0, h + 0.15))
    emit("crema", f"revolve({pts2(cr)}, segs={SEGS}) | smooth(35) | {M.sculta('coffee_crema')}")


def emit(name, expr):
    S.part(name, expr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coffee", action="store_true")
    ap.add_argument("--out", default="-")
    args = ap.parse_args()
    cup()
    if args.coffee:
        coffee()
    text = S.text()
    if args.out == "-":
        sys.stdout.write(text)
    else:
        open(args.out, "w").write(text)


if __name__ == "__main__":
    main()
