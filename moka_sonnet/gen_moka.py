#!/usr/bin/env python3
"""Parametric generator for the moka pot.  Emits Sculta-Pipe; every dimension is in params.py,
every material comes from materials.py.

  gen_moka.py                       assembled, lid closed   (default)
  gen_moka.py --lid 62              lid open 62 degrees about the hinge pin (a pose, not a new model)
  gen_moka.py --cutaway             y>0 half removed, cut faces painted 'section_cut' (verification only)
  gen_moka.py --explode T           every part posed as in the disassembly video at motion-clock time T seconds, seen
                                    from the collector at rest (explode.py is the single choreography source; used to
                                    lint intermediate poses: clearances do not depend on the frame)
  gen_moka.py --only boiler,valve   emit just those parts (debug)

Frames: pot axis = Z through the origin, z=0 is the base.  Handle on the +X flat, spout on -X,
safety valve on the -Y flat (front).  Octagon flats face +-X and +-Y.
"""
import argparse
import math
import sys

import explode as EX
import materials as M
import params as P
from scl import (C8, Script, cylz, n, pts2, pts3, rev, rev8, smooth_path, v3)

S = Script()
CUTAWAY = False
LID_DEG = 0.0
EXPLODE = None          # motion-clock time (s) of an intermediate disassembly pose, or None for the assembled pot
TILT_B = math.degrees(math.atan(-(P.B_A_TOP - P.B_A_BOT) / P.B_Z_TOP))          # boiler facet lean (inward going up)
TILT_C = math.degrees(math.atan((P.C_A_TOP - P.C_A_BOT) / (P.C_Z_TOP - P.C_Z_BOT)))  # collector facet lean (outward going up)
AL, AI = "alu_polished", "alu_cast_raw"


def mats(name):
    return M.sculta(name)


def facet(expr, zref):
    """Place an expression built in the +X-flat frame (+X = outward normal, +Z = up the facet)."""
    return f"{expr} | rot(0, {n(TILT_C)}, 0) | move({n(P.a_collector(zref))}, 0, {n(zref)})"


def lid_pose(expr):
    """Rotate a lid-assembly part about the hinge pin (axis Y through HINGE_X, HINGE_Z)."""
    if abs(LID_DEG) < 1e-9:
        return expr
    return (f"{expr} | move({n(-P.HINGE_X)}, 0, {n(-P.HINGE_Z)}) | rot(0, {n(LID_DEG)}, 0)"
            f" | move({n(P.HINGE_X)}, 0, {n(P.HINGE_Z)})")


def pose_ops(name):
    """explode.py's ops for a part at time EXPLODE, in Sculta syntax (mm), seen from the collector at rest (see
    explode.chains_in_collector_frame: Sculta refuses a rigid transform on the collector mesh)."""
    if EXPLODE is None:
        return ""
    out = ""
    for kind, v in EX.chains_in_collector_frame(EX.state(EXPLODE)).get(name, []):
        if kind == "move":
            v = tuple(c * 1000.0 for c in v)
        if max(abs(c) for c in v) < 1e-9:
            continue
        out += f" | {kind}({', '.join(n(c) for c in v)})"
    return out


def emit(name, expr):
    if CUTAWAY:
        expr += "\n  | cut(_halfspace)"
    S.part(name, expr + pose_ops(name))


# =============================================================================== boiler
def boiler():
    ab = P.a_boiler
    S.comment("BOILER: cast aluminium lower chamber (octagonal), hollow, funnel seat web, plain bore for the collector spigot")
    cav = [
        rev8([(0, P.B_FLOOR), (ab(P.B_FLOOR) - P.B_WALL, P.B_FLOOR),
              (ab(P.B_Z_CAV_TOP) - P.B_WALL, P.B_Z_CAV_TOP), (0, P.B_Z_CAV_TOP)]),
        cylz(P.B_R_PASS, P.B_Z_SEAT + 0.6 - (P.B_Z_CAV_TOP - 1.0), P.B_Z_CAV_TOP - 1.0),
        cylz(P.B_R_BORE, 30.0, P.B_Z_SEAT),
    ]
    S.helper("_boiler_cav", f"union([{', '.join(cav)}]) | {mats(AI)}")
    S.helper("_boiler_recess", f"{cylz(P.B_RECESS_R, 2 * P.B_RECESS_D, -P.B_RECESS_D)} | {mats(AI)}")
    outer = rev8([(0, 0), (P.B_A_BOT, 0), (P.B_A_TOP, P.B_Z_TOP), (0, P.B_Z_TOP)])
    emit("boiler",
         f"{outer}\n  | bevel(bottom_rim, {n(P.B_BASE_BEVEL)}, segs=2)"
         f"\n  | bevel(top_rim, 0.5)"
         f"\n  | bevel(vertical, {n(P.B_CORNER_BEVEL)}, segs=2)"
         f"\n  | {mats(AL)}"
         f"\n  | cut(_boiler_cav)\n  | cut(_boiler_recess)")


def valve():
    S.comment("SAFETY VALVE: brass hex flange + body on the front (-Y) flat, axis normal to the leaning facet")
    z, a = P.V_Z, P.a_boiler(P.V_Z)
    hexf = f"cyl({n(P.V_HEX_R)}, {n(P.V_HEX_H + P.V_SINK)}, segs=6, z0={n(-P.V_SINK)}) | bevel(top_rim, 0.4)"
    body = f"cyl({n(P.V_BODY_R)}, {n(P.V_BODY_H + P.V_SINK)}, segs=48, z0={n(-P.V_SINK)}) | bevel(top_rim, 0.9, segs=2)"
    vent = f"cyl(1.1, 2.0, segs=24, z0={n(P.V_BODY_H - 1.2)})"
    # outward normal of the front facet = (0, -cos th, +sin th); +Z -> n needs rot(90 - th, 0, 0)
    emit("valve",
         f"union([{hexf}, {body}]) | cut({vent}) | rot({n(90 - TILT_B)}, 0, 0)"
         f" | move(0, {n(-a)}, {n(z)}) | {mats('brass_valve')}")


# =============================================================================== collector
def collector():
    ac, zb, zt = P.a_collector, P.C_Z_BOT, P.C_Z_TOP
    ain = lambda z: ac(z) - P.C_WALL
    S.comment("COLLECTOR: cast aluminium upper chamber: octagonal skin, spout, riser column, gasket seat, handle boss")
    chamber = rev8([(0, P.C_Z_FLOOR), (ain(P.C_Z_FLOOR), P.C_Z_FLOOR), (ain(zt + 2), zt + 2), (0, zt + 2)])
    seat = cylz(P.C_R_SEAT, P.C_Z_SEAT_TOP - (P.C_Z_SPIGOT_BOT - 1.0), P.C_Z_SPIGOT_BOT - 1.0)
    dish = rev([(0, P.C_Z_SEAT_TOP - 0.5), (P.C_R_DISH, P.C_Z_SEAT_TOP - 0.5), (P.C_R_DISH, P.C_Z_DISH_TOP),
                (4.0, P.C_Z_DISH_PEAK), (0, P.C_Z_DISH_PEAK)], 64)
    S.helper("_col_cav", f"union([{chamber}, {seat}, {dish}]) | {mats(AI)}")
    riser = (f"union([{cylz(P.C_RISER_R, P.C_RISER_TOP - (P.C_Z_FLOOR - 0.5), P.C_Z_FLOOR - 0.5, 48)},"
             f" cone({n(P.C_RISER_R)}, {n(P.C_RISER_FLARE_R)}, 4.0, segs=48, z0={n(P.C_RISER_TOP - 4.0)})])"
             f" | bevel(top_rim, 0.4)")
    S.helper("_col_riser", f"{riser} | {mats(AI)}")
    S.helper("_col_bore", f"{cylz(P.C_RISER_BORE, P.C_RISER_TOP + 1.5 - 69.0, 69.0, 32)} | {mats(AI)}")

    # ---- spout: plan-view prism intersected with a side-view prism (sloped underside)
    xw = -(ac(P.SP_Z1) - 3.0)
    xt = -(P.C_A_TOP + P.SP_LEN)
    plan = [(xw, -P.SP_HALF_W), (xt + 5.5, -P.SP_TIP_HALF_W), (xt + 1.2, -P.SP_TIP_HALF_W * 0.62), (xt, 0),
            (xt + 1.2, P.SP_TIP_HALF_W * 0.62), (xt + 5.5, P.SP_TIP_HALF_W), (xw, P.SP_HALF_W)]
    side = [(xw, P.SP_Z0), (xt, P.SP_Z1 - P.SP_TIP_DROP - 4.5), (xt, P.SP_Z1 - P.SP_TIP_DROP), (xw, P.SP_Z1)]
    S.helper("_spout_plan", f"extrude2d({pts2(plan)}, {n(P.SP_Z0 - 2)}, {n(P.SP_Z1 + 2)})")
    S.helper("_spout_side", f"extrude2d({pts2(side)}, -20, 20) | rot(90, 0, 0)")
    S.helper("_spout", "_spout_plan | intersect(_spout_side)")
    # ---- pouring trough: horizontal cylinder tilted so the -X end drops toward the lip
    drop, run = 1.9, P.SP_LEN + 3.0
    ang = -math.degrees(math.atan(drop / run))              # rot about Y; negative -> -X end lower
    slope = -math.tan(math.radians(ang))                    # dz/dx of the axis
    xc = -(ac(P.SP_Z1) + P.SP_LEN / 2 - 6.0)
    xw_out = -ac(P.SP_Z1)
    zc = (P.SP_Z1 - 1.8) + P.SP_CHANNEL_R / math.cos(math.radians(ang)) - slope * (xw_out - xc)
    S.helper("_col_trough", f"cyl({n(P.SP_CHANNEL_R)}, 44, segs=32, axis=x, at={v3(xc, 0, zc)}, rot={v3(0, ang, 0)}) | {mats(AL)}")

    # ---- handle boss pad in the facet frame (sunk into the 2.4 mm wall by 0.8)
    pad_len = 35.0
    pad = facet(f"box({n(P.PAD_T + 0.8)}, {n(2 * 10.0)}, {n(pad_len)}, at={v3((P.PAD_T - 0.8) / 2, 0, pad_len / 2 - 2.0)})"
                f" | bevel(vertical, 0.6)", P.BR_Z0)
    outer = rev8([(0, zb), (P.C_A_BOT, zb), (P.C_A_TOP, zt), (0, zt)])
    spigot = cylz(P.C_SPIGOT_R, (zb + 1.0) - P.C_Z_SPIGOT_BOT, P.C_Z_SPIGOT_BOT, 64)
    emit("collector",
         f"{outer}\n  | bevel(bottom_rim, 0.5)\n  | bevel(top_rim, {n(P.C_TOP_BEVEL)})"
         f"\n  | bevel(vertical, {n(P.C_CORNER_BEVEL)}, segs=2)"
         f"\n  | add({spigot})\n  | add(_spout)\n  | add({pad})"
         f"\n  | {mats(AL)}"
         f"\n  | cut(_col_cav)\n  | add(_col_riser)\n  | cut(_col_bore)\n  | cut(_col_trough)")


# =============================================================================== lid, knob, hinge
def lid():
    zs = P.L_Z0 + P.L_SKIRT_H
    zt = zs + P.L_DOME_H
    r0 = P.L_A - 1.8
    dome = []
    for k in range(0, 7):
        r = r0 * (1 - k / 6)
        dome.append((r, zs + 0.5 + (P.L_DOME_H - 0.5) * (1 - (r / r0) ** 2)))
    outer = [(0, P.L_Z0), (P.L_A, P.L_Z0), (P.L_A, zs)] + [(P.L_A - 0.5, zs + 0.2)] + dome
    # inside: same shape, offset down/in by the sheet thickness
    w = P.L_WALL
    inner = [(0, P.L_Z0 - 1.0), (P.L_A - w, P.L_Z0 - 1.0), (P.L_A - w, zs - 0.2)] + \
            [(r * (r0 - w) / r0, z - w) for r, z in dome]
    S.comment("LID: pressed aluminium sheet, octagonal skirt + shallow dome, hollow, locating lip, hinge lugs")
    S.helper("_lid_cav", f"{rev8(inner)} | {mats(AL)}")
    zl0, zl1 = P.L_Z0 - P.L_LIP_DEPTH, zs + 0.3
    lo = lambda z: P.a_collector(z) - P.C_WALL - 0.5          # follows the tapered cavity, 0.5 clearance
    li = lambda z: lo(z) - 1.2
    S.helper("_lid_lip", f"{rev8([(0, zl0), (lo(zl0), zl0), (lo(zl1), zl1), (0, zl1)])}"
                         f" | cut({rev8([(0, zl0 - 1), (li(zl0 - 1), zl0 - 1), (li(zl1 + 1), zl1 + 1), (0, zl1 + 1)])})"
                         f" | cut(box(14, 11.5, 9, at={v3(-(lo(zl0) - 2.5), 0, P.L_Z0 - 1.2)})) | {mats(AL)}")
    # lugs flank the bracket ear: y in +-[ear/2 + gap, ear/2 + gap + LUG_T]
    y0 = P.EAR_T / 2 + P.HINGE_GAP
    lugs = []
    xa, xb = P.L_A - 2.0, P.HINGE_X
    za, zb_ = P.L_Z0 + 0.2, P.HINGE_Z + 1.0
    for sgn in (-1, 1):
        yc = sgn * (y0 + P.LUG_T / 2)
        lugs.append(f"union([cyl(4.2, {n(P.LUG_T)}, segs=32, axis=y, at={v3(P.HINGE_X, yc, P.HINGE_Z)}),"
                    f" box({n(xb - xa)}, {n(P.LUG_T)}, {n(zb_ - za)}, at={v3((xa + xb) / 2, yc, (za + zb_) / 2)})])")
    S.helper("_lid_lugs", f"union([{', '.join(lugs)}]) | cut(cyl({n(P.HINGE_HOLE_R)}, 20, segs=32, axis=y, at={v3(P.HINGE_X, 0, P.HINGE_Z)}))"
                          f" | {mats(AL)}")
    S.helper("_lid_screw_hole", f"cyl(2.1, 12, segs=24, z0={n(zt - 10)}) | {mats(AL)}")
    expr = (f"{rev8(outer)}\n  | bevel(bottom_rim, 0.35)\n  | bevel(vertical, 1.3, segs=2)"
            f"\n  | add(_lid_lugs)\n  | {mats(AL)}"
            f"\n  | cut(_lid_cav)\n  | add(_lid_lip)\n  | cut(_lid_screw_hole)")
    emit("lid", lid_pose(expr))


def knob():
    zt = P.L_Z0 + P.L_SKIRT_H + P.L_DOME_H
    z0 = zt - 0.3
    prof = [(0, z0), (P.K_R_BASE + 1.2, z0), (P.K_R_BASE + 1.4, z0 + 1.6), (P.K_R_HEAD - 0.8, z0 + 5.0),
            (P.K_R_HEAD, z0 + 8.4), (P.K_R_HEAD - 0.9, z0 + 11.8), (P.K_R_HEAD - 3.4, z0 + P.K_H - 0.8),
            (P.K_R_HEAD - 6.2, z0 + P.K_H), (0, z0 + P.K_H + 0.2)]
    S.comment("KNOB: moulded phenolic, blind pocket for the retaining screw")
    emit("lid_knob", lid_pose(f"revolve({pts2(prof)}, segs=64) | cut({cylz(2.0, 8.0, z0 - 0.5, 24)}) | {mats('bakelite_black')}"))
    S.comment("LID SCREW: steel pan head under the lid, shank up into the knob pocket")
    zh = zt - P.L_WALL - 1.3 - 0.3
    emit("lid_screw", lid_pose(
        f"union([{cylz(3.4, 1.3, zh, 32)}, {cylz(1.75, (zt + 3.7) - zh, zh, 24)}]) | bevel(sharp, 0.3)"
        f" | {mats('stainless_brushed')}"))


def hinge_pin():
    S.comment("HINGE PIN: stainless, through bracket ear + both lid lugs, domed heads")
    half = P.EAR_T / 2 + P.HINGE_GAP + P.LUG_T
    L = 2 * (half + 0.85) + 0.0
    head = lambda sgn: f"sphere(2.5, segs=24) | scale(1, 0.34, 1) | move(0, {n(sgn * (half + 0.85 + 0.05))}, 0)"
    emit("hinge_pin",
         f"union([cyl({n(P.HINGE_PIN_R)}, {n(L)}, segs=24, axis=y), {head(-1)}, {head(1)}]) | move({n(P.HINGE_X)}, 0, {n(P.HINGE_Z)})"
         f" | {mats('stainless_brushed')}")


# =============================================================================== bracket, rivets, handle
def bracket():
    S.comment("BRACKET: stamped aluminium strap on the +X flat, hinge ear, riveted to the cast boss")
    L = P.BR_Z1 - P.BR_Z0 - 3.5          # wide plate length along the facet
    plate = f"box({n(P.BR_T)}, {n(2 * P.BR_HALF_W)}, {n(L)}, at={v3(P.PAD_T + P.BR_T / 2 - 0.001, 0, L / 2)}) | bevel(sharp, 0.6)"
    # ear: plate in the XZ plane around the hinge axis
    hx, hz = P.HINGE_X, P.HINGE_Z
    xb = P.a_collector(P.C_Z_TOP) + P.PAD_T + 0.2
    ear = (f"union([cyl(4.3, {n(P.EAR_T)}, segs=40, axis=y, at={v3(hx, 0, hz)}),"
           f" box({n(hx + 4.3 - xb)}, {n(P.EAR_T)}, {n(hz - 133.5)}, at={v3((hx + 4.3 + xb) / 2, 0, (hz + 133.5) / 2)})])"
           f" | cut(cyl({n(P.HINGE_HOLE_R)}, 8, segs=32, axis=y, at={v3(hx, 0, hz)}))")
    hole_r = f"cyl(2.25, 12, segs=24, axis=x, at={v3(P.PAD_T + 1.0, 0, P.HRIVET_ETA)})"
    strap_local = (f"{plate} | cut(cyl(1.45, 12, segs=16, axis=x, at={v3(P.PAD_T + 1.0, -5.2, P.RIVET_ETA)}))"
                   f" | cut(cyl(1.45, 12, segs=16, axis=x, at={v3(P.PAD_T + 1.0, 5.2, P.RIVET_ETA)})) | cut({hole_r})")
    emit("bracket", f"union([{facet(strap_local, P.BR_Z0)}, {ear}]) | {mats('alu_satin')}")


def rivets():
    S.comment("RIVETS: domed aluminium heads on the strap, shank into the boss (instanced; material on the prototype)")
    z_ref = P.BR_Z0
    s = f"cyl(1.3, 4.6, segs=16, axis=x, at={v3(P.PAD_T + P.BR_T + 0.8 - 2.3, 0, 0)})"
    xs = P.PAD_T + P.BR_T - 0.001
    head = (f"sphere({n(P.RIVET_R)}, segs=24) | scale(0.45, 1, 1) | move({n(xs)}, 0, 0)"
            f" | intersect(box(3, 6, 6, at={v3(xs + 1.5, 0, 0)}))")
    S.helper("_rivet", f"union([{s}, {head}]) | {mats('alu_satin')}")
    ys = [-5.2] if CUTAWAY else [-5.2, 5.2]
    # world placement of each rivet: facet-frame point (xi, y, eta) -> world
    t = math.radians(TILT_C)
    eta = P.RIVET_ETA
    pts, rots = [], []
    for y in ys:
        xi = 0.0
        x = P.a_collector(z_ref) + xi * math.cos(t) + eta * math.sin(t)
        z = z_ref - xi * math.sin(t) + eta * math.cos(t)
        pts.append((x, y, z))
        rots.append((0, TILT_C, 0))
    S.raw(f"rivets = inst(_rivet, at={pts3(pts)}, rot={pts3(rots)}, name=\"rivet\")")


def handle():
    S.comment("HANDLE: moulded phenolic.  Head clamps the strap (slot, 0.25 clearance), tapered horn swept along a spline")
    T = P.HD_T
    z_ref = P.BR_Z0
    e0, e1 = P.HD_Z0 - z_ref, P.HD_Z1 - z_ref           # eta range of the head (along the facet)
    hl = e1 - e0
    head = (f"box({n(T - 1.2)}, {n(2 * P.HD_HALF_W)}, {n(hl)}, at={v3(1.2 + (T - 1.2) / 2, 0, (e0 + e1) / 2)})"
            f" | bevel(sharp, 1.4, segs=2)")
    slot = (f"box({n(P.BR_T + 0.5)}, {n(2 * P.BR_HALF_W + 0.5)}, {n(hl + 8)}, "
            f"at={v3(P.PAD_T + (P.BR_T + 0.5) / 2 - 0.05, 0, (e0 + e1) / 2)})")
    hole_r = f"cyl({n(P.HRIVET_R + 0.25)}, 40, segs=24, axis=x, at={v3(0, 0, P.HRIVET_ETA)})"
    head_w = facet(f"{head} | cut({slot}) | cut({hole_r})", z_ref)
    # horn: chamfered-rectangle profile swept along a Catmull-Rom path in the XZ plane
    path = smooth_path([(q[0], 0.0, q[1]) for q in P.HANDLE_PATH], 8)
    ty, w = P.HANDLE_PROFILE_HALF
    c = 3.2
    prof = [(-ty + c, -w), (ty - c, -w), (ty, -w + c), (ty, w - c), (ty - c, w), (-ty + c, w), (-ty, w - c), (-ty, -w + c)]
    horn = f"sweep({pts2(prof)}, {pts3(path)}, scale_end={n(P.HANDLE_SCALE_END)})"
    emit("handle", f"union([{head_w}, {horn}]) | {mats('bakelite_black')}")
    S.comment("HANDLE RIVET: steel, domed head on the head's outer face, shank through head + strap into the boss")
    shank = f"cyl({n(P.HRIVET_R)}, {n(T - 0.4)}, segs=24, axis=x, at={v3((T + 0.4) / 2, 0, 0)})"
    dome = (f"sphere({n(P.HRIVET_R + 1.2)}, segs=32) | scale(0.4, 1, 1) | move({n(T - 0.001)}, 0, 0)"
            f" | intersect(box(3, 8, 8, at={v3(T - 0.001 + 1.5, 0, 0)}))")
    emit("handle_rivet", facet(f"union([{shank}, {dome}]) | move(0, 0, {n(P.HRIVET_ETA)})", z_ref) + f" | {mats('stainless_brushed')}")


# =============================================================================== funnel, filter plate, gasket
def funnel():
    z_seat = P.B_Z_SEAT
    zf_top = z_seat + P.F_FLANGE_T
    z_floor = zf_top - P.F_DEPTH
    S.comment("FUNNEL: spun aluminium basket, flange on the boiler seat, stem to near the floor, ring of feed holes")
    ro = P.F_TOP_IN_R + P.F_WALL
    # revolve closes to the axis: outer solid first, then cut the inside (basket void + stem bore)
    solid = [(0, P.F_STEM_BOT), (P.F_STEM_R, P.F_STEM_BOT), (P.F_STEM_R, z_floor - P.F_WALL),
             (P.F_CONE_BOT_R + P.F_WALL, z_floor - P.F_WALL), (ro, z_seat), (P.F_FLANGE_R, z_seat),
             (P.F_FLANGE_R, zf_top), (0, zf_top)]
    void = [(0, z_floor), (P.F_CONE_BOT_R, z_floor), (P.F_TOP_IN_R, zf_top), (P.F_TOP_IN_R, zf_top + 1.0), (0, zf_top + 1.0)]
    holes = [(9.0 * math.cos(2 * math.pi * k / 12), 9.0 * math.sin(2 * math.pi * k / 12), z_floor - 0.4) for k in range(12)]
    cut_holes = f"cut(cyl(0.7, 4.0, segs=12), at={pts3(holes)})"
    emit("funnel",
         f"{rev(solid, 64)} | {mats('alu_satin')}\n  | cut({rev(void, 64)} | {mats('alu_satin')})"
         f"\n  | cut({cylz(P.F_STEM_BORE, z_floor + 0.5 - (P.F_STEM_BOT - 1), P.F_STEM_BOT - 1.0, 32)} | {mats('alu_satin')})"
         f"\n  | {cut_holes}")


def filter_plate():
    S.comment("FILTER PLATE: perforated stainless disc (91 holes, hexagonal packing)")
    z0 = P.B_Z_SEAT + P.F_FLANGE_T
    holes = []
    pitch = 3.9
    for ring in range(0, 6):
        cnt = 1 if ring == 0 else 6 * ring
        for k in range(cnt):
            a = 2 * math.pi * k / cnt
            holes.append((ring * pitch * math.cos(a), ring * pitch * math.sin(a), z0 + P.P_T / 2))
    emit("filter_plate",
         f"{cylz(P.P_R, P.P_T, z0, 64)} | {mats('stainless_brushed')}\n  | cut(cyl(0.45, 2.0, segs=10), at={pts3(holes)})")


def gasket():
    z0 = P.B_Z_SEAT + P.F_FLANGE_T + P.P_T
    S.comment("GASKET: silicone ring in the collector's seat, presses the filter plate against the funnel flange")
    emit("gasket", f"pipe({n(P.G_R_OUT)}, {n(P.G_R_IN)}, {n(P.G_T)}, segs=64, z0={n(z0)}) | bevel(sharp, 0.45) | {mats('silicone_gasket')}")


BUILDERS = [("boiler", boiler), ("valve", valve), ("funnel", funnel), ("filter_plate", filter_plate),
            ("gasket", gasket), ("collector", collector), ("bracket", bracket), ("rivets", rivets),
            ("handle", handle), ("lid", lid), ("lid_knob", knob), ("hinge_pin", hinge_pin)]


def main():
    global CUTAWAY, LID_DEG, EXPLODE
    ap = argparse.ArgumentParser()
    ap.add_argument("--lid", type=float, default=0.0)
    ap.add_argument("--explode", type=float, default=None, help="disassembly pose at motion-clock time T (s), see explode.py")
    ap.add_argument("--cutaway", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="-")
    args = ap.parse_args()
    CUTAWAY, LID_DEG, EXPLODE = args.cutaway, args.lid, args.explode
    if EXPLODE is not None and (CUTAWAY or LID_DEG):
        sys.exit("--explode replaces --lid / --cutaway")
    only = set(filter(None, args.only.split(",")))
    if CUTAWAY:
        S.helper("_halfspace", f"box(400, 200, 400, at=(0, 100, 100)) | {mats('section_cut')}")
    for name, fn in BUILDERS:
        if only and name not in only:
            continue
        fn()
    text = S.text()
    if args.out == "-":
        sys.stdout.write(text)
    else:
        open(args.out, "w").write(text)


if __name__ == "__main__":
    main()
